"""The tool contract shared by every tool file.

A tool is a typed, versioned, read-only function. The runtime supplies the tenant from the
authenticated principal through ToolContext; a tool never reads tenant identity from its arguments.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel


class ToolFailure(Exception):
    """An expected, non-retryable business failure, such as an unknown identifier."""

    def __init__(self, code: str, message: str, category: str = "not_found"):
        self.code = code
        self.message = message
        self.category = category
        super().__init__(code)


@dataclass(frozen=True)
class ToolContext:
    tenant_id: str


Handler = Callable[[ToolContext, Any], Awaitable[BaseModel]]


@dataclass(frozen=True)
class Tool:
    name: str
    version: str
    description: str
    required_scope: str
    input_model: type[BaseModel]
    output_model: type[BaseModel]
    handler: Handler
    timeout_seconds: float = 2.0
    side_effects: bool = False
    idempotent: bool = True

    async def run(self, context: ToolContext, arguments: BaseModel) -> BaseModel:
        return await self.handler(context, arguments)

    def descriptor(self, allowed: bool) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "required_scope": self.required_scope,
            "side_effects": self.side_effects,
            "idempotent": self.idempotent,
            "timeout_seconds": self.timeout_seconds,
            "allowed_for_caller": allowed,
            "input_schema": self.input_model.model_json_schema(),
            "output_schema": self.output_model.model_json_schema(),
        }
