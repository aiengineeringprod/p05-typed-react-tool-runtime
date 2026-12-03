import type { Run, RunStatus, Step } from "./types";

export type LoopPhase = "thought" | "call" | "validation" | "observation";
export const LOOP_PHASES: LoopPhase[] = ["thought", "call", "validation", "observation"];

export interface TimelineItem {
  stepIndex: number;
  phase: LoopPhase;
}

/** Every step passes through the four loop phases, in order. Rejected steps stop at validation's verdict. */
export function timelineFor(steps: Step[]): TimelineItem[] {
  return steps.flatMap((_, stepIndex) => LOOP_PHASES.map((phase) => ({ stepIndex, phase })));
}

export function phaseLabel(phase: LoopPhase): string {
  return { thought: "Thought", call: "Typed tool call", validation: "Validation", observation: "Observation" }[phase];
}

export function statusLabel(status: RunStatus | string): string {
  const labels: Record<string, string> = {
    in_progress: "In progress",
    completed: "Completed",
    step_limit: "Step budget reached",
    deadline_exceeded: "Deadline exceeded",
    unknown_outcome: "Unknown outcome",
    failed: "Failed",
  };
  return labels[status] ?? status;
}

export function stepVerdict(step: Step): "accepted" | "rejected" {
  return step.validation.status;
}

export function stepOutcomeLine(step: Step): string {
  if (step.validation.status === "rejected") {
    return `Rejected before execution: ${step.validation.code ?? "REJECTED"}`;
  }
  const { status, attempts, error_code: code } = step.execution;
  const tries = attempts === 1 ? "1 attempt" : `${attempts} attempts`;
  return code ? `${status} after ${tries}: ${code}` : `${status} in ${tries}`;
}

export function budgetPercent(stepsUsed: number, maxSteps: number): number {
  if (maxSteps <= 0) return 0;
  return Math.min(100, Math.round((stepsUsed / maxSteps) * 100));
}

export function outcomeSentence(run: Run): string {
  if (run.status === "completed") return run.answer ?? "The loop finished without an answer.";
  if (run.error) return `${statusLabel(run.status)}: ${run.error.message}`;
  return statusLabel(run.status);
}

export function formatLatency(ms: number): string {
  return ms < 1000 ? `${ms.toFixed(1)} ms` : `${(ms / 1000).toFixed(2)} s`;
}

export function countTools(run: Run): { executed: number; rejected: number } {
  return {
    executed: run.steps.filter((step) => step.validation.status === "accepted").length,
    rejected: run.steps.filter((step) => step.validation.status === "rejected").length,
  };
}

/** Quiz scoring: only a question answered with its correct option earns credit. */
export function scoreQuiz(questions: { correct: number }[], answers: Record<number, number>): number {
  return questions.filter((question, index) => answers[index] === question.correct).length;
}

export function allAnswered(total: number, answers: Record<number, number>): boolean {
  return Object.keys(answers).length === total;
}
