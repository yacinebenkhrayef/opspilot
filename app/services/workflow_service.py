from sqlalchemy import select
from sqlalchemy.orm import Session
from ulid import ULID

from app.models.enums import WorkflowState
from app.models.tables import Workflow, WorkflowEvent


def create_workflow(
    db: Session, message: str, order_id: str | None, customer_id: str | None
) -> Workflow:
    workflow = Workflow(
        id=f"wf_{ULID()}",
        message=message,
        order_id=order_id,
        customer_id=customer_id,
        current_state=WorkflowState.RECEIVED,
    )
    db.add(workflow)
    db.flush()  # insert the workflow before the event that references it
    db.add(
        WorkflowEvent(
            workflow_id=workflow.id,
            event_type="REQUEST_RECEIVED",
            new_state=WorkflowState.RECEIVED,
        )
    )
    db.commit()
    db.refresh(workflow)
    return workflow


def list_workflows(db: Session, limit: int = 50) -> list[Workflow]:
    query = select(Workflow).order_by(Workflow.created_at.desc()).limit(limit)
    return list(db.scalars(query))


def list_events(db: Session, workflow_id: str) -> list[WorkflowEvent]:
    query = (
        select(WorkflowEvent)
        .where(WorkflowEvent.workflow_id == workflow_id)
        .order_by(WorkflowEvent.id)
    )
    return list(db.scalars(query))