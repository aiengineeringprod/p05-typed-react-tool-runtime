import pytest
from pydantic import ValidationError

from app.contracts import Principal
from tests.helpers import make_request


def test_request_rejects_identity_fields_it_does_not_declare():
    with pytest.raises(ValidationError):
        make_request(role="operator")


def test_request_rejects_unknown_planner_and_scenario():
    with pytest.raises(ValidationError):
        make_request(planner="other_vendor")
    with pytest.raises(ValidationError):
        make_request(scenario="delete_everything")


@pytest.mark.parametrize("steps,valid", [(0, False), (1, True), (8, True), (9, False)])
def test_step_budget_boundaries(steps, valid):
    if valid:
        assert make_request(max_steps=steps).max_steps == steps
    else:
        with pytest.raises(ValidationError):
            make_request(max_steps=steps)


@pytest.mark.parametrize("deadline,valid", [(0.4, False), (0.5, True), (30.0, True), (30.1, False)])
def test_deadline_boundaries(deadline, valid):
    if valid:
        assert make_request(deadline_seconds=deadline).deadline_seconds == deadline
    else:
        with pytest.raises(ValidationError):
            make_request(deadline_seconds=deadline)


def test_retry_budget_is_capped_at_two():
    assert make_request(max_tool_retries=2).max_tool_retries == 2
    with pytest.raises(ValidationError):
        make_request(max_tool_retries=3)


def test_goal_length_bounds():
    with pytest.raises(ValidationError):
        make_request(goal="hi")
    with pytest.raises(ValidationError):
        make_request(goal="x" * 501)


def test_fingerprint_is_stable_and_sensitive_to_payload():
    first = make_request()
    assert first.fingerprint() == make_request().fingerprint()
    assert first.fingerprint() != make_request(goal="Is ORD-1002 eligible for a refund?").fingerprint()


def test_principal_rejects_unknown_role_and_extra_fields():
    with pytest.raises(ValidationError):
        Principal(tenant_id="t", caller_id="c", role="admin")
    with pytest.raises(ValidationError):
        Principal(tenant_id="t", caller_id="c", role="engineer", is_superuser=True)
