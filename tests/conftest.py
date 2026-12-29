import os

# Must be set before anything from "app" is imported.
os.environ["DATABASE_URL"] = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://opspilot:opspilot@localhost:5433/opspilot_test",
)

import pytest
from fastapi.testclient import TestClient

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