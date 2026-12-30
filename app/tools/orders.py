"""The first three business tools (SRS 11.1 to 11.3). The caller commits."""
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.schemas import ActionType as A
from app.models.enums import ApprovalStatus, OrderStatus
from app.models.tables import Action, Approval, Order
from app.rules.policies import eligibility


class ToolError(Exception):
    pass


class OrderInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str = Field(pattern=r"^\d{1,32}$")


class WriteInput(OrderInput):
    idempotency_key: str = Field(min_length=1, max_length=100)


class RefundInput(WriteInput):
    reason: str = Field(min_length=1, max_length=300)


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


def _write(db: Session, kind: A, new_status: OrderStatus, args: WriteInput) -> dict:
    # Row lock: two callers cannot change the same order at the same time.
    order = db.get(Order, args.order_id, with_for_update=True)
    if order is None:
        raise ToolError("order not found")
    action = db.scalar(
        select(Action)
        .where(Action.idempotency_key == args.idempotency_key)
        .execution_options(populate_existing=True)
    )
    # A tool only runs an action that was recorded and validated beforehand.
    if action is None or action.action_type != kind or action.parameters.get("order_id") != order.id:
        raise ToolError("no matching action for this idempotency key")
    if action.status == "COMPLETED":
        return _result(order, already_done=True)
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

    order.status = new_status
    action.status = "COMPLETED"
    action.completed_at = datetime.now(UTC)
    db.flush()
    return _result(order)


def cancel_order(db: Session, *, order_id: str, idempotency_key: str) -> dict:
    args = _check(WriteInput, order_id=order_id, idempotency_key=idempotency_key)
    return _write(db, A.CANCEL_ORDER, OrderStatus.CANCELLED, args)


def request_refund(db: Session, *, order_id: str, reason: str, idempotency_key: str) -> dict:
    args = _check(
        RefundInput, order_id=order_id, reason=reason, idempotency_key=idempotency_key
    )
    return _write(db, A.REQUEST_REFUND, OrderStatus.REFUNDED, args)