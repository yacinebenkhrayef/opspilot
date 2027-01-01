"""Runs a validated action: timeout, retries, failure states."""
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.enums import WorkflowState as S
from app.models.tables import Action, Approval, Workflow
from app.rules.risk import requires_approval
from app.tools.gateway import ToolTimeout, call_tool, tool_arguments
from app.tools.orders import ToolError, TransientToolError
from app.workflows.events import add_event
from app.workflows.retry import backoff
from app.workflows.state_machine import InvalidTransition, transition

RESUMABLE = (S.VALIDATED, S.APPROVED, S.EXECUTING, S.RETRYING)


def _lock(db: Session, workflow_id: str) -> Workflow:
    workflow = db.get(Workflow, workflow_id, with_for_update=True)
    if workflow is None:
        raise LookupError(workflow_id)
    return workflow


def execute_workflow(db: Session, workflow_id: str) -> Workflow:
    workflow = _lock(db, workflow_id)
    if workflow.current_state not in RESUMABLE:
        raise InvalidTransition(f"nothing to execute in {workflow.current_state}")
    action = db.scalar(
        select(Action).where(Action.workflow_id == workflow_id, Action.status == "VALIDATED")
    )
    if action is None:
        raise InvalidTransition("no validated action")

    # High-risk actions stop here. Week 4 adds the approve and reject endpoints.
    if workflow.current_state == S.VALIDATED and requires_approval(action.risk_level):
        db.add(Approval(workflow_id=workflow_id, action_id=action.id))
        transition(db, workflow, S.WAITING_FOR_APPROVAL, risk=action.risk_level)
        db.commit()
        return workflow

    if workflow.current_state != S.EXECUTING:
        transition(db, workflow, S.EXECUTING)
    db.commit()  # saved BEFORE the tool runs, so a crash can be recovered

    args = tool_arguments(action)
    for attempt in range(1, settings.max_attempts + 1):
        add_event(
            db, workflow_id, "TOOL_CALL",
            tool=action.action_type, attempt=attempt, idempotency_key=action.idempotency_key,
        )
        db.commit()
        result, error = None, None
        try:
            result = call_tool(action.action_type, args)
        except ToolError as exc:
            error = exc

        workflow = _lock(db, workflow_id)
        if workflow.current_state != S.EXECUTING:  # another worker finished it
            db.commit()
            return workflow

        if error is None:
            action.status = "COMPLETED"
            action.completed_at = datetime.now(UTC)
            add_event(db, workflow_id, "TOOL_RESULT", result=result)
            transition(db, workflow, S.COMPLETED)
            db.commit()
            return workflow

        retryable = isinstance(error, TransientToolError)
        add_event(
            db, workflow_id, "TOOL_ERROR",
            attempt=attempt, error=str(error), retryable=retryable,
        )
        transition(db, workflow, S.FAILED, error=str(error))
        if retryable and attempt < settings.max_attempts:
            transition(db, workflow, S.RETRYING, next_attempt=attempt + 1)
            transition(db, workflow, S.EXECUTING)
            db.commit()
            backoff(attempt)
            continue

        action.status = "FAILED"
        if retryable:
            transition(
                db, workflow, S.NEEDS_INTERVENTION,
                reason="retries_exhausted",
                outcome_unknown=isinstance(error, ToolTimeout),
            )
        db.commit()
        return workflow