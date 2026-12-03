"""The planner interface. A planner proposes the next action; it never executes anything."""

from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field


class PlannerError(Exception):
    """The planner could not produce a valid decision. The message is fixed and safe to show."""

    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(code)


class PlannerDecision(BaseModel):
    """One model turn: a short rationale and either a tool proposal or a final answer."""

    model_config = ConfigDict(extra="forbid")

    thought: str = Field(max_length=600)
    action: Literal["call_tool", "final"]
    tool: str | None = Field(default=None, max_length=80)
    arguments: dict[str, Any] = Field(default_factory=dict)
    answer: str | None = Field(default=None, max_length=1000)


class Planner(Protocol):
    name: str
    model: str | None
    configured: bool

    async def decide(
        self,
        *,
        goal: str,
        history: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        scenario: str,
    ) -> PlannerDecision: ...
