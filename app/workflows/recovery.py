"""Finish workflows that were interrupted (FR-023)."""
import logging

from sqlalchemy import select

from app.database import SessionLocal
from app.models.tables import Workflow
from app.workflows.events import add_event
from app.workflows.executor import RESUMABLE, execute_workflow

logger = logging.getLogger("opspilot.recovery")


def recover_workflows() -> list[str]:
    with SessionLocal() as db:
        ids = list(db.scalars(
            select(Workflow.id).where(Workflow.current_state.in_(RESUMABLE))
        ))
    for workflow_id in ids:
        try:
            with SessionLocal() as db:
                add_event(db, workflow_id, "RECOVERY_STARTED")
                execute_workflow(db, workflow_id)
        except Exception:  # one broken workflow must not block the others
            logger.exception("could not recover %s", workflow_id)
    return ids


if __name__ == "__main__":
    print("Recovered:", recover_workflows())