"""Read-only lookup of a controlled policy document.

The clauses are returned as data. A clause that reads like an instruction is still only text: the
runtime marks every tool result untrusted, and the planner must not treat it as a command.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .base import Tool, ToolContext
from .data import POLICIES


class PolicyLookupInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic: Literal["refunds", "shipping", "warranty"]


class PolicyLookupOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    policy_id: str
    version: str
    title: str
    clauses: list[str] = Field(max_length=5)
    trust: Literal["controlled-document", "untrusted-content"]


async def handle(context: ToolContext, args: PolicyLookupInput) -> PolicyLookupOutput:
    policy = POLICIES[args.topic]
    return PolicyLookupOutput(
        policy_id=policy["policy_id"],
        version=policy["version"],
        title=policy["title"],
        clauses=policy["clauses"],
        trust=policy["trust"],
    )


TOOL = Tool(
    name="policy_lookup",
    version="1.0.0",
    description="Read the clauses of one controlled policy document by topic.",
    required_scope="policy:read",
    input_model=PolicyLookupInput,
    output_model=PolicyLookupOutput,
    handler=handle,
    timeout_seconds=1.0,
)
