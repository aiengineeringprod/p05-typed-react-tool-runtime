# Architecture: P05 Typed ReAct Tool Runtime

## Loop

```mermaid
flowchart LR
  G[Goal + limits] --> T[think: planner proposes]
  T -->|final| F[completed]
  T -->|call_tool| V[validate: policy gate]
  V -->|rejected| R[record observation]
  V -->|accepted| A[act: typed call, timeout, bounded retry]
  A --> R
  R -->|budget / deadline / unknown outcome| F2[terminal status]
  R -->|continue| T
```

The loop is a LangGraph `StateGraph` (`backend/app/runtime.py`). Terminal statuses: `completed`,
`step_limit`, `deadline_exceeded`, `unknown_outcome`, `failed`.

## Request path

1. `X-API-Key` maps to a principal (tenant, caller, role, scopes) through `AUTH_KEYS`.
2. The body's `tenant_id` and `caller_id` must match the principal (403 otherwise).
3. `Idempotency-Key` is reserved per tenant. A replay returns the stored run (200); a changed payload returns 409.
4. The runtime runs the loop under the run deadline and step budget.
5. Each step is written to the run record. Each rejection, execution and the final status is written to `tool_audit_events`.

## Components

| Component | File | Responsibility |
|---|---|---|
| Contracts | `backend/app/contracts.py` | Request, step, run, audit and tool-descriptor models; error taxonomy |
| Policy gate | `backend/app/policy.py` | Deny unknown tools, check scope, refuse identity fields, validate arguments |
| Runtime | `backend/app/runtime.py` | LangGraph ReAct loop with explicit terminal states |
| Tools | `backend/app/tools/*.py` | One read-only Pydantic-typed tool per file, registered in `tools/__init__.py` |
| Planners | `backend/app/planner/*.py` | Fixture (deterministic, offline) and Azure OpenAI (LangChain, strict JSON decisions) |
| Store | `backend/app/store.py` | Runs, idempotency, audit rows, reconciliation of interrupted runs |
| Telemetry | `backend/app/telemetry.py` | OpenTelemetry spans per loop phase; Prometheus counters and histogram |

## Tools

| Tool | Scope | Side effects | Timeout | Notes |
|---|---|---|---|---|
| `order_status` | `orders:read` | none | 2 s | Tenant-scoped; no contact details returned |
| `customer_tier` | `customers:read` | none | 2 s | Tier and country code only |
| `policy_lookup` | `policy:read` | none | 1 s | Shipping clause is labelled untrusted content |
| `calculate_refund` | `finance:calculate` | none | 1 s | Inclusive window boundary |

## Decisions

- **Deny by default.** A tool must be registered and its scope granted. The model cannot discover tools.
- **Identity from the credential only.** A proposal containing `tenant_id`, `caller_id`, `role`, `scopes`, `principal` or `policy_version` is refused before validation.
- **Rejections are observations.** A rejected proposal returns to the planner as data and spends a step, so recovery is possible but bounded.
- **Retries only for read-only tools.** A timed-out tool with `side_effects=False` and `idempotent=True` is retried up to `max_tool_retries`, never past the deadline. A side-effecting tool that times out is `unknown_outcome` and is not retried.
- **Tool output is untrusted.** Every successful observation carries `untrusted: true`. The fixture planner and the Azure prompt both treat it as data.
- **Thoughts are short rationales.** Thoughts are truncated to 240 characters. Telemetry carries tool names and outcomes, never goals or arguments.

## Known limits and deferred controls

- Only the fixture planner is exercised end-to-end. The Azure adapter is covered by unit tests with an injected fake chat model; no live Azure call was made.
- No MCP server is run. Tool descriptors carry `name`, `description` and a JSON Schema, so a wrapper is possible later.
- Run goals and outputs are retained in the lab database. Retention and deletion rules are not implemented.
- No write tools exist. The unknown-outcome path is exercised with a test-only side-effecting tool.
- No load test or benchmark is claimed.
- Vector retrieval and an ingestion pipeline are out of scope for this PRD.
