"""Tool catalogue. Each tool lives in its own module and is registered here explicitly."""

from .calculate_refund import TOOL as CALCULATE_REFUND
from .customer_tier import TOOL as CUSTOMER_TIER
from .order_status import TOOL as ORDER_STATUS
from .policy_lookup import TOOL as POLICY_LOOKUP
from .registry import ToolRegistry

ALL_TOOLS = (ORDER_STATUS, CUSTOMER_TIER, POLICY_LOOKUP, CALCULATE_REFUND)


def default_registry() -> ToolRegistry:
    return ToolRegistry(ALL_TOOLS)


__all__ = ["ALL_TOOLS", "ToolRegistry", "default_registry"]
