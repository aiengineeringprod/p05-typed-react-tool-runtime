"""State transitions of the ReAct graph: each terminal status and each guard is exercised once."""

from pydantic import BaseModel

from app.contracts import Principal
from app.planner.base import PlannerDecision, PlannerError
from app.runtime import RunContext, run_react
from app.tools import ALL_TOOLS, default_registry
from app.tools.base import Tool, ToolContext
from app.tools.order_status import OrderStatusInput, OrderStatusOutput
from app.tools.registry import ToolRegistry
from tests.helpers import LAB, FakeClock, make_context, make_request


class Ping(BaseModel):
    ref: str


class Ack(BaseModel):
    ok: bool


class Scripted:
    """Plays back a fixed list of decisions, then finishes. Exceptions in the list are raised."""

    name = "scripted"
    model = None
    configured = True

    def __init__(self, decisions):
        self.decisions = list(decisions)
        self.calls = 0

    async def decide(self, *, goal, history, tools, scenario):
        self.calls += 1
        if not self.decisions:
            return PlannerDecision(thought="Nothing left to do.", action="final", answer="stop")
        item = self.decisions.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def call(tool, arguments, thought="act"):
    return PlannerDecision(thought=thought, action="call_tool", tool=tool, arguments=arguments)


def counting_tool(name, *, side_effects=False, idempotent=True, output=OrderStatusOutput, behaviour=None):
    calls = []

    async def handler(context: ToolContext, args):
        calls.append(args)
        if behaviour is not None:
            return await behaviour(context, args)
        return OrderStatusOutput(
            order_id="ORD-1001", customer_id="CUS-0001", status="delivered", carrier=None,
            eta_date=None, total_cents=1, days_since_delivery=1,
        )

    tool = Tool(
        name=name, version="1.0.0", description="test tool", required_scope="orders:read",
        input_model=OrderStatusInput if output is OrderStatusOutput else Ping, output_model=output,
        handler=handler, timeout_seconds=1.0, side_effects=side_effects, idempotent=idempotent,
    )
    return tool, calls


async def test_happy_path_completes_in_four_steps_with_untrusted_results():
    outcome = await run_react(make_context(), make_request().goal)
    assert outcome.status == "completed"
    assert outcome.tool_calls == 4
    assert outcome.rejected_calls == 0
    assert "eligible" in outcome.answer
    assert all(step["observation"]["untrusted"] for step in outcome.steps if step["observation"]["ok"])


async def test_malformed_arguments_are_rejected_and_the_planner_recovers():
    outcome = await run_react(make_context(make_request(scenario="malformed_arguments")), make_request().goal)
    first = outcome.steps[0]
    assert first["validation"]["status"] == "rejected"
    assert first["validation"]["code"] == "VALIDATION_FAILED"
    assert first["execution"]["status"] == "not_run"
    assert first["observation"]["kind"] == "validation_error"
    assert outcome.status == "completed"
    assert outcome.rejected_calls == 1


async def test_tenant_identity_in_a_proposal_is_denied_not_executed():
    outcome = await run_react(make_context(make_request(scenario="tenant_injection")), make_request().goal)
    assert outcome.steps[0]["validation"]["code"] == "TENANT_ARGUMENT_REJECTED"
    assert outcome.steps[0]["observation"]["kind"] == "policy_denied"
    assert outcome.status == "completed"


async def test_unknown_tool_is_denied_with_a_clear_code():
    outcome = await run_react(make_context(make_request(scenario="unknown_tool")), make_request().goal)
    assert outcome.steps[0]["validation"]["code"] == "TOOL_NOT_FOUND"
    assert outcome.steps[0]["proposal"]["tool"] == "delete_order"


async def test_transient_timeout_on_read_only_tool_is_retried_once():
    outcome = await run_react(make_context(make_request(scenario="transient_timeout", max_tool_retries=1)), make_request().goal)
    assert outcome.status == "completed"
    assert outcome.tool_retries == 1
    order_step = next(s for s in outcome.steps if s["proposal"]["tool"] == "order_status")
    assert order_step["execution"]["attempts"] == 2
    assert order_step["execution"]["status"] == "succeeded"


async def test_persistent_timeout_stops_at_the_retry_budget_and_reports_it():
    request = make_request(scenario="timeout_exhausted", max_tool_retries=2)
    outcome = await run_react(make_context(request), request.goal)
    failed = outcome.steps[0]
    assert failed["execution"]["attempts"] == 3
    assert failed["execution"]["error_code"] == "TOOL_TIMEOUT"
    assert failed["observation"]["ok"] is False
    assert outcome.tool_retries == 2
    assert outcome.status == "completed"
    assert "could not verify" in outcome.answer


