import httpx
from sqlalchemy import func, select

from app.agents.llm import RetryingLLMClient
from app.agents.schemas import Understanding
from app.config import settings
from app.database import SessionLocal
from app.models.tables import DamageReport, ToolExecution
from app.tools.gateway import faults
from app.workflows.recovery import recover_workflows


def run(client, use_llm, intent, action, message, customer_id, **params):
    order_id = params.pop("order_id")
    use_llm(
        {"intent": intent, "confidence": 0.9, "entities": {"order_id": order_id}},
        {"action": action, "order_id": order_id, **params},
    )
    created = client.post(
        "/api/workflows", json={"message": message, "customer_id": customer_id}
    ).json()
    return client.post(f"/api/workflows/{created['id']}/process").json()


def cancel(client, use_llm):
    return run(client, use_llm, "ORDER_CANCELLATION", "CANCEL_ORDER",
               "Cancel 12345", "C001", order_id="12345")


def count(model):
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(model))


def test_lost_response_is_not_repeated(seeded, use_llm):
    faults.append("lost_response")
    body = cancel(seeded, use_llm)
    assert body["current_state"] == "COMPLETED"
    assert count(ToolExecution) == 1


def test_retries_run_out(seeded, use_llm):
    faults.extend(["error"] * 3)
    assert cancel(seeded, use_llm)["current_state"] == "NEEDS_INTERVENTION"
    assert seeded.get("/api/orders/12345").json()["status"] == "PROCESSING"


def test_refund_waits_for_approval_even_after_restart(seeded, use_llm):
    body = run(seeded, use_llm, "REFUND_REQUEST", "REQUEST_REFUND",
               "Refund 12347, broken", "C002", order_id="12347", reason="broken")
    assert body["current_state"] == "WAITING_FOR_APPROVAL"
    assert recover_workflows() == []
    assert seeded.get("/api/orders/12347").json()["status"] == "DELIVERED"


def test_change_address(seeded, use_llm):
    body = run(seeded, use_llm, "ADDRESS_CHANGE", "CHANGE_ADDRESS",
               "Send 12345 to 5 Olive Road, Sfax", "C001",
               order_id="12345", new_address="5 Olive Road, Sfax")
    assert body["current_state"] == "COMPLETED"
    assert seeded.get("/api/orders/12345").json()["shipping_address"] == "5 Olive Road, Sfax"


def test_one_damage_report_per_order(seeded, use_llm):
    for _ in range(2):
        body = run(seeded, use_llm, "DAMAGED_ORDER", "CREATE_DAMAGE_REPORT",
                   "12347 arrived cracked", "C002", order_id="12347", description="cracked")
        assert body["current_state"] == "COMPLETED"
    assert count(DamageReport) == 1


def test_llm_rate_limit_is_retried(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    statuses = [429, 503, 200]

    def handler(request):
        content = '{"intent": "UNKNOWN", "confidence": 1}'
        return httpx.Response(statuses.pop(0), json={"choices": [{"message": {"content": content}}]})

    client = RetryingLLMClient(httpx.MockTransport(handler))
    result, _ = client.complete("s", "u", Understanding)
    assert result.intent == "UNKNOWN"
    assert statuses == []