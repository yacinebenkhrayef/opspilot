from sqlalchemy.orm import Session

from app.models.enums import WorkflowState as S
from app.models.tables import Workflow, WorkflowEvent

TRANSITIONS: dict[S, set[S]] = {
    S.RECEIVED: {S.CLASSIFIED, S.FAILED, S.NEEDS_INTERVENTION},
    S.CLASSIFIED: {S.CONTEXT_RETRIEVED, S.FAILED, S.NEEDS_INTERVENTION},
    S.CONTEXT_RETRIEVED: {S.ACTION_PROPOSED, S.FAILED, S.NEEDS_INTERVENTION},
    S.ACTION_PROPOSED: {S.VALIDATED, S.REJECTED, S.FAILED, S.NEEDS_INTERVENTION},
    S.VALIDATED: {S.EXECUTING, S.WAITING_FOR_APPROVAL, S.FAILED},
    S.WAITING_FOR_APPROVAL: {S.APPROVED, S.REJECTED},
    S.APPROVED: {S.EXECUTING, S.FAILED},
    S.EXECUTING: {S.COMPLETED, S.FAILED},
    S.FAILED: {S.RETRYING, S.NEEDS_INTERVENTION},
    S.RETRYING: {S.EXECUTING, S.NEEDS_INTERVENTION},
    S.COMPLETED: set(),
    S.REJECTED: set(),
    S.NEEDS_INTERVENTION: set(),
}


class InvalidTransition(Exception):
    pass


def can_transition(current: S, new: S) -> bool:
    return new in TRANSITIONS[current]


def transition(db: Session, workflow: Workflow, new: S, **details) -> None:
    """Change state and record the event. The caller commits, so both are atomic."""
    current = S(workflow.current_state)
    if not can_transition(current, new):
        raise InvalidTransition(f"{current} -> {new} is not allowed")
    workflow.current_state = new
    db.add(
        WorkflowEvent(
            workflow_id=workflow.id,
            event_type="STATE_CHANGED",
            previous_state=current,
            new_state=new,
            details=details,
        )
    )