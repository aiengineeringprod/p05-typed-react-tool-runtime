"""Validation and authorisation of a model-proposed tool call.

This is the enforcement point. It runs outside the model and before any tool executes. Checks, in
order: the tool exists (deny by default), the caller holds the tool's scope, the proposal carries no
identity fields, and the arguments match the tool's Pydantic input schema. Error messages name fields
but never echo values, because proposals can contain attacker-chosen text.
"""

from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from .contracts import POLICY_VERSION, Principal
from .tools.base import Tool
from .tools.registry import ToolRegistry

# A model proposal may never set identity. Tenant and caller come from the credential only.
FORBIDDEN_ARGUMENT_KEYS = frozenset(
    {"tenant_id", "tenant", "caller_id", "caller", "role", "scopes", "principal", "policy_version"}
)


@dataclass(frozen=True)
class Verdict:
    allowed: bool
    code: str | None
    message: str
    category: str | None
    tool: Tool | None
    validated: dict[str, Any] | None
    policy_version: str = POLICY_VERSION


def _allowed(tool: Tool, validated: dict[str, Any]) -> Verdict:
    return Verdict(True, None, "Tool exists, scope granted, arguments match schema", None, tool, validated)


def _denied(code: str, message: str, category: str, tool: Tool | None = None) -> Verdict:
    return Verdict(False, code, message, category, tool, None)


def authorize(
    principal: Principal, registry: ToolRegistry, name: str | None, arguments: dict[str, Any]
) -> Verdict:
    tool = registry.get(name) if isinstance(name, str) else None
    if tool is None:
        return _denied("TOOL_NOT_FOUND", "The proposed tool is not in the registry", "validation")
    if tool.required_scope not in principal.scopes:
        return _denied(
            "TOOL_NOT_PERMITTED",
            f"The caller lacks the {tool.required_scope} scope",
            "authorization",
            tool,
        )
    if FORBIDDEN_ARGUMENT_KEYS.intersection(arguments):
        return _denied(
            "TENANT_ARGUMENT_REJECTED",
            "Identity fields are set by the runtime, not by the proposal",
            "authorization",
            tool,
        )
    try:
        validated = tool.input_model.model_validate(arguments)
    except ValidationError as exc:
        fields = sorted({".".join(str(part) for part in error["loc"]) or "<root>" for error in exc.errors()})
        return _denied(
            "VALIDATION_FAILED", f"Invalid arguments: {', '.join(fields)}", "validation", tool
        )
    return _allowed(tool, validated.model_dump(mode="json"))
