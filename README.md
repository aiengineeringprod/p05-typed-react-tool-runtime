# P05 | Typed ReAct Tool Runtime

A bounded observe-decide-act loop. A goal enters; the planner proposes one typed, read-only tool call at a time; a policy gate validates every proposal before anything runs; each observation returns to the planner as untrusted data. Every run has a step budget, a deadline, bounded retries for read-only tools, an unknown-outcome rule for side effects, and an audit trail.

## Run with Docker Compose (primary path)

```bash
cp .env.example .env          # then set P05_API_KEY and POSTGRES_PASSWORD (openssl rand -hex 32)
docker compose up --build -d
curl http://127.0.0.1:5205/api/v1/session -H "X-API-Key: $(grep ^P05_API_KEY .env | cut -d= -f2)"
```

- UI: http://127.0.0.1:5205 (paste `P05_API_KEY` from `.env`)
- Swagger: http://127.0.0.1:5205/docs (proxied to the API)
- Readiness: http://127.0.0.1:5205/health/ready
- Tests in containers: `docker compose --profile test run --rm tests` and `docker compose --profile test run --rm ui-tests`

> The original build ran natively while Docker was unavailable. See [the verification report](docs/verification.md)
> for newer isolated fixture Compose/browser results.

## Screenshots

| | |
|---|---|
| ![ReAct Lab](docs/screenshots/react-lab.png) | ReAct Lab: animated loop, typed calls, gate verdicts and observations |
| ![Tool Registry](docs/screenshots/tool-registry.png) | Tool Registry: one file per tool with JSON Schemas and scopes |
| ![Run History](docs/screenshots/run-history.png) | Run History: run trace and append-only audit trail |
| ![Knowledge Base](docs/screenshots/knowledge-base.png) | About this Project: the loop, the gate and the bounds |
| ![Code Explained](docs/screenshots/code-explained.png) | Code Explained: allowlisted backend source |
| ![API Explorer](docs/screenshots/api-explorer.png) | API Explorer: operations from the live OpenAPI spec |
| ![Check My Understanding](docs/screenshots/understanding.png) | Check My Understanding: five tracks, seven questions each |
| ![Mobile](docs/screenshots/mobile.png) | Phone width, no horizontal scroll |

## Architecture

See `docs/architecture.md` for the loop diagram, components, tool table and decisions. In short: FastAPI for the HTTP boundary, Pydantic v2 for every contract, LangGraph for the loop, a deny-by-default registry, PostgreSQL for runs and audit rows, and OpenTelemetry plus Prometheus for telemetry. React and Vite serve the UI through nginx in Compose.

Tools in this slice (read-only, tenant-scoped, one file each under `backend/app/tools/`):

- `order_status`: order state for the caller's tenant. Never returns contact details.
- `customer_tier`: tier and country code. Never returns the name.
- `policy_lookup`: controlled policy clauses. The shipping document carries untrusted vendor text, which is labelled.
- `calculate_refund`: pure eligibility calculation with inclusive window boundaries.

Fixture data uses invented identifiers and `.invalid` addresses.

## Local run without Docker

```bash
# Backend (Python 3.11+, PostgreSQL 16+ reachable at DATABASE_URL)
cd backend && python -m venv .venv && . .venv/bin/activate && pip install '.[test]'
DATABASE_URL=postgresql+asyncpg://user:pass@127.0.0.1:5432/p05 \
AUTH_KEYS='{"<your 32+ char key>":{"tenant_id":"learning-lab","caller_id":"local-engineer","role":"operator"}}' \
  uvicorn app.main:app --port 8005

# Frontend
cd frontend && npm ci && P05_API_UPSTREAM=http://127.0.0.1:8005 node node_modules/vite/bin/vite.js --port 5205
```

## Tests

```bash
cd backend && TEST_DATABASE_URL=postgresql+asyncpg://user:pass@127.0.0.1:5432/p05_test python -m pytest -q
cd frontend && node node_modules/typescript/bin/tsc --noEmit && node node_modules/vitest/vitest.mjs run
cd frontend && P05_API_KEY=<key> node node_modules/@playwright/test/cli.js test
```

Database-backed tests need a database whose name starts with `p05_test`. Without one they are skipped. The unit and adversarial suites always run.

Verified counts in this checkout: backend 96 (82 unit and adversarial, 14 database integration), frontend 22 (Vitest), Playwright 2. See `docs/verification.md`.

## Security

- Identity comes from `X-API-Key` only. Tenant and caller in the body must match the credential.
- Tools are denied by default. Scopes are per tool; a proposal cannot name a tool outside the registry.
- A proposal that carries identity fields (`tenant_id`, `role`, `scopes`, ...) is refused before validation.
- Validation errors name fields, never values, so hostile input is not echoed.
- Tool output and policy text are untrusted data. Telemetry carries no goal text or arguments.
- `.env` is gitignored. Only `.env.example` is committed.

Residual risks: no retention or deletion job for goals and outputs; the Azure key path uses an API key in the local `.env` (managed identity is the Azure target); no rate limiting beyond the concurrent-run cap.

## Troubleshooting

- **`/health/ready` returns 503:** the database is not reachable. Check `DATABASE_URL` and that the `db` service is healthy.
- **401 `AUTHENTICATION_REQUIRED`:** the key is missing or differs from `AUTH_KEYS`.
- **409 `IDEMPOTENCY_CONFLICT`:** the same `Idempotency-Key` was reused with a different payload. Send a new key.
- **429 `CAPACITY_EXHAUSTED`:** the concurrent-run cap (`max_concurrent_runs`) is reached. Retry.
- **Vite shows 403 "outside of Vite serving allow list" or Vitest shows `ERR_MODULE_NOT_FOUND`:** the checkout path contains a colon. Use Docker, or run the frontend from a copy at a path without `:`.
- **Azure planner shows not configured:** set `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_DEPLOYMENT` and `AZURE_OPENAI_API_KEY`. Live Azure was not verified.

## Deferred (not in this slice)

- Azure live verification and managed-identity token provider.
- MCP server wrapper around the registry.
- Write tools and human approval gates.
- Retention, deletion and redaction jobs.
- Load testing, latency percentiles and cost attribution.
- Retrieval and ingestion (PRD scope notes these as later composition).

<!-- COMPOSE_CI:START -->
## Portable Compose CI

The [Compose CI workflow](.github/workflows/compose-ci.yml) runs on pull requests,
pushes to `main`/`master`, and manual dispatch. It builds images, executes backend
and frontend tests, starts a fresh fixture stack, and checks readiness, OpenAPI
and Swagger through the UI proxy.
This project also runs Playwright scenarios; install frontend dependencies and Chromium before running locally.

Run the same checks from this project directory:

```bash
python3 .github/scripts/compose_ci.py --project-id p05 --browser
```

CI generates temporary credentials from `.env.example`; it does not read or
overwrite your `.env`. It removes only its own temporary Compose stack and volumes.
Safe summaries, redacted logs and available browser screenshots are written to
`ci-artifacts/` (git-ignored). No Azure credentials or paid model calls are required.

Workflow presence/configuration validation is not a hosted CI success claim,
live Azure verification or production certification.
<!-- COMPOSE_CI:END -->
