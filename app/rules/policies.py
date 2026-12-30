"""Deterministic business rules. The LLM has no say here."""
from datetime import UTC, datetime, timedelta

from app.agents.schemas import ActionProposal, ActionType as A, Intent
from app.config import settings
from app.models.enums import OrderStatus as O
from app.models.tables import Order

ALLOWED_ACTION = {
    Intent.ORDER_STATUS: A.CHECK_STATUS,
    Intent.ORDER_CANCELLATION: A.CANCEL_ORDER,
    Intent.REFUND_REQUEST: A.REQUEST_REFUND,
    Intent.ADDRESS_CHANGE: A.CHANGE_ADDRESS,
    Intent.DAMAGED_ORDER: A.CREATE_DAMAGE_REPORT,
}


def eligibility(action: A, order: Order, now: datetime | None = None) -> list[str]:
    """Is this action possible for this order right now? Empty list = yes."""
    now = now or datetime.now(UTC)
    if action in (A.CANCEL_ORDER, A.CHANGE_ADDRESS) and order.status != O.PROCESSING:
        return [f"order_is_{order.status.lower()}"]
    if action == A.REQUEST_REFUND:
        if order.status == O.REFUNDED:
            return ["already_refunded"]
        if order.status != O.DELIVERED:
            return ["order_not_delivered"]
        window = timedelta(days=settings.refund_window_days)
        if order.delivered_at is None or now - order.delivered_at > window:
            return ["refund_window_expired"]
    if action == A.CREATE_DAMAGE_REPORT and order.status != O.DELIVERED:
        return ["order_not_delivered"]
    return []


def _normalize(text: str) -> str:
    return " ".join(text.lower().split())


def validate_action(
    proposal: ActionProposal,
    *,
    intent: Intent,
    order: Order,
    customer_id: str,
    message: str,
    now: datetime | None = None,
) -> list[str]:
    """Return the reasons for refusing the proposal. Empty list = valid."""
    if order.customer_id != customer_id:
        return ["customer_does_not_own_order"]
    errors = []
    if proposal.action != ALLOWED_ACTION.get(intent):
        errors.append("action_does_not_match_intent")
    if proposal.order_id != order.id:
        errors.append("order_id_mismatch")
    errors += eligibility(proposal.action, order, now)

    if proposal.action == A.REQUEST_REFUND and not proposal.reason:
        errors.append("missing_reason")
    if proposal.action == A.CREATE_DAMAGE_REPORT and not proposal.description:
        errors.append("missing_description")
    if proposal.action == A.CHANGE_ADDRESS:
        if not proposal.new_address:
            errors.append("missing_new_address")
        elif _normalize(proposal.new_address) not in _normalize(message):
            errors.append("address_not_in_message")  # invented by the model
    return errors