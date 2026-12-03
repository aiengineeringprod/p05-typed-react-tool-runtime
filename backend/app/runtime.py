"""The bounded ReAct loop, expressed as a LangGraph state machine.

    think -> validate -> act -> record -> think ...
                 \\-> record (rejected proposals are observations too)

Terminal states end the graph: a final answer (completed), the step budget (step_limit), the run
deadline (deadline_exceeded), a side-effecting call with no known outcome (unknown_outcome), or a
planner failure (failed). Tool output is recorded as untrusted data. Retries apply only to
read-only tools, bounded by max_tool_retries and by the run deadline.
"""

import asyncio
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph
from pydantic import ValidationError

from .contracts import Principal, RunRequest
from .planner.base import Planner, PlannerError
from .policy import authorize
from .telemetry import rejections_total, retries_total, tool_calls_total, tracer
from .tools.base import ToolContext, ToolFailure
from .tools.registry import ToolRegistry

THOUGHT_LIMIT = 240
SUMMARY_LIMIT = 300


@dataclass
class RunContext:
    principal: Principal
    request: RunRequest
    registry: ToolRegistry
    planner: Planner
    faults: dict[str, int] = field(default_factory=dict)
    backoff_seconds: float = 0.05
    clock: Callable[[], float] = time.monotonic


@dataclass(frozen=True)
class RunOutcome:
    status: str
    answer: str | None
    steps: list[dict[str, Any]]
    error: dict[str, Any] | None
    tool_calls: int
    tool_retries: int
    rejected_calls: int


class RunState(TypedDict, total=False):
    goal: str
    steps: list[dict[str, Any]]
    history: list[dict[str, Any]]
    current: dict[str, Any] | None
    validated: dict[str, Any] | None
    status: str | None
    answer: str | None
    error: dict[str, Any] | None
    deadline_at: float
    fault_budget: dict[str, int]
    tool_calls: int
    tool_retries: int
    rejected: int


def _error(category: str, code: str, message: str, retryable: bool) -> dict[str, Any]:
    return {"category": category, "code": code, "message": message, "retryable": retryable}


def _planner_error_category(code: str) -> str:
    return "validation" if code == "PLANNER_OUTPUT_INVALID" else "internal"


def _summary(data: dict[str, Any]) -> str:
    return json.dumps(data, default=str, sort_keys=True)[:SUMMARY_LIMIT]


