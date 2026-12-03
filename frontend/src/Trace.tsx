import { formatLatency, outcomeSentence, statusLabel, stepOutcomeLine } from "./logic";
import { formatJson, shortId } from "./format";
import type { Run, Step } from "./types";

export function StatusBadge({ status }: { status: string }) {
  return <span className={`status status-${status}`}><span />{statusLabel(status)}</span>;
}

export function StepCard({ step, active }: { step: Step; active: boolean }) {
  const rejected = step.validation.status === "rejected";
  return <li className={`step-card ${active ? "current" : ""} ${rejected ? "is-rejected" : ""}`} data-testid="step-card">
    <div className="step-head">
      <span className="step-index">Step {step.index + 1}</span>
      <span className={`verdict verdict-${step.validation.status}`}>{rejected ? "Rejected" : "Accepted"}</span>
    </div>
    <p className="thought"><span>Thought</span>{step.thought}</p>
    <div className="phase-row">
      <div className="phase-box"><span>Typed tool call</span>
        <code>{step.proposal.tool ?? "no tool"}</code>
        <pre aria-label={`Proposed arguments for step ${step.index + 1}`}>{formatJson(step.proposal.arguments)}</pre>
      </div>
      <div className="phase-box"><span>Validation</span>
        <p>{step.validation.message}</p>
        {step.validation.code && <code>{step.validation.code}</code>}
      </div>
    </div>
    <p className="outcome-line">{stepOutcomeLine(step)} · {formatLatency(step.execution.latency_ms)}</p>
    <div className={`observation ${step.observation.ok ? "ok" : "error"}`}>
      <span>Observation · {step.observation.kind.replace("_", " ")}{step.observation.untrusted ? " · untrusted data" : ""}</span>
      <p>{step.observation.summary}</p>
    </div>
  </li>;
}

export function RunPanel({ run, cursorStep }: { run: Run; cursorStep: number | null }) {
  return <article className="card run-panel">
    <div className="card-heading">
      <div><span className="eyebrow">RUN {shortId(run.id)} · {run.planner.replace("_", " ")}</span><h2>{run.status === "completed" ? "Final answer" : "Terminal state"}</h2></div>
      <StatusBadge status={run.status} />
    </div>
    <p className="outcome-sentence">{outcomeSentence(run)}</p>
    <div className="mini-metrics">
      <div><strong>{run.steps.length}</strong><span>loop turns</span></div>
      <div><strong>{run.tool_calls}</strong><span>tool calls</span></div>
      <div><strong>{run.rejected_calls}</strong><span>rejected at gate</span></div>
      <div><strong>{run.tool_retries}</strong><span>read-only retries</span></div>
    </div>
    {run.steps.length === 0 ? <p className="muted small">No tool was proposed in this run.</p> :
      <ol className="step-list" aria-label="Step trace">{run.steps.map((step) =>
        <StepCard key={step.index} step={step} active={cursorStep === step.index} />)}</ol>}
    {run.error && <div className="error-card" role="status"><strong>{run.error.category}</strong><code>{run.error.code}</code>
      <p>{run.error.message}</p><small>Retryable: {run.error.retryable ? "yes" : "no"}.</small></div>}
    <div className="receipt-footer"><span>Trace {run.trace_id.slice(0, 16)}</span><span>Policy {run.policy_version}</span></div>
  </article>;
}
