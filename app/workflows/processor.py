"""RECEIVED -> understand -> context -> propose -> validate."""
from datetime import UTC, datetime

from sqlalchemy.orm import Session
from ulid import ULID

from app.agents import agent
from app.agents.llm import LLMClient, LLMInvalidOutput, LLMUnavailable, redact
from app.agents.schemas import ActionType, Intent
from app.config import settings
from app.models.enums import WorkflowState as S
from app.models.tables import Action, Order, Workflow, WorkflowEvent
from app.rules.policies import validate_action
from app.rules.risk import assess_risk
from app.tools.orders import get_order
from app.workflows.state_machine import InvalidTransition, transition


def add_event(db: Session, workflow_id: str, event_type: str, **details) -> None:
    db.add(WorkflowEvent(workflow_id=workflow_id, event_type=event_type, details=details))


def log_calls(db: Session, workflow_id: str, step: str, calls: list[dict]) -> None:
    for call in calls:
        add_event(db, workflow_id, "LLM_CALL", step=step, **call)


def process_workflow(db: Session, workflow_id: str, llm: LLMClient) -> Workflow:
    # The lock stops two requests from processing the same workflow.
    workflow = db.get(Workflow, workflow_id, with_for_update=True)
    if workflow is None:
        raise LookupError(workflow_id)
    if workflow.current_state != S.RECEIVED:
        raise InvalidTransition(f"already processed: {workflow.current_state}")
    try:
        _run(db, workflow, llm)
    except LLMInvalidOutput as exc:
        log_calls(db, workflow_id, "failed", exc.calls)
        transition(db, workflow, S.NEEDS_INTERVENTION, reason="invalid_llm_output")
    except LLMUnavailable as exc:
        db.rollback()  # stay in RECEIVED so it can be processed again
        add_event(db, workflow_id, "LLM_ERROR", error=str(exc))
        db.commit()
        raise
    db.commit()
    db.refresh(workflow)
    return workflow


def _run(db: Session, workflow: Workflow, llm: LLMClient) -> None:
    def escalate(reason: str) -> None:
        transition(db, workflow, S.NEEDS_INTERVENTION, reason=reason)

    # 1. Understand
    understanding, calls = agent.understand(llm, workflow.message)
    log_calls(db, workflow.id, "understand", calls)
    workflow.intent = understanding.intent
    entities = understanding.entities.model_dump(exclude_none=True)
    transition(
        db, workflow, S.CLASSIFIED,
        intent=understanding.intent,
        confidence=understanding.confidence,
        entities=redact(entities),
    )
    if understanding.intent == Intent.UNKNOWN:
        return escalate("unknown_intent")
    if understanding.confidence < settings.min_confidence:
        return escalate("low_confidence")

    # 2. Decide which order we are talking about
    given = (workflow.order_id or "").lstrip("#") or None
    found = understanding.entities.order_id
    if found and found not in workflow.message:
        found = None  # the model made it up
    if given and found and given != found:
        return escalate("conflicting_order_ids")
    order_id = given or found
    if not order_id:
        return escalate("missing_order_id")
    # Only the ID sent with the request counts, never one typed in the message.
    if not workflow.customer_id:
        return escalate("missing_customer_id")

    # 3. Retrieve context
    order = db.get(Order, order_id)
    if order is None:
        return escalate("order_not_found")
    workflow.order_id = order.id
    context = {
        "order_id": order.id,
        "status": order.status,
        "total": str(order.total_amount),
        "days_since_delivery": (
            (datetime.now(UTC) - order.delivered_at).days if order.delivered_at else None
        ),
    }
    transition(db, workflow, S.CONTEXT_RETRIEVED, **context)

    # 4. Propose
    proposal, calls = agent.propose(llm, workflow.message, understanding.intent, context)
    log_calls(db, workflow.id, "propose", calls)
    parameters = proposal.model_dump(mode="json", exclude={"action"}, exclude_none=True)
    transition(db, workflow, S.ACTION_PROPOSED, action=proposal.action, **redact(parameters))

    # 5. Validate, without the LLM
    errors = validate_action(
        proposal,
        intent=understanding.intent,
        order=order,
        customer_id=workflow.customer_id,
        message=workflow.message,
    )
    risk = assess_risk(proposal.action, order.total_amount)
    action_id = f"act_{ULID()}"
    action = Action(
        id=action_id,
        workflow_id=workflow.id,
        action_type=proposal.action,
        parameters=parameters,
        status="REJECTED" if errors else "VALIDATED",
        risk_level=risk,
        idempotency_key=f"{workflow.id}:{action_id}",
    )
    db.add(action)
    workflow.risk_level = risk
    if errors:
        return transition(db, workflow, S.REJECTED, errors=errors)
    transition(db, workflow, S.VALIDATED, risk=risk)

    # Read-only actions are safe to run now. Writes wait for Weeks 3 and 4.
    if proposal.action == ActionType.CHECK_STATUS:
        transition(db, workflow, S.EXECUTING)
        add_event(db, workflow.id, "TOOL_CALL", tool="get_order", result=get_order(db, order_id=order.id))
        action.status = "COMPLETED"
        action.completed_at = datetime.now(UTC)
        transition(db, workflow, S.COMPLETED)