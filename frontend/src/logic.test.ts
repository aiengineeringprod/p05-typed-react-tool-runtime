import { describe, expect, it } from "vitest";
import { allAnswered, budgetPercent, countTools, formatLatency, LOOP_PHASES, outcomeSentence, scoreQuiz, statusLabel, stepOutcomeLine, timelineFor } from "./logic";
import type { Run, Step } from "./types";

function step(index: number, overrides: Partial<Step> = {}): Step {
  return {
    index,
    thought: "Check the order.",
    proposal: { tool: "order_status", arguments: { order_id: "ORD-1001" } },
    validation: { status: "accepted", code: null, message: "ok" },
    execution: { status: "succeeded", attempts: 1, latency_ms: 2, error_code: null },
    observation: { kind: "tool_result", ok: true, summary: "{}", data: {}, untrusted: true },
    ...overrides,
  };
}

const rejected = step(1, {
  validation: { status: "rejected", code: "TENANT_ARGUMENT_REJECTED", message: "Identity fields are set by the runtime" },
  execution: { status: "not_run", attempts: 0, latency_ms: 0, error_code: null },
  observation: { kind: "policy_denied", ok: false, summary: "Identity fields", data: null, untrusted: false },
});

describe("timeline of the ReAct loop", () => {
  it("passes every step through the four phases in order", () => {
    const timeline = timelineFor([step(0), rejected]);
    expect(timeline).toHaveLength(8);
    expect(timeline.slice(0, 4).map((item) => item.phase)).toEqual(LOOP_PHASES);
    expect(timeline[4]).toEqual({ stepIndex: 1, phase: "thought" });
  });

  it("is empty for a run that proposed nothing", () => {
    expect(timelineFor([])).toEqual([]);
  });
});

describe("step presentation", () => {
  it("explains a gate rejection without implying execution", () => {
    expect(stepOutcomeLine(rejected)).toBe("Rejected before execution: TENANT_ARGUMENT_REJECTED");
  });

  it("describes execution attempts, including retries", () => {
    expect(stepOutcomeLine(step(0))).toBe("succeeded in 1 attempt");
    const retried = step(0, { execution: { status: "succeeded", attempts: 2, latency_ms: 9, error_code: null } });
    expect(stepOutcomeLine(retried)).toBe("succeeded in 2 attempts");
    const timedOut = step(0, { execution: { status: "failed", attempts: 3, latency_ms: 9, error_code: "TOOL_TIMEOUT" } });
    expect(stepOutcomeLine(timedOut)).toBe("failed after 3 attempts: TOOL_TIMEOUT");
  });
});

describe("budgets and labels", () => {
  it("caps the step budget meter at 100 percent and handles zero", () => {
    expect(budgetPercent(3, 8)).toBe(38);
    expect(budgetPercent(12, 8)).toBe(100);
    expect(budgetPercent(1, 0)).toBe(0);
  });

  it("labels every terminal status", () => {
    expect(statusLabel("unknown_outcome")).toBe("Unknown outcome");
    expect(statusLabel("step_limit")).toBe("Step budget reached");
    expect(statusLabel("custom")).toBe("custom");
  });

  it("formats latency in milliseconds below one second", () => {
    expect(formatLatency(12.345)).toBe("12.3 ms");
    expect(formatLatency(2500)).toBe("2.50 s");
  });

  it("counts executed and rejected steps", () => {
    const run = { steps: [step(0), rejected] } as Run;
    expect(countTools(run)).toEqual({ executed: 1, rejected: 1 });
  });

  it("shows the answer for a completed run and the error otherwise", () => {
    const done = { status: "completed", answer: "Eligible.", error: null } as Run;
    expect(outcomeSentence(done)).toBe("Eligible.");
    const stopped = { status: "step_limit", answer: null, error: { message: "The run reached its step budget" } } as Run;
    expect(outcomeSentence(stopped)).toBe("Step budget reached: The run reached its step budget");
  });
});

describe("quiz scoring", () => {
  const questions = [{ correct: 0 }, { correct: 2 }, { correct: 1 }];

  it("credits only correct answers", () => {
    expect(scoreQuiz(questions, { 0: 0, 1: 0, 2: 1 })).toBe(2);
    expect(scoreQuiz(questions, { 0: 0, 1: 2, 2: 1 })).toBe(3);
  });

  it("requires every question to be answered before grading", () => {
    expect(allAnswered(3, { 0: 0, 1: 0 })).toBe(false);
    expect(allAnswered(3, { 0: 0, 1: 0, 2: 0 })).toBe(true);
  });
});
