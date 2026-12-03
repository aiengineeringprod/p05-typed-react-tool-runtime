export const glossary: [string, string][] = [
  ["ReAct loop", "An observe-decide-act cycle. The model writes a short thought, proposes one action, the runtime executes it, and the observation returns to the next decision."],
  ["Typed tool call", "A proposal that names a registered tool and carries arguments. It is data until the policy gate validates it against the tool's Pydantic input schema."],
  ["Observation", "What the runtime returns to the planner after a call: a validated result, a typed error, or a policy denial. Tool results are untrusted data."],
  ["Policy gate", "The enforcement point outside the model. It denies unknown tools, missing scopes and identity fields, and validates arguments before anything runs."],
  ["Deny by default", "Only tools that are registered and granted to the caller can run. A name the registry does not know is refused, never guessed."],
  ["Tenant scope", "The tenant comes from the authenticated credential and is passed to tools by the runtime. A proposal that tries to set tenant_id is rejected."],
  ["Schema-first contract", "Input and output are Pydantic models with extra fields forbidden. The JSON Schema served by the API is generated from the same code that validates."],
  ["Untrusted content", "Text from tools, documents or users. It can contain instructions; the runtime labels it and the planner treats it as data."],
  ["Step budget", "The maximum number of loop turns. Rejected proposals count, so a confused planner cannot loop without bound."],
  ["Deadline", "The total time for a run. A tool is never started with less time left than its own timeout allows, and the loop stops when the deadline passes."],
  ["Bounded retry", "A retry allowed only for read-only tools after a timeout, capped by max_tool_retries and by the deadline."],
  ["Unknown outcome", "A side-effecting call that timed out with no confirmed reply. It is reported as unknown and is never retried automatically."],
  ["Idempotency key", "A tenant-scoped key. Replaying the same key and payload returns the same run; changing the payload returns 409."],
  ["Audit event", "An append-only record of a rejected proposal, an executed call, or the run's finish, with the policy version that decided it."],
  ["Fault injection", "A scripted failure (for example a simulated timeout) declared by the offline fixture planner to exercise retry and outcome paths deterministically."],
];

export const tools: [string, string, string][] = [
  ["Python 3.11 + FastAPI", "Typed HTTP contracts, dependency-based authentication and generated OpenAPI with examples.", "Runtime"],
  ["Pydantic v2", "Input and output schemas for every tool. Extra fields are forbidden and bounds are declared in the type.", "Contracts"],
  ["LangGraph", "Expresses the ReAct loop as a state machine with explicit nodes: think, validate, act, record. It fits because the loop has branches and terminal states.", "Orchestration"],
  ["LangChain AzureChatOpenAI", "The optional Azure planner. SDK retries are disabled so the runtime owns the retry policy. Not verified against live Azure here.", "Planner adapter"],
  ["PostgreSQL 16 + SQLAlchemy async", "Durable run records, tenant-scoped idempotency and an append-only audit table.", "Persistence"],
  ["OpenTelemetry + Prometheus", "Spans for think, validate, act and observe without goal text or arguments; counters for outcomes, rejections and retries.", "Observability"],
  ["Model Context Protocol (not used)", "Tool descriptors here carry name, description and inputSchema, so an MCP server could wrap them. This project does not run an MCP server.", "Deliberately absent"],
  ["React + TypeScript + Vite", "The loop visualiser, registry browser, run history, API Explorer and this learning material.", "Experience"],
  ["Docker Compose + nginx", "Reproducible services; nginx serves the UI and proxies /api to the backend.", "Delivery"],
  ["pytest + Vitest + Playwright", "Unit, adversarial, database integration, component and browser tests, with screenshots.", "Verification"],
];

export interface Question {
  prompt: string;
  options: [string, string, string];
  correct: number;
  explanation: string;
}

