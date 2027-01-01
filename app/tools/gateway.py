"""Calls a tool with a timeout, in its own database transaction."""
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy.exc import OperationalError

from app.agents.schemas import ActionType as A
from app.config import settings
from app.database import SessionLocal
from app.models.tables import Action
from app.tools import orders
from app.tools.orders import ToolError, TransientToolError

TOOLS = {
    A.CHECK_STATUS: orders.get_order,
    A.CANCEL_ORDER: orders.cancel_order,
    A.REQUEST_REFUND: orders.request_refund,
    A.CHANGE_ADDRESS: orders.change_address,
    A.CREATE_DAMAGE_REPORT: orders.create_damage_report,
}
EXTRA_ARGUMENT = {
    A.REQUEST_REFUND: "reason",
    A.CHANGE_ADDRESS: "new_address",
    A.CREATE_DAMAGE_REPORT: "description",
}

# Simulated failures, used up one per call (tests and demos).
faults: deque[str] = deque(f.strip() for f in settings.simulate_faults.split(",") if f.strip())
_pool = ThreadPoolExecutor(max_workers=8)


class ToolTimeout(TransientToolError):
    """No answer in time. The operation may or may not have happened."""


def tool_arguments(action: Action) -> dict:
    args = {"order_id": action.parameters["order_id"]}
    if action.action_type != A.CHECK_STATUS:
        args["idempotency_key"] = action.idempotency_key
    if name := EXTRA_ARGUMENT.get(action.action_type):
        args[name] = action.parameters.get(name)
    return args


def _run(kind: str, args: dict, fault: str | None) -> dict:
    if fault == "error":
        raise TransientToolError("simulated temporary failure")
    if fault == "permanent":
        raise ToolError("simulated permanent failure")
    if fault == "timeout":  # hangs and never does the work
        time.sleep(settings.tool_timeout_seconds * 2)
        raise TransientToolError("simulated hang")
    try:
        with SessionLocal() as db:
            result = TOOLS[kind](db, **args)
            db.commit()
    except OperationalError as exc:
        raise TransientToolError("database unavailable") from exc
    if fault == "lost_response":  # the work is done but the answer never arrives
        time.sleep(settings.tool_timeout_seconds * 2)
    return result


def call_tool(kind: str, args: dict) -> dict:
    fault = faults.popleft() if faults else None
    future = _pool.submit(_run, kind, args, fault)
    try:
        return future.result(timeout=settings.tool_timeout_seconds)
    except TimeoutError as exc:
        raise ToolTimeout(f"no answer after {settings.tool_timeout_seconds}s") from exc