def build_graph(ctx: RunContext):
    """Compile the loop for one run. Dependencies are bound by closure, never read from state."""

    async def think(state: RunState) -> dict[str, Any]:
        with tracer.start_as_current_span("react.think") as span:
            if ctx.clock() >= state["deadline_at"]:
                span.set_attribute("react.outcome", "deadline_exceeded")
                return {
                    "status": "deadline_exceeded",
                    "current": None,
                    "error": _error("dependency_timeout", "DEADLINE_EXCEEDED", "The run deadline passed before the next decision", False),
                }
            if len(state["steps"]) >= ctx.request.max_steps:
                span.set_attribute("react.outcome", "step_limit")
                return {
                    "status": "step_limit",
                    "current": None,
                    "error": _error("validation", "STEP_LIMIT", "The run reached its step budget", False),
                }
            visible = [
                {"name": t.name, "description": t.description, "input_schema": t.input_model.model_json_schema()}
                for t in ctx.registry
                if t.required_scope in ctx.principal.scopes
            ]
            try:
                decision = await ctx.planner.decide(
                    goal=state["goal"],
                    history=state["history"],
                    tools=visible,
                    scenario=ctx.request.scenario,
                )
            except PlannerError as exc:
                span.set_attribute("react.outcome", "planner_error")
                return {
                    "status": "failed",
                    "current": None,
                    "error": _error(_planner_error_category(exc.code), exc.code, exc.message, False),
                }
            if decision.action == "final":
                span.set_attribute("react.outcome", "final")
                return {"status": "completed", "answer": decision.answer or "", "current": None}
            current = {
                "index": len(state["steps"]),
                "thought": decision.thought[:THOUGHT_LIMIT],
                "proposal": {"tool": decision.tool, "arguments": decision.arguments},
                "validation": None,
                "execution": None,
                "observation": None,
            }
            return {"current": current, "validated": None}

    async def validate(state: RunState) -> dict[str, Any]:
        with tracer.start_as_current_span("react.validate") as span:
            current = dict(state["current"] or {})
            proposal = current["proposal"]
            verdict = authorize(ctx.principal, ctx.registry, proposal["tool"], proposal["arguments"])
            span.set_attribute("react.policy_version", verdict.policy_version)
            if verdict.allowed:
                current["validation"] = {"status": "accepted", "code": None, "message": verdict.message}
                return {"current": current, "validated": verdict.validated}
            span.set_attribute("react.rejection", verdict.code or "")
            rejections_total.labels(code=verdict.code or "UNKNOWN").inc()
            kind = "validation_error" if verdict.category == "validation" else "policy_denied"
            current["validation"] = {"status": "rejected", "code": verdict.code, "message": verdict.message}
            current["execution"] = {"status": "not_run", "attempts": 0, "latency_ms": 0.0, "error_code": None}
            current["observation"] = {"kind": kind, "ok": False, "summary": verdict.message, "data": None, "untrusted": False}
            return {"current": current, "validated": None, "rejected": state.get("rejected", 0) + 1}

    async def act(state: RunState) -> dict[str, Any]:
        with tracer.start_as_current_span("react.act") as span:
            current = dict(state["current"] or {})
            tool = ctx.registry.get(current["proposal"]["tool"])
            if tool is None or state.get("validated") is None:
                raise RuntimeError("act reached without a validated proposal")
            span.set_attribute("react.tool", tool.name)
            arguments = tool.input_model.model_validate(state["validated"])
            faults = dict(state.get("fault_budget", {}))
            budget = ctx.request.max_tool_retries + 1
            attempts = 0
            retries = 0
            started = ctx.clock()
            output: dict[str, Any] | None = None
            error: dict[str, Any] | None = None
            while True:
                attempts += 1
                remaining = state["deadline_at"] - ctx.clock()
                if remaining <= 0:
                    error = _error("dependency_timeout", "DEADLINE_EXCEEDED", "The deadline passed before the tool ran", False)
                    break
                try:
                    if faults.get(tool.name, 0) > 0:
                        faults[tool.name] -= 1
                        raise TimeoutError("injected timeout")
                    result = await asyncio.wait_for(
                        tool.run(ToolContext(tenant_id=ctx.principal.tenant_id), arguments),
                        timeout=min(tool.timeout_seconds, remaining),
                    )
                    output = tool.output_model.model_validate(result.model_dump(mode="json")).model_dump(mode="json")
                    break
                except TimeoutError:
                    if tool.side_effects:
                        error = _error("unknown_remote_outcome", "UNKNOWN_OUTCOME", "A side-effecting call timed out; its outcome is unknown", False)
                        break
                    can_retry = attempts < budget and ctx.clock() + ctx.backoff_seconds * attempts < state["deadline_at"]
                    if can_retry and tool.idempotent:
                        retries += 1
                        retries_total.labels(tool=tool.name).inc()
                        await asyncio.sleep(ctx.backoff_seconds * attempts)
                        continue
                    error = _error("dependency_timeout", "TOOL_TIMEOUT", "The tool exceeded its deadline", tool.idempotent)
                    break
                except ToolFailure as exc:
                    error = _error(exc.category, exc.code, exc.message, False)
                    break
                except ValidationError:
                    error = _error("internal", "OUTPUT_VALIDATION_FAILED", "Tool output failed its schema", False)
                    break

            latency_ms = round((ctx.clock() - started) * 1000, 2)
            if output is not None:
                outcome = "succeeded"
                current["observation"] = {"kind": "tool_result", "ok": True, "summary": _summary(output), "data": output, "untrusted": True}
                current["execution"] = {"status": "succeeded", "attempts": attempts, "latency_ms": latency_ms, "error_code": None}
            else:
                assert error is not None
                outcome = "unknown_outcome" if error["code"] == "UNKNOWN_OUTCOME" else "failed"
                current["observation"] = {"kind": "tool_error", "ok": False, "summary": error["message"], "data": None, "untrusted": False}
                current["execution"] = {
                    "status": "unknown_outcome" if outcome == "unknown_outcome" else "failed",
                    "attempts": attempts,
                    "latency_ms": latency_ms,
                    "error_code": error["code"],
                }
            span.set_attribute("react.outcome", outcome)
            tool_calls_total.labels(tool=tool.name, outcome=outcome).inc()
            update: dict[str, Any] = {
                "current": current,
                "fault_budget": faults,
                "tool_calls": state.get("tool_calls", 0) + 1,
                "tool_retries": state.get("tool_retries", 0) + retries,
            }
            if error is not None and error["code"] == "UNKNOWN_OUTCOME":
                update.update(status="unknown_outcome", error=error)
            elif error is not None and error["code"] == "DEADLINE_EXCEEDED":
                update.update(status="deadline_exceeded", error=error)
            return update

    async def record(state: RunState) -> dict[str, Any]:
        with tracer.start_as_current_span("react.observe"):
            current = state["current"] or {}
            proposal = current.get("proposal", {})
            observation = current.get("observation") or {}
            code = (current.get("validation") or {}).get("code") or (current.get("execution") or {}).get("error_code")
            history_item = {
                "index": current.get("index"),
                "tool": proposal.get("tool"),
                "ok": bool(observation.get("ok")),
                "code": code,
                "data": observation.get("data"),
            }
            return {
                "steps": [*state["steps"], current],
                "history": [*state["history"], history_item],
                "current": None,
                "validated": None,
            }

    def after_think(state: RunState) -> str:
        return "finish" if state.get("status") else "validate"

    def after_validate(state: RunState) -> str:
        return "record" if (state.get("current") or {}).get("observation") else "act"

    def after_record(state: RunState) -> str:
        return "finish" if state.get("status") else "think"

    graph = StateGraph(RunState)
    graph.add_node("think", think)
    graph.add_node("validate", validate)
    graph.add_node("act", act)
    graph.add_node("record", record)
    graph.set_entry_point("think")
    graph.add_conditional_edges("think", after_think, {"finish": END, "validate": "validate"})
    graph.add_conditional_edges("validate", after_validate, {"record": "record", "act": "act"})
    graph.add_edge("act", "record")
    graph.add_conditional_edges("record", after_record, {"finish": END, "think": "think"})
    return graph.compile()


async def run_react(ctx: RunContext, goal: str) -> RunOutcome:
    graph = build_graph(ctx)
    initial: RunState = {
        "goal": goal,
        "steps": [],
        "history": [],
        "current": None,
        "validated": None,
        "status": None,
        "answer": None,
        "error": None,
        "deadline_at": ctx.clock() + ctx.request.deadline_seconds,
        "fault_budget": dict(ctx.faults),
        "tool_calls": 0,
        "tool_retries": 0,
        "rejected": 0,
    }
    with tracer.start_as_current_span("react.run") as span:
        final = await graph.ainvoke(initial, config={"recursion_limit": 100})
        span.set_attribute("react.status", final.get("status") or "failed")
    return RunOutcome(
        status=final.get("status") or "failed",
        answer=final.get("answer"),
        steps=final.get("steps", []),
        error=final.get("error"),
        tool_calls=final.get("tool_calls", 0),
        tool_retries=final.get("tool_retries", 0),
        rejected_calls=final.get("rejected", 0),
    )