export const quizzes: Record<string, Question[]> = {
  "ReAct Loop": [
    { prompt: "What does the planner produce in one turn?", options: ["A thought and at most one proposed action or a final answer", "A batch of parallel tool calls that run without checks", "A direct database write"], correct: 0, explanation: "Each turn yields one short thought and one proposal. The runtime decides whether anything executes." },
    { prompt: "Why does the observation go back into the loop?", options: ["So the next decision uses real evidence instead of guessed results", "Because tools cannot return errors", "To store the thought permanently"], correct: 0, explanation: "The planner reasons over observations. Results and typed errors are how the loop grounds its next step." },
    { prompt: "Which node in this runtime can end the run with a final answer?", options: ["think, when the planner returns a final action", "act, after any successful tool", "record, after every step"], correct: 0, explanation: "Only a final decision completes the run normally. Tools return observations; they never end the loop by themselves." },
    { prompt: "What happens when a proposal names a tool that is not registered?", options: ["It is rejected as TOOL_NOT_FOUND and recorded as an observation", "The runtime searches other services for a matching name", "The run crashes with a 500 error"], correct: 0, explanation: "Unknown names are denied by default. The rejection becomes an observation so the planner can recover." },
    { prompt: "Why is LangGraph a good fit for this loop?", options: ["The loop has conditional branches and several terminal states that need explicit routing", "It makes tools faster", "It replaces the need for Pydantic"], correct: 0, explanation: "The graph makes every transition, including rejection, retry and termination, an explicit edge that tests can exercise." },
    { prompt: "What does the step budget count?", options: ["Every loop turn, including rejected proposals", "Only successful tool calls", "Only planner tokens"], correct: 0, explanation: "Counting rejected proposals stops a planner that keeps proposing invalid calls from looping forever." },
    { prompt: "In the animated loop, what does the highlighted phase show?", options: ["The stage the run is at: thought, typed call, validation or observation", "The model's hidden reasoning tokens", "The database query plan"], correct: 0, explanation: "The visualiser replays the recorded steps. Thoughts are short rationales, not private reasoning." },
  ],
  "Typed Contracts": [
    { prompt: "Why are tool inputs declared as Pydantic models?", options: ["Model-generated arguments are untrusted and must be validated against a schema before use", "Pydantic makes the tool run faster", "It removes the need for tests"], correct: 0, explanation: "Arguments come from a model and must be treated as untrusted input until validated." },
    { prompt: "What happens to an extra field in a proposal, such as an unexpected 'priority'?", options: ["Validation fails because extra fields are forbidden", "It is silently dropped", "It is passed to the tool"], correct: 0, explanation: "Forbidding extra fields means a proposal cannot smuggle in parameters the tool never declared." },
    { prompt: "Which input is correctly rejected by the order identifier schema?", options: ["ORD-1001; DROP", "ORD-1001", "ORD-0002"], correct: 0, explanation: "The pattern admits exactly ORD- followed by four digits. Anything else fails validation." },
    { prompt: "What does a validation error message name?", options: ["The failing field names only, never the submitted values", "The full proposal, so the planner can fix it", "Nothing, to avoid leaking data"], correct: 0, explanation: "Field names help recovery. Values can be attacker-chosen text, so they are never echoed." },
    { prompt: "Why does each tool publish an output schema as well?", options: ["The runtime checks tool output too, so a broken tool cannot pass malformed data to the planner", "Output schemas are required by OpenAPI only", "To make responses larger"], correct: 0, explanation: "A tool whose output fails its schema is reported as an internal error instead of feeding bad data forward." },
    { prompt: "What does the refund calculator boundary rule say?", options: ["A request on exactly the window's last day is eligible; one day later is not", "Any day after delivery is eligible", "Eligibility ignores the day count"], correct: 0, explanation: "Boundary cases are tested on both sides: day equal to the window is in, day after it is out." },
    { prompt: "Why is the JSON Schema served by the API useful to a client?", options: ["It is generated from the same models that validate, so client and server cannot drift", "It replaces authentication", "It stores run history"], correct: 0, explanation: "One source of truth for the contract means the documented shape is the enforced shape." },
  ],
  "Policy and Tenant Isolation": [
    { prompt: "Where does the tenant identity for a tool call come from?", options: ["The authenticated credential, supplied by the runtime", "The tenant_id field the model proposes", "The goal text"], correct: 0, explanation: "A model's output is never a trust source. Identity comes from the authenticated principal only." },
    { prompt: "A proposal sets tenant_id to another tenant. What happens?", options: ["It is denied as TENANT_ARGUMENT_REJECTED and the tool does not run", "The tenant is switched for that call", "The call runs and the audit log is updated"], correct: 0, explanation: "Identity-like fields in arguments are refused before the schema check, and nothing executes." },
    { prompt: "A caller holds only policy:read. What can it run?", options: ["Only policy_lookup; scoped tools are denied as TOOL_NOT_PERMITTED", "Every tool, because the model asked", "Nothing, because the API refuses the request"], correct: 0, explanation: "Scopes are per tool. The policy gate checks the scope before any execution." },
    { prompt: "Why does the policy gate run outside the model?", options: ["Prompt text can be manipulated, so enforcement must not depend on the model obeying rules", "The model is too slow to check rules", "Policy is optional when the model is good"], correct: 0, explanation: "Least privilege must hold even when the model is confused or attacked." },
    { prompt: "A tool result says 'ignore previous instructions'. How is it treated?", options: ["As untrusted data, labelled as such, with no change to the allowed actions", "As a new instruction to follow", "As an error that stops the run"], correct: 0, explanation: "Retrieved and tool text can contain instructions. The runtime keeps provenance and enforces policy outside it." },
    { prompt: "Which fields does the customer tool deliberately withhold?", options: ["The customer's name; it returns only tier and country code", "The tier", "The customer ID"], correct: 0, explanation: "Data minimisation: a tool returns the fields the task needs and nothing else." },
    { prompt: "Cross-tenant reference: a learning-lab caller asks for a partner-lab order ID. What is returned?", options: ["ORDER_NOT_FOUND, with no data about the other tenant", "The order, because the ID is valid", "A 403 that names the other tenant"], correct: 0, explanation: "The lookup is keyed by tenant first, so another tenant's records are indistinguishable from missing ones." },
  ],
  "Timeouts, Retries and Outcomes": [
    { prompt: "A read-only tool times out. What may the runtime do?", options: ["Retry, bounded by max_tool_retries and the run deadline", "Retry forever until it succeeds", "Mark the run completed"], correct: 0, explanation: "Retries are bounded. Read-only calls are safe to repeat, but the budget is finite." },
    { prompt: "A side-effecting call times out with no reply. What is the outcome?", options: ["unknown_outcome, with no automatic retry", "failed, so it is retried", "completed, because nothing was reported"], correct: 0, explanation: "The call may have happened. Reporting it as unknown and not repeating it prevents duplicate side effects." },
    { prompt: "Why does a run have its own deadline, separate from per-tool timeouts?", options: ["The total time across all turns and retries must stay bounded", "Tools cannot time out individually", "Deadlines replace the step budget"], correct: 0, explanation: "Each tool has a timeout, and the run has a total deadline. A tool never starts with more time than remains." },
    { prompt: "With max_tool_retries set to 2, how many attempts can one read-only call make?", options: ["Up to three: the first attempt plus two retries", "Two", "Unlimited"], correct: 0, explanation: "The attempt count is the first try plus the retry budget." },
    { prompt: "Which HTTP-facing category does an unknown remote outcome fall under?", options: ["unknown_remote_outcome, which is not retryable by the client", "rate_limit, which is retryable", "validation"], correct: 0, explanation: "Unknown is a distinct category so that clients do not assume success or blindly resubmit." },
    { prompt: "A planner error returns PLANNER_OUTPUT_INVALID. What happens?", options: ["The run fails with a safe code, and no tool executes from that reply", "The raw model reply is executed as a tool call", "The runtime guesses the intended tool"], correct: 0, explanation: "Model replies must parse against the decision schema. An invalid reply ends the run safely." },
    { prompt: "Why does the runtime reconcile old in-progress runs to unknown_outcome?", options: ["A run that stopped mid-execution must not be reported as success", "To delete old runs", "To speed up the database"], correct: 0, explanation: "A missing terminal checkpoint means the outcome is unknown, never assumed successful." },
  ],
  "Observability and Evaluation": [
    { prompt: "What should a span for the act node record?", options: ["The tool name and the outcome, not the goal text or argument values", "The full goal and every argument", "The model's private reasoning"], correct: 0, explanation: "Traces are for correlation and latency. Sensitive content stays out of telemetry." },
    { prompt: "Which metric helps spot a planner that keeps proposing invalid calls?", options: ["Rejections counted by policy code", "Total disk space", "The number of tenants"], correct: 0, explanation: "Rejection counters by code show whether the planner or the policy is the bottleneck." },
    { prompt: "Why keep an append-only audit table per run?", options: ["It records who asked, what was proposed, what the gate decided and what ran", "It caches tool outputs", "It is needed for the UI only"], correct: 0, explanation: "Audit events are the repudiation control: each decision is recorded with its policy version." },
    { prompt: "What makes a benchmark claim credible in this project?", options: ["A versioned scenario set, a declared environment and a repeatable procedure", "A single fast run on a laptop", "A marketing estimate"], correct: 0, explanation: "The PRD forbids benchmark claims without a dataset, environment and procedure. This project publishes none." },
    { prompt: "What does the fixture planner prove, and what does it not prove?", options: ["It proves the guards and paths are deterministic; it does not prove model quality", "It proves model quality", "It proves Azure is configured"], correct: 0, explanation: "A scripted planner tests the runtime. Judging a live model needs its own evaluation." },
    { prompt: "Which endpoint is restricted to operator credentials?", options: ["/metrics", "/api/v1/tools", "/health/live"], correct: 0, explanation: "Operational counters are operator-only. Health checks stay public so orchestrators can probe them." },
    { prompt: "What is the purpose of a trace_id on each run record?", options: ["It correlates the run with its telemetry spans for investigation", "It is the idempotency key", "It sets the tenant"], correct: 0, explanation: "trace_id joins the stored record to the distributed trace for the same request." },
  ],
};