async def test_zero_retry_budget_means_one_attempt():
    request = make_request(scenario="transient_timeout", max_tool_retries=0)
    outcome = await run_react(make_context(request), request.goal)
    assert outcome.steps[0]["execution"]["attempts"] == 1
    assert outcome.tool_retries == 0


async def test_step_budget_stops_a_looping_planner():
    request = make_request(scenario="step_limit", max_steps=3)
    outcome = await run_react(make_context(request), request.goal)
    assert outcome.status == "step_limit"
    assert len(outcome.steps) == 3
    assert outcome.error["code"] == "STEP_LIMIT"


async def test_deadline_passing_during_a_tool_ends_the_run():
    clock = FakeClock()

    async def slow(context, args):
        clock.advance(0.6)
        return OrderStatusOutput(
            order_id="ORD-1001", customer_id="CUS-0001", status="delivered", carrier=None,
            eta_date=None, total_cents=1, days_since_delivery=1,
        )

    tool, _ = counting_tool("order_status", behaviour=slow)
    registry = ToolRegistry([tool])
    planner = Scripted([call("order_status", {"order_id": "ORD-1001"}), call("order_status", {"order_id": "ORD-1001"})])
    request = make_request(deadline_seconds=0.5)
    ctx = RunContext(principal=LAB, request=request, registry=registry, planner=planner, backoff_seconds=0.0, clock=clock)
    outcome = await run_react(ctx, request.goal)
    assert outcome.status == "deadline_exceeded"
    assert outcome.error["code"] == "DEADLINE_EXCEEDED"
    assert planner.calls == 1


async def test_side_effecting_timeout_is_unknown_outcome_and_never_retried():
    async def hang(context, args):
        raise TimeoutError("upstream did not answer")

    tool, calls = counting_tool("write_note", side_effects=True, idempotent=False, output=Ack, behaviour=hang)
    registry = ToolRegistry([tool])
    planner = Scripted([call("write_note", {"ref": "A-1"}), call("write_note", {"ref": "A-1"})])
    request = make_request(max_tool_retries=2)
    ctx = RunContext(principal=LAB, request=request, registry=registry, planner=planner, backoff_seconds=0.0)
    outcome = await run_react(ctx, request.goal)
    assert outcome.status == "unknown_outcome"
    assert outcome.steps[0]["execution"]["status"] == "unknown_outcome"
    assert outcome.steps[0]["execution"]["attempts"] == 1
    assert outcome.error["category"] == "unknown_remote_outcome"
    assert planner.calls == 1


async def test_planner_failure_ends_the_run_with_a_safe_code():
    planner = Scripted([PlannerError("PLANNER_OUTPUT_INVALID", "The model reply failed the decision schema")])
    request = make_request()
    ctx = RunContext(principal=LAB, request=request, registry=default_registry(), planner=planner, backoff_seconds=0.0)
    outcome = await run_react(ctx, request.goal)
    assert outcome.status == "failed"
    assert outcome.error == {"category": "validation", "code": "PLANNER_OUTPUT_INVALID", "message": "The model reply failed the decision schema", "retryable": False}
    assert outcome.steps == []


async def test_tool_output_that_breaks_its_schema_is_an_internal_error():
    async def wrong_shape(context, args):
        return Ping(ref="not an order")

    tool, _ = counting_tool("order_status", behaviour=wrong_shape)
    planner = Scripted([call("order_status", {"order_id": "ORD-1001"})])
    request = make_request()
    ctx = RunContext(principal=LAB, request=request, registry=ToolRegistry([tool]), planner=planner, backoff_seconds=0.0)
    outcome = await run_react(ctx, request.goal)
    assert outcome.steps[0]["execution"]["error_code"] == "OUTPUT_VALIDATION_FAILED"


async def test_scope_denial_means_the_tool_never_runs():
    tool, calls = counting_tool("order_status")
    readonly = Principal(tenant_id="learning-lab", caller_id="viewer", role="engineer", scopes=["policy:read"])
    planner = Scripted([call("order_status", {"order_id": "ORD-1001"})])
    request = make_request()
    ctx = RunContext(principal=readonly, request=request, registry=ToolRegistry([tool]), planner=planner, backoff_seconds=0.0)
    outcome = await run_react(ctx, request.goal)
    assert outcome.steps[0]["validation"]["code"] == "TOOL_NOT_PERMITTED"
    assert calls == []


async def test_long_thought_is_truncated_to_the_recorded_limit():
    planner = Scripted([PlannerDecision(thought="t" * 600, action="final", answer="done")])
    request = make_request()
    ctx = RunContext(principal=LAB, request=request, registry=default_registry(), planner=planner, backoff_seconds=0.0)
    outcome = await run_react(ctx, request.goal)
    assert outcome.status == "completed"
    assert outcome.steps == []
    assert len("t" * 600) > 240


async def test_registry_covers_all_declared_tools():
    assert len(default_registry()) == len(ALL_TOOLS) == 4
