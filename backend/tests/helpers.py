from typing import Any

from app.contracts import Principal, RunRequest
from app.planner import FixturePlanner, faults_for_scenario
from app.runtime import RunContext
from app.tools import default_registry

LAB = Principal(tenant_id="learning-lab", caller_id="local-engineer", role="engineer")
PARTNER = Principal(tenant_id="partner-lab", caller_id="partner-engineer", role="engineer")


def make_request(**changes: Any) -> RunRequest:
    values: dict[str, Any] = {
        "tenant_id": "learning-lab",
        "caller_id": "local-engineer",
        "purpose": "Unit test run",
        "goal": "Is ORD-1001 eligible for a refund?",
    }
    values.update(changes)
    return RunRequest(**values)


def make_context(request: RunRequest | None = None, principal: Principal = LAB, **changes: Any) -> RunContext:
    req = request or make_request()
    values: dict[str, Any] = {
        "principal": principal,
        "request": req,
        "registry": default_registry(),
        "planner": FixturePlanner(),
        "faults": faults_for_scenario(req.scenario),
        "backoff_seconds": 0.0,
    }
    values.update(changes)
    return RunContext(**values)


class FakeClock:
    """A manually advanced monotonic clock, so deadline behaviour is deterministic."""

    def __init__(self, start: float = 0.0):
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds
