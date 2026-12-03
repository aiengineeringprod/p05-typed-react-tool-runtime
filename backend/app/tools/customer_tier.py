"""Read-only customer tier lookup. Returns the loyalty tier and country code only, never the name."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .base import Tool, ToolContext, ToolFailure
from .data import TENANTS


class CustomerTierInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str = Field(pattern=r"^CUS-\d{4}$", description="Customer identifier, e.g. CUS-0001")


class CustomerTierOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str
    tier: Literal["standard", "gold", "platinum"]
    region: str = Field(pattern=r"^[A-Z]{2}$", description="ISO 3166 alpha-2 country code")


async def handle(context: ToolContext, args: CustomerTierInput) -> CustomerTierOutput:
    customer = TENANTS.get(context.tenant_id, {}).get("customers", {}).get(args.customer_id)
    if customer is None:
        raise ToolFailure("CUSTOMER_NOT_FOUND", "No customer with that ID in this tenant")
    return CustomerTierOutput(
        customer_id=args.customer_id, tier=customer["tier"], region=customer["region"]
    )


TOOL = Tool(
    name="customer_tier",
    version="1.0.0",
    description="Read the loyalty tier and country code of one customer in the caller's tenant.",
    required_scope="customers:read",
    input_model=CustomerTierInput,
    output_model=CustomerTierOutput,
    handler=handle,
    timeout_seconds=2.0,
)
