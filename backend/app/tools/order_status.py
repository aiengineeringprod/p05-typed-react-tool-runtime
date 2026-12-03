"""Read-only order lookup, scoped to the caller's tenant.

Returns the fields a support agent needs. It never returns the buyer's contact details.
"""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .base import Tool, ToolContext, ToolFailure
from .data import AS_OF, TENANTS


class OrderStatusInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str = Field(pattern=r"^ORD-\d{4}$", description="Order identifier, e.g. ORD-1001")


class OrderStatusOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str
    customer_id: str
    status: Literal["in_transit", "delivered", "cancelled"]
    carrier: str | None
    eta_date: date | None
    total_cents: int = Field(ge=0)
    days_since_delivery: int | None = Field(ge=0, description="Days from delivery to the fixed clock")


async def handle(context: ToolContext, args: OrderStatusInput) -> OrderStatusOutput:
    order = TENANTS.get(context.tenant_id, {}).get("orders", {}).get(args.order_id)
    if order is None:
        raise ToolFailure("ORDER_NOT_FOUND", "No order with that ID in this tenant")
    delivered_on = order["delivered_on"]
    days = (AS_OF - delivered_on).days if delivered_on else None
    return OrderStatusOutput(
        order_id=args.order_id,
        customer_id=order["customer_id"],
        status=order["status"],
        carrier=order["carrier"],
        eta_date=order["eta_date"],
        total_cents=order["total_cents"],
        days_since_delivery=days,
    )


TOOL = Tool(
    name="order_status",
    version="1.0.0",
    description="Read the status, carrier, delivery date and total of one order in the caller's tenant.",
    required_scope="orders:read",
    input_model=OrderStatusInput,
    output_model=OrderStatusOutput,
    handler=handle,
    timeout_seconds=2.0,
)
