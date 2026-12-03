import hmac
import logging
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy.exc import SQLAlchemyError

from .config import Settings
from .contracts import (
    CONTRACT_VERSION,
    ERROR_TAXONOMY,
    POLICY_VERSION,
    AuditEvent,
    DomainError,
    ErrorResponse,
    PlannerInfo,
    Principal,
    RunRecord,
    RunRequest,
    Step,
    TaxonomyEntry,
    ToolDescriptor,
)
from .planner import build_planners, faults_for_scenario
from .runtime import RunContext, run_react
from .store import Store
from .telemetry import configure_tracing, run_latency, runs_total, tracer
from .tools import default_registry

logger = logging.getLogger("p05")
api_key = APIKeyHeader(name="X-API-Key", auto_error=False)

CODE_MODULES = {
    "contracts": "contracts.py",
    "policy": "policy.py",
    "runtime": "runtime.py",
    "telemetry": "telemetry.py",
    "store": "store.py",
    "main": "main.py",
    "tools_base": "tools/base.py",
    "tools_registry": "tools/registry.py",
    "tool_order_status": "tools/order_status.py",
    "tool_customer_tier": "tools/customer_tier.py",
    "tool_policy_lookup": "tools/policy_lookup.py",
    "tool_calculate_refund": "tools/calculate_refund.py",
    "planner_base": "planner/base.py",
    "planner_fixture": "planner/fixture.py",
    "planner_azure": "planner/azure_openai.py",
}


async def authenticate(request: Request, key: Annotated[str | None, Depends(api_key)]) -> Principal:
    if key:
        for configured, principal in request.app.state.settings.auth_keys.items():
            if hmac.compare_digest(key, configured):
                return principal
    raise DomainError(401, "AUTHENTICATION_REQUIRED", "Provide a valid X-API-Key")


Identity = Annotated[Principal, Depends(authenticate)]
IdempotencyKey = Annotated[
    str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^[\w.-]+$")
]


