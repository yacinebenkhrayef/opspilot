import json
import os
from app.config import settings
from app.tools.gateway import faults

# Must be set before anything from "app" is imported.
os.environ["DATABASE_URL"] = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://opspilot:opspilot@localhost:5433/opspilot_test",
)

import pytest
from fastapi.testclient import TestClient

from app.agents.llm import LLMClient, get_llm
from app.database import Base, engine
from app.main import app
from app.models import tables  # noqa: F401  (registers the tables)


@pytest.fixture
def client():
    # This wipes the database, so refuse anything that is not a test database.
    assert engine.url.database.endswith("_test"), "Refusing to wipe a non-test DB"
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def seeded(client):
    from app.services.seed import seed

    seed()
    return client


class FakeLLM(LLMClient):
    """Returns scripted JSON replies, so tests need no key and no network."""

    def __init__(self, *replies):
        super().__init__()
        self.replies = list(replies)

    def _call(self, messages):
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        content = reply if isinstance(reply, str) else json.dumps(reply)
        return content, {"model": "fake", "latency_ms": 0}


@pytest.fixture
def use_llm():
    def install(*replies):
        app.dependency_overrides[get_llm] = lambda: FakeLLM(*replies)

    yield install
    app.dependency_overrides.clear()

@pytest.fixture(autouse=True)
def fast_and_predictable(monkeypatch):
    monkeypatch.setattr(settings, "retry_base_delay", 0)
    monkeypatch.setattr(settings, "tool_timeout_seconds", 1.0)
    faults.clear()
    yield
    faults.clear()