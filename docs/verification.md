# Verification

## Current isolated fixture Compose release

The 2026-12-05 working-tree campaign passed **96 backend, 22 frontend and 2
browser tests**, with zero skipped tests. Images built successfully; the
Compose-served UI passed readiness, 11-path OpenAPI and Swagger smoke checks.
The browser verified the four-call refund flow, tenant-injection refusal,
bounded transient retry, learning pages, all seven quiz answers and phone overflow.
Eight current captures are persisted in `docs/screenshots/` and linked from the README.

[Machine-readable report](../../../quality/ci-checks/p05-browser-release/results.json)
and redacted sibling logs record the commands and cleanup.
Source SHA-256: `3330b9c029cd8f0a9b955a052fd9d62f2c5caa0a6d9aba25a50d78e8b2b1c5f1`.
Owned namespace: `ci-p05-8dfb849f2f15`; cleanup passed.

Run `python3 .github/scripts/compose_ci.py --project-id p05 --browser` from the
project root to repeat the fixture gate with temporary example-based credentials.
The runner never reads the real `.env`. Existing databases and volumes were not
changed. This is not a clean-checkout reproduction, hosted Actions run, live Azure
check, collector query, performance measurement or independent acceptance.

## Historical native verification

The remaining sections describe the original native run, not the current campaign.

Status key: **Pass** (run here and passing), **Not run** (not executed in this environment).

## Environment for this run

- Backend: Python 3.11, FastAPI, LangGraph 1.x, native PostgreSQL 17.11 on `127.0.0.1:55505` (a dedicated cluster, not Docker).
- Frontend: Node 26 (dev), React 19, Vite 7, Vitest 5, Playwright Chromium.
- **Docker Compose was not run.** The Docker Desktop engine did not respond to `docker info` at verification time, so `docker compose config` and `docker compose up --build -d` were not executed. The compose file is written but unverified.

## Commands

```bash
# Backend (native)
cd backend && TEST_DATABASE_URL=postgresql+asyncpg://p05@127.0.0.1:55505/p05_test python -m pytest -q
# Frontend
cd frontend && node node_modules/typescript/bin/tsc --noEmit
cd frontend && node node_modules/vitest/vitest.mjs run
cd frontend && node node_modules/vite/bin/vite.js build
# End-to-end (UI on 5205, API proxied)
cd frontend && P05_API_KEY=... node node_modules/@playwright/test/cli.js test
```

## Results

| Check | Result |
|---|---|
| Backend pytest, full (with `TEST_DATABASE_URL`) | **96 passed** |
| Backend pytest, without a database | 82 passed, 14 skipped (db-marked integration) |
| Backend ruff (`app`, `tests`) | Pass |
| Frontend `tsc --noEmit` | Pass |
| Frontend Vitest (22 tests across 5 files) | **22 passed** when run from a path without `:` (see note) |
| Frontend `vite build` | Pass |
| Playwright e2e (2 tests) | **Pass**, 8 screenshots written |
| OpenAPI export | `api/openapi.json`, 11 paths |
| Docker Compose build and `/health/ready` through nginx | **Not run** (Docker engine unresponsive) |
| Live Azure OpenAI | **Not verified** (no network access to Azure here) |

Note on paths: this checkout's path contains a colon. Vite's dev server blocks files outside its allow-list in that path, and three jsdom Vitest suites fail to load (`ERR_MODULE_NOT_FOUND`). The Vitest and Playwright runs above used a colon-free mirror of `frontend/`. Running in place, the node-environment suites pass and the jsdom suites fail to load. The `test` Docker target runs from `/app` and is not affected.

## PRD acceptance criteria to tests

| PRD criterion | Evidence |
|---|---|
| Setup works from a clean checkout with documented commands | README commands. **Not run from a clean checkout; compose not run.** |
| API contracts and configuration are versioned | `CONTRACT_VERSION` and `POLICY_VERSION` in `contracts.py`; `api/openapi.json`; `test_openapi_documents_every_operation` |
| At least 10 positive, negative and boundary tests | `tests/unit/test_contracts.py` (step, deadline, retry and goal bounds), `test_tools.py` (refund boundary, pattern rejects), `test_policy.py` (deny cases) |
| Authorization and tenant isolation tests pass | `test_runs_are_isolated_by_tenant`, `test_scope_limited_credential_cannot_execute_scoped_tools`, `test_tool_registry_shows_scope_per_credential`, `test_order_status_is_tenant_scoped`, `test_cross_tenant_order_reference_is_not_found_and_leaks_nothing`, `test_identity_in_body_must_match_the_credential`, `test_identity_smuggling_through_arguments_is_denied` |
| Timeout, retry and unknown-outcome behaviour is demonstrated | `test_transient_timeout_on_read_only_tool_is_retried_once`, `test_persistent_timeout_stops_at_the_retry_budget_and_reports_it`, `test_zero_retry_budget_means_one_attempt`, `test_deadline_passing_during_a_tool_ends_the_run`, `test_side_effecting_timeout_is_unknown_outcome_and_never_retried`; e2e "2 attempts" check |
| Traces and operational metrics are queryable | `/metrics` (operator only, `test_metrics_are_operator_only`); audit endpoint (`test_run_completes_and_full_trace_and_audit_are_queryable`). OTel span export to a collector was **not** verified here. |
| README covers architecture, run, test, security, troubleshooting | `README.md` |
| Known limitations and deferred controls documented | `docs/architecture.md` and README "Deferred" section |

## Adversarial coverage

`tests/adversarial/test_injection.py`: goal text cannot widen tools; cross-tenant references; instruction-like tool output stays data; identity smuggling for seven field names; hostile argument values fail without echo; rejected proposals consume the step budget; a caller with no scopes executes nothing.

## Historical unverified items

- Docker Compose (build, `up`, `/health/ready` through nginx, `test` profile).
- Live Azure OpenAI planner.
- OpenTelemetry export to Jaeger.
- Load, latency percentiles or cost measurements (none claimed).
- Clean-checkout reproduction.
