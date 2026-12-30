import json

import httpx
import pytest

from app.agents.llm import LLMClient, LLMInvalidOutput, LLMUnavailable
from app.agents.schemas import Understanding
from app.config import settings

GOOD = '{"intent": "ORDER_STATUS", "confidence": 0.9, "entities": {"order_id": "#12345"}}'


def client_returning(monkeypatch, *replies, status=200):
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    queue = list(replies)

    def handler(request):
        content = queue.pop(0) if queue else ""
        body = {"choices": [{"message": {"content": content}}]}
        return httpx.Response(status, content=json.dumps(body))

    return LLMClient(httpx.MockTransport(handler))


def test_invalid_output_is_corrected_once(monkeypatch):
    llm = client_returning(monkeypatch, "not json", GOOD)
    result, calls = llm.complete("s", "u", Understanding)
    assert result.entities.order_id == "12345"
    assert len(calls) == 2


def test_two_invalid_outputs_raise(monkeypatch):
    llm = client_returning(monkeypatch, "{}", '{"intent": "DELETE_DATABASE"}')
    with pytest.raises(LLMInvalidOutput):
        llm.complete("s", "u", Understanding)


def test_rate_limit_is_reported(monkeypatch):
    llm = client_returning(monkeypatch, status=429)
    with pytest.raises(LLMUnavailable, match="429"):
        llm.complete("s", "u", Understanding)