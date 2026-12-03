"""Pure, read-only refund eligibility calculation.

Boundary rule: a request on exactly the window's last day is still eligible. One day later is not.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .base import Tool, ToolContext
from .data import REFUND_WINDOW_DAYS


class CalculateRefundInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount_cents: int = Field(ge=0, le=10_000_000)
    days_since_delivery: int = Field(ge=0, le=3650)
    tier: Literal["standard", "gold", "platinum"]


class CalculateRefundOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    eligible: bool
    refund_cents: int = Field(ge=0)
    window_days: int = Field(ge=1)
    rule: str


async def handle(context: ToolContext, args: CalculateRefundInput) -> CalculateRefundOutput:
    window = REFUND_WINDOW_DAYS[args.tier]
    eligible = args.days_since_delivery <= window
    return CalculateRefundOutput(
        eligible=eligible,
        refund_cents=args.amount_cents if eligible else 0,
        window_days=window,
        rule=f"{args.tier} window is {window} days; request is on day {args.days_since_delivery}",
    )


TOOL = Tool(
    name="calculate_refund",
    version="1.0.0",
    description="Compute refund eligibility and the refundable amount for a tier and a delivery age.",
    required_scope="finance:calculate",
    input_model=CalculateRefundInput,
    output_model=CalculateRefundOutput,
    handler=handle,
    timeout_seconds=1.0,
)
