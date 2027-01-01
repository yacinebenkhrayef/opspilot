from sqlalchemy.orm import Session

from app.models.tables import WorkflowEvent


def add_event(db: Session, workflow_id: str, event_type: str, **details) -> None:
    db.add(WorkflowEvent(workflow_id=workflow_id, event_type=event_type, details=details))