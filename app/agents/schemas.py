from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Intent(StrEnum):
    ORDER_STATUS = "ORDER_STATUS"
    ORDER_CANCELLATION = "ORDER_CANCELLATION"
    REFUND_REQUEST = "REFUND_REQUEST"
    ADDRESS_CHANGE = "ADDRESS_CHANGE"
    DAMAGED_ORDER = "DAMAGED_ORDER"
    UNKNOWN = "UNKNOWN"


class ActionType(StrEnum):
    CHECK_STATUS = "CHECK_STATUS"
    CANCEL_ORDER = "CANCEL_ORDER"
    REQUEST_REFUND = "REQUEST_REFUND"
    CHANGE_ADDRESS = "CHANGE_ADDRESS"
    CREATE_DAMAGE_REPORT = "CREATE_DAMAGE_REPORT"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("order_id", mode="before", check_fields=False)
    @classmethod
    def clean_order_id(cls, value):
        if isinstance(value, int):
            value = str(value)
        if isinstance(value, str):
            value = value.strip().lstrip("#")
        return value or None


class Entities(Strict):
    order_id: str | None = Field(default=None, max_length=32)
    new_address: str | None = Field(default=None, max_length=300)
    reason: str | None = Field(default=None, max_length=300)
    damage_description: str | None = Field(default=None, max_length=500)
    customer_id: str | None = Field(default=None, max_length=32)


class Understanding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent: Intent
    confidence: float = Field(ge=0, le=1)
    entities: Entities = Field(default_factory=Entities)


class ActionProposal(Strict):
    action: ActionType
    order_id: str = Field(max_length=32)
    new_address: str | None = Field(default=None, max_length=300)
    reason: str | None = Field(default=None, max_length=300)
    description: str | None = Field(default=None, max_length=500)