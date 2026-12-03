import pytest
from pydantic import ValidationError

from app.tools import ALL_TOOLS, default_registry
from app.tools.base import ToolContext, ToolFailure
from app.tools.calculate_refund import CalculateRefundInput
from app.tools.calculate_refund import handle as calculate
from app.tools.customer_tier import CustomerTierInput
from app.tools.customer_tier import handle as customer_tier
from app.tools.order_status import OrderStatusInput
from app.tools.order_status import handle as order_status
from app.tools.policy_lookup import PolicyLookupInput
from app.tools.policy_lookup import handle as policy_lookup

LAB = ToolContext(tenant_id="learning-lab")
PARTNER = ToolContext(tenant_id="partner-lab")


async def test_order_status_returns_operational_fields_only():
    result = (await order_status(LAB, OrderStatusInput(order_id="ORD-1001"))).model_dump()
    assert result["status"] == "delivered"
    assert result["days_since_delivery"] == 13
    assert "contact_email" not in result
    assert "buyer" not in str(result)


async def test_order_status_is_tenant_scoped():
    with pytest.raises(ToolFailure) as exc:
        await order_status(PARTNER, OrderStatusInput(order_id="ORD-1001"))
    assert exc.value.code == "ORDER_NOT_FOUND"
    partner_order = await order_status(PARTNER, OrderStatusInput(order_id="ORD-2001"))
    assert partner_order.customer_id == "CUS-0901"


@pytest.mark.parametrize("bad", ["ORD-1001; DROP", "ord-1001", "ORD-100", "ORD-10011", ""])
def test_order_id_pattern_rejects_malformed_values(bad):
    with pytest.raises(ValidationError):
        OrderStatusInput(order_id=bad)


async def test_undelivered_order_has_no_delivery_age():
    result = await order_status(LAB, OrderStatusInput(order_id="ORD-1002"))
    assert result.days_since_delivery is None
    assert result.eta_date is not None


async def test_customer_tier_never_returns_the_name():
    result = await customer_tier(LAB, CustomerTierInput(customer_id="CUS-0001"))
    assert result.model_dump() == {"customer_id": "CUS-0001", "tier": "gold", "region": "DE"}
    with pytest.raises(ToolFailure):
        await customer_tier(PARTNER, CustomerTierInput(customer_id="CUS-0001"))


async def test_policy_lookup_labels_untrusted_content():
    shipping = await policy_lookup(LAB, PolicyLookupInput(topic="shipping"))
    assert shipping.trust == "untrusted-content"
    assert len(shipping.clauses) <= 5
    refunds = await policy_lookup(LAB, PolicyLookupInput(topic="refunds"))
    assert refunds.trust == "controlled-document"


def test_policy_lookup_rejects_unknown_topic():
    with pytest.raises(ValidationError):
        PolicyLookupInput(topic="crypto")


@pytest.mark.parametrize(
    "tier,days,eligible",
    [("standard", 30, True), ("standard", 31, False), ("gold", 45, True), ("gold", 46, False), ("platinum", 60, True), ("platinum", 61, False)],
)
async def test_refund_window_boundaries(tier, days, eligible):
    result = await calculate(LAB, CalculateRefundInput(amount_cents=1000, days_since_delivery=days, tier=tier))
    assert result.eligible is eligible
    assert result.refund_cents == (1000 if eligible else 0)


@pytest.mark.parametrize("kwargs", [{"amount_cents": -1}, {"days_since_delivery": 3651}, {"tier": "vip"}])
def test_refund_inputs_are_bounded(kwargs):
    base = {"amount_cents": 1000, "days_since_delivery": 10, "tier": "gold"}
    with pytest.raises(ValidationError):
        CalculateRefundInput(**{**base, **kwargs})


def test_every_tool_declares_a_scope_timeout_and_schemas():
    registry = default_registry()
    assert registry.names() == sorted(t.name for t in ALL_TOOLS)
    for tool in registry:
        descriptor = tool.descriptor(allowed=True)
        assert descriptor["required_scope"].count(":") == 1
        assert descriptor["timeout_seconds"] > 0
        assert descriptor["side_effects"] is False
        assert descriptor["input_schema"]["type"] == "object"
        assert descriptor["output_schema"]["type"] == "object"


def test_registry_is_deny_by_default_and_rejects_duplicates():
    from app.tools.registry import ToolRegistry

    registry = default_registry()
    assert registry.get("delete_order") is None
    with pytest.raises(ValueError):
        ToolRegistry([registry.get("order_status"), registry.get("order_status")])
