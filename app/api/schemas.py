from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class WorkflowCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    message: str = Field(min_length=1, max_length=2000)
    order_id: str | None = Field(default=None, max_length=32)
    customer_id: str | None = Field(default=None, max_length=32)

    @field_validator("message", "order_id", "customer_id")
    @classmethod
    def no_null_bytes(cls, value: str | None) -> str | None:
        if value and "\x00" in value:
            raise ValueError("null bytes are not allowed")
        return value or None


class WorkflowOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    message: str
    order_id: str | None
    customer_id: str | None
    current_state: str
    intent: str | None
    risk_level: str | None
    created_at: datetime
    updated_at: datetime


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_type: str
    previous_state: str | None
    new_state: str | None
    details: dict
    created_at: datetime


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    customer_id: str
    status: str
    total_amount: Decimal
    shipping_address: str
    created_at: datetime
    shipped_at: datetime | None
    delivered_at: datetime | None

class ActionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    action_type: str
    parameters: dict
    status: str
    risk_level: str | None
    idempotency_key: str
    created_at: datetime
    completed_at: datetime | None