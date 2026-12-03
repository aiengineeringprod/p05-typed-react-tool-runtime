"""Contract, authorisation, tenant isolation, idempotency and durability tests over HTTP.

These need an isolated PostgreSQL database. Set TEST_DATABASE_URL to a database whose name starts
with p05_test. The Compose `tests` service provides one. Without it these tests are skipped.
"""

import os
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.contracts import Principal
from app.main import create_app

KEY_A = "test-a-" + "a" * 40
KEY_B = "test-b-" + "b" * 40
KEY_OPERATOR = "test-op-" + "c" * 40
KEY_NOSCOPE = "test-ns-" + "d" * 40

pytestmark = pytest.mark.db


def _database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set; database-backed API tests were not run")
    if not url.rsplit("/", 1)[-1].startswith("p05_test"):
        pytest.fail("TEST_DATABASE_URL must point at a database whose name starts with p05_test")
    return url


@pytest.fixture
async def client():
    tenant = "learning-lab"
    settings = Settings(
        database_url=_database_url(),
        auth_keys={
            KEY_A: Principal(tenant_id=tenant, caller_id="engineer", role="engineer"),
            KEY_B: Principal(tenant_id="partner-lab", caller_id="other", role="engineer"),
            KEY_OPERATOR: Principal(tenant_id=tenant, caller_id="ops", role="operator"),
            KEY_NOSCOPE: Principal(tenant_id=tenant, caller_id="ns", role="engineer", scopes=["policy:read"]),
        },
        tool_backoff_seconds=0.0,
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
            yield http, tenant


def body(tenant, **changes):
    values = {
        "tenant_id": tenant,
        "caller_id": "engineer",
        "purpose": "Contract validation run",
        "goal": "Is ORD-1001 eligible for a refund?",
    }
    values.update(changes)
    return values


RUN_PREFIX = uuid4().hex[:12]


def auth(key, idempotency=None):
    headers = {"X-API-Key": key}
    if idempotency:
        headers["Idempotency-Key"] = f"{RUN_PREFIX}-{idempotency}"
    return headers


async def test_health_is_public_and_ready_checks_the_database(client):
    http, _ = client
    assert (await http.get("/health/live")).status_code == 200
    ready = await http.get("/health/ready")
    assert ready.status_code == 200 and ready.json() == {"status": "ready"}


async def test_protected_routes_require_a_known_key(client):
    http, _ = client
    missing = await http.get("/api/v1/session")
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
    assert "request_id" in missing.json()
    assert (await http.get("/api/v1/session", headers=auth("wrong-" * 6))).status_code == 401


async def test_run_completes_and_full_trace_and_audit_are_queryable(client):
    http, tenant = client
    created = await http.post("/api/v1/runs", json=body(tenant), headers=auth(KEY_A, "run-1"))
    assert created.status_code == 201
    record = created.json()
    assert record["status"] == "completed"
    assert len(record["steps"]) == 4
    assert record["steps"][0]["proposal"]["tool"] == "order_status"
    assert "eligible" in record["answer"]
    assert record["policy_version"].startswith("p05-policy-")
    audit = await http.get(f"/api/v1/runs/{record['id']}/audit", headers=auth(KEY_A))
    assert audit.status_code == 200
    actions = [event["action"] for event in audit.json()]
    assert actions[-1] == "run.finished"
    assert actions.count("tool.executed") == 4


async def test_idempotent_replay_returns_the_same_run_and_conflicts_on_change(client):
    http, tenant = client
    first = await http.post("/api/v1/runs", json=body(tenant), headers=auth(KEY_A, "replay-1"))
    again = await http.post("/api/v1/runs", json=body(tenant), headers=auth(KEY_A, "replay-1"))
    assert again.status_code == 200
    assert again.json()["id"] == first.json()["id"]
    changed = await http.post("/api/v1/runs", json=body(tenant, goal="Is ORD-1002 eligible?"), headers=auth(KEY_A, "replay-1"))
    assert changed.status_code == 409
    assert changed.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"


async def test_identity_in_body_must_match_the_credential(client):
    http, tenant = client
    response = await http.post("/api/v1/runs", json=body(tenant, tenant_id="someone-else"), headers=auth(KEY_A, "mismatch-1"))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "IDENTITY_MISMATCH"


async def test_runs_are_isolated_by_tenant(client):
    http, tenant = client
    created = await http.post("/api/v1/runs", json=body(tenant), headers=auth(KEY_A, "iso-1"))
    run_id = created.json()["id"]
    other = await http.get(f"/api/v1/runs/{run_id}", headers=auth(KEY_B))
    assert other.status_code == 404
    assert other.json()["error"]["code"] == "RUN_NOT_FOUND"
    other_audit = await http.get(f"/api/v1/runs/{run_id}/audit", headers=auth(KEY_B))
    assert other_audit.status_code == 404
    other_list = await http.get("/api/v1/runs", headers=auth(KEY_B))
    assert all(item["id"] != run_id for item in other_list.json())


async def test_validation_errors_do_not_echo_the_goal(client):
    http, tenant = client
    response = await http.post("/api/v1/runs", json=body(tenant, goal="hi", scenario="none"), headers=auth(KEY_A, "bad-1"))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"
    assert "hi" not in response.json()["error"]["message"].split(":", 1)[-1].strip()


async def test_idempotency_key_is_required_for_runs(client):
    http, tenant = client
    response = await http.post("/api/v1/runs", json=body(tenant), headers=auth(KEY_A))
    assert response.status_code == 422


async def test_tool_registry_shows_scope_per_credential(client):
    http, _ = client
    full = await http.get("/api/v1/tools", headers=auth(KEY_A))
    assert {tool["name"] for tool in full.json()} == {"order_status", "customer_tier", "policy_lookup", "calculate_refund"}
    assert all(tool["allowed_for_caller"] for tool in full.json())
    limited = await http.get("/api/v1/tools", headers=auth(KEY_NOSCOPE))
    allowed = {tool["name"]: tool["allowed_for_caller"] for tool in limited.json()}
    assert allowed["policy_lookup"] is True and allowed["order_status"] is False


async def test_scope_limited_credential_cannot_execute_scoped_tools(client):
    http, tenant = client
    created = await http.post("/api/v1/runs", json=body(tenant, caller_id="ns"), headers=auth(KEY_NOSCOPE, "scope-1"))
    record = created.json()
    assert created.status_code == 201
    assert record["steps"][0]["validation"]["code"] == "TOOL_NOT_PERMITTED"
    assert record["tool_calls"] == 0


async def test_metrics_are_operator_only(client):
    http, _ = client
    assert (await http.get("/metrics", headers=auth(KEY_A))).status_code == 403
    operator = await http.get("/metrics", headers=auth(KEY_OPERATOR))
    assert operator.status_code == 200
    assert "p05_runs" in operator.text


async def test_taxonomy_and_planners_are_listed(client):
    http, _ = client
    categories = {item["category"] for item in (await http.get("/api/v1/taxonomy", headers=auth(KEY_A))).json()}
    assert {"validation", "authentication", "authorization", "conflict", "dependency_timeout", "rate_limit", "unknown_remote_outcome", "internal"} <= categories
    planners = {item["name"]: item for item in (await http.get("/api/v1/planners", headers=auth(KEY_A))).json()}
    assert planners["fixture"]["configured"] is True
    assert planners["azure_openai"]["configured"] is False


async def test_code_endpoint_is_allowlisted(client):
    http, _ = client
    ok = await http.get("/api/v1/code/policy", headers=auth(KEY_A))
    assert ok.status_code == 200 and "authorize" in ok.json()["source"]
    missing = await http.get("/api/v1/code/config", headers=auth(KEY_A))
    assert missing.status_code == 404
    assert "AUTH_KEYS" not in ok.json()["source"]


async def test_openapi_documents_every_operation(client):
    http, _ = client
    spec = (await http.get("/openapi.json")).json()
    assert spec["info"]["title"].startswith("P05")
    assert "/api/v1/runs" in spec["paths"] and "post" in spec["paths"]["/api/v1/runs"]
    for path, methods in spec["paths"].items():
        for method, operation in methods.items():
            assert operation.get("summary"), f"{method} {path} has no summary"
