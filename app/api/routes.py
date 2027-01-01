from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.llm import LLMClient, LLMUnavailable, get_llm
from app.api.schemas import ActionOut, EventOut, OrderOut, WorkflowCreate, WorkflowOut
from app.database import get_db
from app.models.tables import Action, Order, Workflow
from app.services import workflow_service
from app.workflows.processor import process_workflow
from app.workflows.state_machine import InvalidTransition
from app.workflows.executor import execute_workflow

router = APIRouter(prefix="/api")


def get_or_404(db: Session, model, key: str):
    item = db.get(model, key)
    if item is None:
        raise HTTPException(404, f"{model.__name__} not found")
    return item


@router.post("/workflows", response_model=WorkflowOut, status_code=201)
def create_workflow(body: WorkflowCreate, db: Session = Depends(get_db)):
    return workflow_service.create_workflow(
        db, body.message, body.order_id, body.customer_id
    )


@router.get("/workflows", response_model=list[WorkflowOut])
def list_workflows(db: Session = Depends(get_db)):
    return workflow_service.list_workflows(db)


@router.get("/workflows/{workflow_id}", response_model=WorkflowOut)
def get_workflow(workflow_id: str, db: Session = Depends(get_db)):
    return get_or_404(db, Workflow, workflow_id)


@router.get("/workflows/{workflow_id}/events", response_model=list[EventOut])
def get_events(workflow_id: str, db: Session = Depends(get_db)):
    get_or_404(db, Workflow, workflow_id)
    return workflow_service.list_events(db, workflow_id)


@router.get("/orders/{order_id}", response_model=OrderOut)
def get_order(order_id: str, db: Session = Depends(get_db)):
    return get_or_404(db, Order, order_id)


@router.post("/workflows/{workflow_id}/process", response_model=WorkflowOut)
def process(
    workflow_id: str, db: Session = Depends(get_db), llm: LLMClient = Depends(get_llm)
):
    try:
        return process_workflow(db, workflow_id, llm)
    except LookupError:
        raise HTTPException(404, "Workflow not found")
    except InvalidTransition as exc:
        raise HTTPException(409, str(exc))
    except LLMUnavailable as exc:
        raise HTTPException(503, str(exc))


@router.get("/workflows/{workflow_id}/actions", response_model=list[ActionOut])
def get_actions(workflow_id: str, db: Session = Depends(get_db)):
    get_or_404(db, Workflow, workflow_id)
    return list(db.scalars(select(Action).where(Action.workflow_id == workflow_id)))

@router.post("/workflows/{workflow_id}/execute", response_model=WorkflowOut)
def execute(workflow_id: str, db: Session = Depends(get_db)):
    """Manually resume an interrupted workflow."""
    try:
        return execute_workflow(db, workflow_id)
    except LookupError:
        raise HTTPException(404, "Workflow not found")
    except InvalidTransition as exc:
        raise HTTPException(409, str(exc))