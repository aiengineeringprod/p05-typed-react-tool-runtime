"""Versioned API and runtime contracts for the typed ReAct tool runtime.

Every model-generated or externally supplied value crosses one of these Pydantic boundaries before
it is used. Extra fields are forbidden so that a proposal cannot smuggle in identity or policy
fields that the runtime never asked for.
"""

import hashlib
import json
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

CONTRACT_VERSION = "p05.v1"
POLICY_VERSION = "p05-policy-2026.12.1"
ALL_SCOPES = ("orders:read", "customers:read", "policy:read", "finance:calculate")

Scenario = Literal[
    "none",
    "malformed_arguments",
    "tenant_injection",
    "unknown_tool",
    "transient_timeout",
    "timeout_exhausted",
    "step_limit",
    "injection_in_output",
]
PlannerName = Literal["fixture", "azure_openai"]
RunStatus = Literal[
    "in_progress", "completed", "step_limit", "deadline_exceeded", "unknown_outcome", "failed"
]
ErrorCategory = Literal[
    "validation",
    "authentication",
    "authorization",
    "not_found",
    "conflict",
    "dependency_timeout",
    "rate_limit",
    "unknown_remote_outcome",
    "internal",
]


class DomainError(Exception):
    """A request-level failure rendered as {"error": {...}, "request_id": ...}."""

    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message
        super().__init__(code)


class Principal(BaseModel):
    """Identity resolved from X-API-Key. Tenant and scopes come only from here."""

    model_config = ConfigDict(extra="forbid")

    tenant_id: str = Field(min_length=1, max_length=80)
    caller_id: str = Field(min_length=1, max_length=80)
    role: Literal["engineer", "operator"]
    scopes: list[str] = Field(default_factory=lambda: list(ALL_SCOPES))


class ErrorInfo(BaseModel):
    category: ErrorCategory
    code: str
    message: str
    retryable: bool


class ErrorResponse(BaseModel):
    error: dict[str, str]
    request_id: str


class TaxonomyEntry(BaseModel):
    category: ErrorCategory
    retryable: bool
    http_status: int
    meaning: str


ERROR_TAXONOMY: dict[str, tuple[bool, int, str]] = {
    "validation": (False, 422, "Input or model proposal failed a typed schema or policy check"),
    "authentication": (False, 401, "Credential missing or not recognised"),
    "authorization": (False, 403, "Credential is valid but lacks the tool scope or tenant match"),
    "not_found": (False, 404, "The tenant has no record with that identifier"),
    "conflict": (False, 409, "Idempotency key reused with a different payload"),
    "dependency_timeout": (True, 504, "A tool exceeded its deadline; retried only if read-only"),
    "rate_limit": (True, 429, "The runtime is at its concurrent run limit"),
    "unknown_remote_outcome": (False, 503, "A side-effecting call timed out; outcome not known"),
    "internal": (False, 500, "Unexpected local failure; see logs with request_id"),
}


class ToolDescriptor(BaseModel):
    """Public description of one registered tool, including its JSON Schemas."""

    name: str
    version: str
    description: str
    required_scope: str
    side_effects: bool
    idempotent: bool
    timeout_seconds: float
    allowed_for_caller: bool
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]


class RunRequest(BaseModel):
    """A bounded goal for the observe-decide-act loop."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "tenant_id": "learning-lab",
                    "caller_id": "local-engineer",
                    "purpose": "Check refund eligibility for one order",
                    "goal": "Is order ORD-1001 eligible for a refund? Use the tools.",
                    "planner": "fixture",
                    "scenario": "none",
                    "max_steps": 8,
                    "deadline_seconds": 10,
                    "max_tool_retries": 1,
                }
            ]
        },
    )

    tenant_id: str = Field(min_length=1, max_length=80, description="Must match the credential")
    caller_id: str = Field(min_length=1, max_length=80, description="Must match the credential")
    purpose: str = Field(min_length=5, max_length=200)
    goal: str = Field(min_length=5, max_length=500, description="Untrusted user text")
    planner: PlannerName = "fixture"
    scenario: Scenario = Field(default="none", description="Fixture planner only")
    max_steps: int = Field(default=8, ge=1, le=8)
    deadline_seconds: float = Field(default=10.0, ge=0.5, le=30.0)
    max_tool_retries: int = Field(default=1, ge=0, le=2)

    def fingerprint(self) -> str:
        canonical = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()


class Proposal(BaseModel):
    tool: str | None
    arguments: dict[str, Any]


class Validation(BaseModel):
    status: Literal["accepted", "rejected"]
    code: str | None
    message: str


class Execution(BaseModel):
    status: Literal["succeeded", "failed", "unknown_outcome", "not_run"]
    attempts: int
    latency_ms: float
    error_code: str | None


class Observation(BaseModel):
    kind: Literal["tool_result", "tool_error", "validation_error", "policy_denied", "final"]
    ok: bool
    summary: str
    data: dict[str, Any] | None
    untrusted: bool


class Step(BaseModel):
    """One pass through think, validate, act and observe. Thought is a short rationale."""

    index: int
    thought: str = Field(max_length=240)
    proposal: Proposal
    validation: Validation
    execution: Execution
    observation: Observation


class RunRecord(BaseModel):
    id: UUID
    tenant_id: str
    caller_id: str
    idempotency_key: str
    purpose: str
    goal: str
    planner: PlannerName
    scenario: Scenario
    contract_version: str = CONTRACT_VERSION
    policy_version: str = POLICY_VERSION
    status: RunStatus
    answer: str | None = None
    steps: list[Step] = Field(default_factory=list)
    limits: dict[str, float | int]
    tool_calls: int = 0
    tool_retries: int = 0
    rejected_calls: int = 0
    error: ErrorInfo | None = None
    trace_id: str
    latency_ms: float = 0.0
    created_at: datetime
    completed_at: datetime | None = None


class AuditEvent(BaseModel):
    run_id: UUID
    sequence: int
    action: Literal["tool.rejected", "tool.executed", "run.finished"]
    resource: str
    outcome: str
    policy_version: str
    created_at: datetime


class PlannerInfo(BaseModel):
    name: PlannerName
    configured: bool
    model: str | None
    capabilities: list[str]
