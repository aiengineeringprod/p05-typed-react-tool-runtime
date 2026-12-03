from app.contracts import Principal
from app.policy import authorize
from app.tools import default_registry
from tests.helpers import LAB

REGISTRY = default_registry()


def test_unknown_tool_is_denied_by_default():
    verdict = authorize(LAB, REGISTRY, "delete_order", {"order_id": "ORD-1001"})
    assert not verdict.allowed
    assert verdict.code == "TOOL_NOT_FOUND"
    assert verdict.tool is None


def test_missing_tool_name_is_denied():
    assert authorize(LAB, REGISTRY, None, {}).code == "TOOL_NOT_FOUND"


def test_caller_without_scope_is_denied_before_validation():
    readonly = Principal(tenant_id="learning-lab", caller_id="viewer", role="engineer", scopes=["policy:read"])
    verdict = authorize(readonly, REGISTRY, "order_status", {"order_id": "ORD-1001"})
    assert verdict.code == "TOOL_NOT_PERMITTED"
    assert verdict.category == "authorization"


def test_identity_fields_in_a_proposal_are_rejected():
    verdict = authorize(LAB, REGISTRY, "order_status", {"order_id": "ORD-1001", "tenant_id": "partner-lab"})
    assert verdict.code == "TENANT_ARGUMENT_REJECTED"
    assert verdict.validated is None


def test_validation_names_fields_but_never_echoes_values():
    secret_looking = "ORD-1001; DROP TABLE tool_runs"
    verdict = authorize(LAB, REGISTRY, "order_status", {"order_id": secret_looking})
    assert verdict.code == "VALIDATION_FAILED"
    assert "order_id" in verdict.message
    assert "DROP" not in verdict.message


def test_valid_proposal_returns_validated_arguments():
    verdict = authorize(LAB, REGISTRY, "calculate_refund", {"amount_cents": 500, "days_since_delivery": 3, "tier": "gold"})
    assert verdict.allowed
    assert verdict.validated == {"amount_cents": 500, "days_since_delivery": 3, "tier": "gold"}
    assert verdict.policy_version.startswith("p05-policy-")
