"""The five business tools (SRS 11). They play the role of an external order system.
The caller commits."""
from collections.abc import Callable

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.schemas import ActionType as A
from app.models.enums import ApprovalStatus, OrderStatus
from app.models.tables import Action, Approval, DamageReport, Order, ToolExecution
from app.rules.policies import eligibility


class ToolError(Exception):
    """Permanent: retrying will not help."""


class TransientToolError(ToolError):
    """Temporary: safe to retry with the same idempotency key."""


class OrderInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str = Field(pattern=r"^\d{1,32}$")


class WriteInput(OrderInput):
    idempotency_key: str = Field(min_length=1, max_length=100)


class RefundInput(WriteInput):
    reason: str = Field(min_length=1, max_length=300)


class AddressInput(WriteInput):
    new_address: str = Field(min_length=5, max_length=300)


class DamageInput(WriteInput):
    description: str = Field(min_length=1, max_length=500)


def _check[T: BaseModel](model: type[T], **values) -> T:
    try:
        return model(**values)
    except ValidationError as exc:
        raise ToolError(f"invalid tool arguments: {exc.error_count()} error(s)") from exc


def _result(order: Order, already_done: bool = False) -> dict:
    return {
        "order_id": order.id,
        "status": str(order.status),
        "total": str(order.total_amount),
        "already_done": already_done,
    }


def get_order(db: Session, *, order_id: str) -> dict:
    args = _check(OrderInput, order_id=order_id)
    order = db.get(Order, args.order_id)
    if order is None:
        raise ToolError("order not found")
    return _result(order)


def _write(
    db: Session, kind: A, args: WriteInput, apply: Callable[[Order], None], must_match: str = ""
) -> dict:
    # Row lock: two callers cannot change the same order at the same time.
    order = db.get(Order, args.order_id, with_for_update=True)
    if order is None:
        raise ToolError("order not found")

    # Idempotency: the same key never performs the operation twice.
    done = db.get(ToolExecution, args.idempotency_key, populate_existing=True)
    if done is not None:
        if done.tool != kind or done.order_id != order.id:
            raise ToolError("idempotency key reused for another operation")
        return {**done.result, "already_done": True}

    action = db.scalar(
        select(Action)
        .where(Action.idempotency_key == args.idempotency_key)
        .execution_options(populate_existing=True)
    )
    # A tool only runs an action that was recorded and validated beforehand.
    if action is None or action.action_type != kind or action.parameters.get("order_id") != order.id:
        raise ToolError("no matching action for this idempotency key")
    if must_match and action.parameters.get(must_match) != getattr(args, must_match):
        raise ToolError("arguments differ from the validated action")
    if action.status != "VALIDATED":
        raise ToolError("action is not validated")
    if action.risk_level == "HIGH":
        approved = db.scalar(
            select(Approval.id).where(
                Approval.action_id == action.id,
                Approval.status == ApprovalStatus.APPROVED,
            )
        )
        if approved is None:
            raise ToolError("approval required")
    if errors := eligibility(kind, order):  # the order may have changed since
        raise ToolError(", ".join(errors))

    apply(order)
    db.flush()
    result = _result(order)
    # Saved in the same transaction as the change: both happen or neither does.
    db.add(ToolExecution(
        idempotency_key=args.idempotency_key, tool=kind, order_id=order.id, result=result
    ))
    db.flush()
    return result


def cancel_order(db: Session, *, order_id: str, idempotency_key: str) -> dict:
    args = _check(WriteInput, order_id=order_id, idempotency_key=idempotency_key)

    def apply(order: Order) -> None:
        order.status = OrderStatus.CANCELLED

    return _write(db, A.CANCEL_ORDER, args, apply)


def request_refund(db: Session, *, order_id: str, reason: str, idempotency_key: str) -> dict:
    args = _check(
        RefundInput, order_id=order_id, reason=reason, idempotency_key=idempotency_key
    )

    def apply(order: Order) -> None:
        order.status = OrderStatus.REFUNDED

    return _write(db, A.REQUEST_REFUND, args, apply)


def change_address(db: Session, *, order_id: str, new_address: str, idempotency_key: str) -> dict:
    args = _check(
        AddressInput, order_id=order_id, new_address=new_address, idempotency_key=idempotency_key
    )

    def apply(order: Order) -> None:
        order.shipping_address = args.new_address

    return _write(db, A.CHANGE_ADDRESS, args, apply, must_match="new_address")


def create_damage_report(
    db: Session, *, order_id: str, description: str, idempotency_key: str
) -> dict:
    args = _check(
        DamageInput, order_id=order_id, description=description, idempotency_key=idempotency_key
    )

    def apply(order: Order) -> None:
        # One report per order, even across duplicate customer requests.
        if db.scalar(select(DamageReport).where(DamageReport.order_id == order.id)) is None:
            db.add(DamageReport(order_id=order.id, description=args.description))

    return _write(db, A.CREATE_DAMAGE_REPORT, args, apply, must_match="description")