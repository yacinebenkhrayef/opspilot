from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.agents.schemas import ActionProposal, Intent
from app.models.tables import Order
from app.rules.policies import validate_action
from app.rules.risk import assess_risk


def order(status, delivered_days_ago=None):
    delivered = None
    if delivered_days_ago is not None:
        delivered = datetime.now(UTC) - timedelta(days=delivered_days_ago)
    return Order(id="1", customer_id="C1", status=status, delivered_at=delivered)


@pytest.mark.parametrize(
    "intent,action,the_order,expected",
    [
        ("ORDER_CANCELLATION", "CANCEL_ORDER", order("PROCESSING"), []),
        ("ORDER_CANCELLATION", "CANCEL_ORDER", order("SHIPPED"), ["order_is_shipped"]),
        ("REFUND_REQUEST", "REQUEST_REFUND", order("DELIVERED", 5), []),
        ("REFUND_REQUEST", "REQUEST_REFUND", order("DELIVERED", 45), ["refund_window_expired"]),
        ("REFUND_REQUEST", "REQUEST_REFUND", order("REFUNDED", 5), ["already_refunded"]),
        ("ORDER_STATUS", "CANCEL_ORDER", order("PROCESSING"), ["action_does_not_match_intent"]),
    ],
)
def test_rules(intent, action, the_order, expected):
    proposal = ActionProposal(action=action, order_id="1", reason="broken")
    errors = validate_action(
        proposal, intent=Intent(intent), order=the_order, customer_id="C1", message="x"
    )
    assert errors == expected


def test_other_customers_order_is_refused():
    proposal = ActionProposal(action="CANCEL_ORDER", order_id="1")
    errors = validate_action(
        proposal, intent=Intent.ORDER_CANCELLATION, order=order("PROCESSING"),
        customer_id="C2", message="x",
    )
    assert errors == ["customer_does_not_own_order"]


def test_invented_address_is_refused():
    proposal = ActionProposal(action="CHANGE_ADDRESS", order_id="1", new_address="9 Fake Road")
    errors = validate_action(
        proposal, intent=Intent.ADDRESS_CHANGE, order=order("PROCESSING"),
        customer_id="C1", message="Please change my address",
    )
    assert errors == ["address_not_in_message"]


def test_refund_is_high_risk():
    assert assess_risk("REQUEST_REFUND", Decimal("10")) == "HIGH"