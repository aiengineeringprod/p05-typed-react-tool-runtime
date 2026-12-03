export type Planner = "fixture" | "azure_openai";
export type Scenario =
  | "none" | "malformed_arguments" | "tenant_injection" | "unknown_tool"
  | "transient_timeout" | "timeout_exhausted" | "step_limit" | "injection_in_output";
export type RunStatus = "in_progress" | "completed" | "step_limit" | "deadline_exceeded" | "unknown_outcome" | "failed";

export interface Session {
  tenant_id: string;
  caller_id: string;
  role: "engineer" | "operator";
  scopes: string[];
}

export interface ErrorInfo {
  category: string;
  code: string;
  message: string;
  retryable: boolean;
}

export interface Proposal {
  tool: string | null;
  arguments: Record<string, unknown>;
}

export interface Validation {
  status: "accepted" | "rejected";
  code: string | null;
  message: string;
}

export interface Execution {
  status: "succeeded" | "failed" | "unknown_outcome" | "not_run";
  attempts: number;
  latency_ms: number;
  error_code: string | null;
}

export interface Observation {
  kind: "tool_result" | "tool_error" | "validation_error" | "policy_denied" | "final";
  ok: boolean;
  summary: string;
  data: Record<string, unknown> | null;
  untrusted: boolean;
}

export interface Step {
  index: number;
  thought: string;
  proposal: Proposal;
  validation: Validation;
  execution: Execution;
  observation: Observation;
}

export interface Run {
  id: string;
  tenant_id: string;
  caller_id: string;
  idempotency_key: string;
  purpose: string;
  goal: string;
  planner: Planner;
  scenario: Scenario;
  contract_version: string;
  policy_version: string;
  status: RunStatus;
  answer: string | null;
  steps: Step[];
  limits: { max_steps: number; deadline_seconds: number; max_tool_retries: number };
  tool_calls: number;
  tool_retries: number;
  rejected_calls: number;
  error: ErrorInfo | null;
  trace_id: string;
  latency_ms: number;
  created_at: string;
  completed_at: string | null;
}

export interface AuditEvent {
  run_id: string;
  sequence: number;
  action: "tool.rejected" | "tool.executed" | "run.finished";
  resource: string;
  outcome: string;
  policy_version: string;
  created_at: string;
}

export interface JsonSchema {
  type?: string;
  properties?: Record<string, { type?: string; enum?: string[]; pattern?: string; minimum?: number; maximum?: number; description?: string; anyOf?: { type?: string }[] }>;
  required?: string[];
}

export interface ToolDescriptor {
  name: string;
  version: string;
  description: string;
  required_scope: string;
  side_effects: boolean;
  idempotent: boolean;
  timeout_seconds: number;
  allowed_for_caller: boolean;
  input_schema: JsonSchema;
  output_schema: JsonSchema;
}

export interface PlannerInfo {
  name: Planner;
  configured: boolean;
  model: string | null;
  capabilities: string[];
}

export interface TaxonomyEntry {
  category: string;
  retryable: boolean;
  http_status: number;
  meaning: string;
}

export interface ApiOperation {
  path: string;
  method: string;
  summary: string;
}
