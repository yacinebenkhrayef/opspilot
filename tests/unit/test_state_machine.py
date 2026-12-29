import pytest

from app.models.enums import WorkflowState as S
from app.workflows.state_machine import TRANSITIONS, can_transition


def test_every_state_has_rules():
    assert set(TRANSITIONS) == set(S)


@pytest.mark.parametrize(
    "current,new",
    [
        (S.RECEIVED, S.CLASSIFIED),
        (S.VALIDATED, S.WAITING_FOR_APPROVAL),
        (S.APPROVED, S.EXECUTING),
    ],
)
def test_allowed(current, new):
    assert can_transition(current, new)


@pytest.mark.parametrize(
    "current,new",
    [
        (S.RECEIVED, S.EXECUTING),
        (S.WAITING_FOR_APPROVAL, S.EXECUTING),  # no approval bypass
        (S.REJECTED, S.EXECUTING),
        (S.COMPLETED, S.EXECUTING),  # no double execution
    ],
)
def test_forbidden(current, new):
    assert not can_transition(current, new)