def _audit_rows(run_id: UUID, tenant_id: str, caller_id: str, steps: list[Step], status: str, now: datetime) -> list[dict]:
    rows: list[dict] = []
    for step in steps:
        if step.validation.status == "rejected":
            action, resource, outcome = "tool.rejected", step.proposal.tool or "unknown", step.validation.code or "REJECTED"
        else:
            action = "tool.executed"
            resource = step.proposal.tool or "unknown"
            outcome = step.execution.status + (f":{step.execution.error_code}" if step.execution.error_code else "")
        rows.append((action, resource, outcome))
    events = [*rows, ("run.finished", "run", status)]
    return [
        {
            "run_id": str(run_id),
            "tenant_id": tenant_id,
            "caller_id": caller_id,
            "sequence": index + 1,
            "action": action,
            "resource": resource,
            "outcome": outcome,
            "policy_version": POLICY_VERSION,
            "created_at": now,
        }
        for index, (action, resource, outcome) in enumerate(events)
    ]


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configured = settings or Settings.from_env()
        app.state.settings = configured
        app.state.store = Store(configured.database_url, configured.stale_after_seconds)
        app.state.planners = build_planners(configured)
        app.state.registry = default_registry()
        app.state.active_runs = 0
        tracing = configure_tracing()
        try:
            await app.state.store.initialize()
            yield
        finally:
            await app.state.store.close()
            if tracing:
                tracing.shutdown()

    app = FastAPI(
        title="P05 | Typed ReAct Tool Runtime",
        version="1.0.0",
        description=(
            "A bounded observe-decide-act loop with typed, read-only tools. Each run is a goal. The planner "
            "proposes one tool call per turn; the policy gate validates scope, identity fields and the "
            "Pydantic input schema before anything executes. Tool output is untrusted data. Deadlines, step "
            "budgets and bounded retries apply to every run. All operations require X-API-Key. POST /api/v1/runs "
            "requires Idempotency-Key. Fixture planner is deterministic and offline; Azure OpenAI is optional."
        ),
        lifespan=lifespan,
        responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422, 429, 500, 503)},
        swagger_ui_parameters={"persistAuthorization": False},
        openapi_tags=[
            {"name": "Runs", "description": "Start a bounded ReAct run and read its steps and audit trail."},
            {"name": "Tools", "description": "The typed tool registry with input and output JSON Schemas."},
            {"name": "Planners", "description": "Planner adapters and whether they are configured."},
            {"name": "Contracts", "description": "Error taxonomy and contract version."},
            {"name": "Operations", "description": "Health, readiness and metrics."},
            {"name": "Knowledge", "description": "Allowlisted learning source."},
            {"name": "Session", "description": "Authenticated identity."},
        ],
    )

    @app.middleware("http")
    async def correlation(request: Request, call_next):
        request.state.request_id = str(uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    def error_response(request: Request, status: int, code: str, message: str):
        return JSONResponse(
            status_code=status,
            content={
                "error": {"code": code, "message": message},
                "request_id": getattr(request.state, "request_id", str(uuid4())),
            },
        )

    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError):
        logger.warning("request_rejected code=%s request_id=%s", exc.code, request.state.request_id)
        return error_response(request, exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Never echo request input: goals are user content.
        fields = ", ".join(".".join(map(str, error["loc"])) for error in exc.errors())
        logger.warning("validation_rejected request_id=%s", request.state.request_id)
        return error_response(request, 422, "VALIDATION_FAILED", f"Invalid fields: {fields}")

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception):
        logger.error("request_failed type=%s request_id=%s", type(exc).__name__, request.state.request_id)
        return error_response(request, 500, "INTERNAL_FAILURE", "See server logs using request_id")

    @app.get("/health/live", tags=["Operations"], summary="Process liveness")
    async def live() -> dict[str, str]:
        return {"status": "alive", "version": "1.0.0", "contract": CONTRACT_VERSION}

    @app.get("/health/ready", tags=["Operations"], summary="Database readiness")
    async def ready(request: Request) -> dict[str, str]:
        try:
            await request.app.state.store.ready()
        except (SQLAlchemyError, OSError, TimeoutError) as exc:
            logger.error("readiness_failed type=%s", type(exc).__name__)
            raise DomainError(503, "DATABASE_UNAVAILABLE", "Database is not ready") from exc
        return {"status": "ready"}

    @app.get("/api/v1/session", tags=["Session"], summary="Authenticated identity")
    async def session(principal: Identity) -> Principal:
        return principal

    @app.get(
        "/api/v1/tools",
        response_model=list[ToolDescriptor],
        tags=["Tools"],
        summary="Typed tool registry with JSON Schemas",
        description="Every registered read-only tool. allowed_for_caller shows whether this credential holds its scope.",
    )
    async def tools(request: Request, principal: Identity) -> list[ToolDescriptor]:
        return [
            ToolDescriptor.model_validate(tool.descriptor(allowed=tool.required_scope in principal.scopes))
            for tool in request.app.state.registry
        ]

    @app.get(
        "/api/v1/planners",
        response_model=list[PlannerInfo],
        tags=["Planners"],
        summary="Planner adapters and configuration state",
        description="The fixture planner is always available. Azure OpenAI needs endpoint, deployment and key.",
    )
    async def planners(request: Request, principal: Identity) -> list[PlannerInfo]:
        return [
            PlannerInfo(
                name=planner.name,
                configured=planner.configured,
                model=planner.model,
                capabilities=["scripted_fault_injection"] if planner.name == "fixture" else ["json_decision"],
            )
            for planner in request.app.state.planners.values()
        ]

    @app.get(
        "/api/v1/taxonomy",
        response_model=list[TaxonomyEntry],
        tags=["Contracts"],
        summary="Normalised error taxonomy",
    )
    async def taxonomy(principal: Identity) -> list[TaxonomyEntry]:
        return [
            TaxonomyEntry(category=category, retryable=retryable, http_status=status, meaning=meaning)
            for category, (retryable, status, meaning) in ERROR_TAXONOMY.items()
        ]

    @app.get("/metrics", tags=["Operations"], summary="Operator-only Prometheus metrics")
    async def metrics(principal: Identity) -> Response:
        if principal.role != "operator":
            raise DomainError(403, "OPERATOR_REQUIRED", "Metrics require an operator identity")
        return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})

    @app.post(
        "/api/v1/runs",
        response_model=RunRecord,
        status_code=201,
        tags=["Runs"],
        summary="Start one bounded ReAct run",
        description=(
            "Runs the observe-decide-act loop until a final answer, the step budget, the deadline, an unknown "
            "outcome or a planner failure. Every proposed tool call is validated before execution. Returns 201 "
            "with the full step trace. Replaying the same Idempotency-Key and payload returns 200 with the same "
            "record. Reusing a key with a different payload returns 409."
        ),
        responses={201: {"description": "Run recorded with its step trace and terminal status"}},
    )
    async def create_run(
        body: RunRequest,
        request: Request,
        response: Response,
        principal: Identity,
        idempotency_key: IdempotencyKey,
    ) -> RunRecord:
        if body.tenant_id != principal.tenant_id or body.caller_id != principal.caller_id:
            raise DomainError(403, "IDENTITY_MISMATCH", "Tenant and caller must match the credential")
        state = request.app.state
        if state.active_runs >= state.settings.max_concurrent_runs:
            raise DomainError(429, "CAPACITY_EXHAUSTED", "Concurrent run limit reached; retry later")
        fingerprint = body.fingerprint()
        with tracer.start_as_current_span("run.accept") as span:
            trace_id = f"{span.get_span_context().trace_id:032x}"
            record = RunRecord(
                id=uuid4(),
                tenant_id=principal.tenant_id,
                caller_id=principal.caller_id,
                idempotency_key=idempotency_key,
                purpose=body.purpose,
                goal=body.goal,
                planner=body.planner,
                scenario=body.scenario,
                status="in_progress",
                limits={
                    "max_steps": body.max_steps,
                    "deadline_seconds": body.deadline_seconds,
                    "max_tool_retries": body.max_tool_retries,
                },
                trace_id=trace_id,
                created_at=datetime.now(UTC),
            )
            stored, created = await state.store.begin(record, fingerprint)
        if not created:
            response.status_code = 200
            response.headers["Location"] = f"/api/v1/runs/{stored.id}"
            return stored

        planner = state.planners[body.planner]
        context = RunContext(
            principal=principal,
            request=body,
            registry=state.registry,
            planner=planner,
            faults=faults_for_scenario(body.scenario) if body.planner == "fixture" else {},
            backoff_seconds=state.settings.tool_backoff_seconds,
        )
        state.active_runs += 1
        started = time.monotonic()
        try:
            outcome = await run_react(context, body.goal)
        finally:
            state.active_runs -= 1
        elapsed = time.monotonic() - started
        now = datetime.now(UTC)
        steps = [Step.model_validate(step) for step in outcome.steps]
        final = record.model_copy(
            update={
                "status": outcome.status,
                "answer": outcome.answer,
                "steps": steps,
                "tool_calls": outcome.tool_calls,
                "tool_retries": outcome.tool_retries,
                "rejected_calls": outcome.rejected_calls,
                "error": outcome.error,
                "latency_ms": round(elapsed * 1000, 2),
                "completed_at": now,
            }
        )
        audit = _audit_rows(record.id, principal.tenant_id, principal.caller_id, steps, outcome.status, now)
        await state.store.finish(final, audit)
        runs_total.labels(planner=body.planner, status=final.status).inc()
        run_latency.labels(planner=body.planner).observe(elapsed)
        logger.info("run_finished id=%s planner=%s status=%s steps=%d", final.id, body.planner, final.status, len(steps))
        return final

    @app.get(
        "/api/v1/runs",
        response_model=list[RunRecord],
        tags=["Runs"],
        summary="Latest 50 runs in the authenticated tenant",
    )
    async def list_runs(request: Request, principal: Identity) -> list[RunRecord]:
        return await request.app.state.store.recent(principal.tenant_id)

    @app.get(
        "/api/v1/runs/{run_id}",
        response_model=RunRecord,
        tags=["Runs"],
        summary="One run with its full step trace",
    )
    async def get_run(run_id: UUID, request: Request, principal: Identity) -> RunRecord:
        return await request.app.state.store.get(str(run_id), principal.tenant_id)

    @app.get(
        "/api/v1/runs/{run_id}/audit",
        response_model=list[AuditEvent],
        tags=["Runs"],
        summary="Append-only audit events for one run",
        description="One event per rejected proposal, per executed call and one run.finished event.",
    )
    async def run_audit(run_id: UUID, request: Request, principal: Identity) -> list[AuditEvent]:
        rows = await request.app.state.store.audit(str(run_id), principal.tenant_id)
        return [AuditEvent.model_validate(row) for row in rows]

    @app.get("/api/v1/code/{module}", tags=["Knowledge"], summary="Allowlisted learning source")
    async def code(module: str, principal: Identity) -> dict[str, str]:
        if module not in CODE_MODULES:
            raise DomainError(404, "MODULE_NOT_FOUND", f"Choose one of: {', '.join(CODE_MODULES)}")
        path = Path(__file__).parent / CODE_MODULES[module]
        return {"module": f"app/{CODE_MODULES[module]}", "source": path.read_text()}

    return app


app = create_app()
