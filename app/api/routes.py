from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.schemas import EventOut, OrderOut, WorkflowCreate, WorkflowOut
from app.database import get_db
from app.models.tables import Order, Workflow
from app.services import workflow_service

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