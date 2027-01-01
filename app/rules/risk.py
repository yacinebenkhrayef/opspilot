from decimal import Decimal
from enum import StrEnum

from app.agents.schemas import ActionType as A


class RiskLevel(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


HIGH_VALUE_ORDER = Decimal("500")

def requires_approval(risk: str) -> bool:
    return risk == RiskLevel.HIGH


def assess_risk(action: A, order_total: Decimal) -> RiskLevel:
    if action == A.CHECK_STATUS:
        return RiskLevel.LOW
    if action == A.REQUEST_REFUND:
        return RiskLevel.HIGH
    if action == A.CREATE_DAMAGE_REPORT and order_total >= HIGH_VALUE_ORDER:
        return RiskLevel.HIGH
    return RiskLevel.MEDIUM