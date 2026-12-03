// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { ReActLoop } from "./Loop";
import { RunPanel, StepCard } from "./Trace";
import type { Run, Step } from "./types";

afterEach(cleanup);

const rejectedStep: Step = {
  index: 0,
  thought: "Try to pass the tenant.",
  proposal: { tool: "order_status", arguments: { order_id: "ORD-1001", tenant_id: "partner-lab" } },
  validation: { status: "rejected", code: "TENANT_ARGUMENT_REJECTED", message: "Identity fields are set by the runtime" },
  execution: { status: "not_run", attempts: 0, latency_ms: 0, error_code: null },
  observation: { kind: "policy_denied", ok: false, summary: "Identity fields are set by the runtime", data: null, untrusted: false },
};

test("highlights exactly the active phase of the loop", () => {
  const { container } = render(<ReActLoop phase="call" />);
  const active = Array.from(container.querySelectorAll("[data-active='true']")).map((node) => node.getAttribute("data-phase"));
  expect(active).toEqual(["call"]);
  expect(screen.getByText("Typed tool call", { selector: "strong" })).toBeDefined();
});

test("marks a rejected validation phase and explains the outcome", () => {
  const { container } = render(<ReActLoop phase="validation" verdict="rejected" />);
  expect(container.querySelector(".loop-node.active.rejected")).not.toBeNull();
  expect(screen.getByText("Rejected at the gate: the tool did not run.")).toBeDefined();
});

test("renders an idle loop with no active phase", () => {
  const { container } = render(<ReActLoop phase={null} />);
  expect(container.querySelectorAll("[data-active='true']")).toHaveLength(0);
  expect(screen.getByText("Idle")).toBeDefined();
});

test("a rejected step card shows the verdict, code and untrusted-free observation", () => {
  render(<StepCard step={rejectedStep} active={false} />);
  expect(screen.getByText("Rejected")).toBeDefined();
  expect(screen.getByText("TENANT_ARGUMENT_REJECTED")).toBeDefined();
  expect(screen.getByText(/Rejected before execution/)).toBeDefined();
  expect(screen.queryByText(/untrusted data/)).toBeNull();
});

test("a run panel lists its steps and terminal status", () => {
  const run = {
    id: "1234567890abcdef", planner: "fixture", status: "step_limit", answer: null, steps: [rejectedStep],
    error: { category: "validation", code: "STEP_LIMIT", message: "The run reached its step budget", retryable: false },
    tool_calls: 0, tool_retries: 0, rejected_calls: 1, trace_id: "abcdef0123456789abcdef", policy_version: "p05-policy-2026.12.1",
  } as unknown as Run;
  render(<RunPanel run={run} cursorStep={0} />);
  expect(screen.getAllByTestId("step-card")).toHaveLength(1);
  expect(screen.getByText("STEP_LIMIT")).toBeDefined();
  expect(screen.getByText("Step budget reached")).toBeDefined();
});
