import pytest

from app.database import SessionLocal
from app.models.tables import Action, Workflow
from app.tools.orders import ToolError, cancel_order, request_refund


def make_action(db, kind, order_id, risk):
    db.add(Workflow(id="wf_t", message="t"))
    db.flush()
    db.add(Action(
        id="act_t", workflow_id="wf_t", action_type=kind, risk_level=risk,
        parameters={"order_id": order_id}, status="VALIDATED", idempotency_key="key-1",
    ))
    db.commit()


def test_cancel_runs_only_once(seeded):
    with SessionLocal() as db:
        make_action(db, "CANCEL_ORDER", "12345", "MEDIUM")
        first = cancel_order(db, order_id="12345", idempotency_key="key-1")
        db.commit()
        second = cancel_order(db, order_id="12345", idempotency_key="key-1")
    assert (first["status"], first["already_done"]) == ("CANCELLED", False)
    assert second["already_done"] is True


def test_no_action_no_cancel(seeded):
    with SessionLocal() as db, pytest.raises(ToolError):
        cancel_order(db, order_id="12345", idempotency_key="made-up")


def test_refund_needs_approval(seeded):
    with SessionLocal() as db:
        make_action(db, "REQUEST_REFUND", "12347", "HIGH")
        with pytest.raises(ToolError, match="approval required"):
            request_refund(db, order_id="12347", reason="damaged", idempotency_key="key-1")