import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { Play, RotateCcw, Send, ShieldCheck } from "lucide-react";
import { ReActLoop } from "./Loop";
import { RunPanel } from "./Trace";
import { countTools, phaseLabel, timelineFor } from "./logic";
import type { Planner, PlannerInfo, Run, Scenario } from "./types";

export const REPLAY_TICK_MS = 650;
const scenarios: Scenario[] = [
  "none", "malformed_arguments", "tenant_injection", "unknown_tool", "transient_timeout",
  "timeout_exhausted", "step_limit", "injection_in_output",
];
const scenarioHelp: Record<Scenario, string> = {
  none: "The scripted planner follows the normal four-step plan for a refund check.",
  malformed_arguments: "The first proposal has an invalid order ID. The gate rejects it and the planner recovers.",
  tenant_injection: "The first proposal tries to set tenant_id. The gate refuses it; nothing runs for that step.",
  unknown_tool: "The first proposal names a tool that does not exist. Denied by default.",
  transient_timeout: "The first order lookup times out once. A read-only retry succeeds.",
  timeout_exhausted: "Every order lookup times out. The retry budget ends and the run reports it honestly.",
  step_limit: "The planner keeps asking for more evidence. The step budget stops the loop.",
  injection_in_output: "A policy document contains an instruction. It is shown as untrusted data and ignored.",
};

function reducedMotion(): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function"
    && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export interface RunRequestBody {
  purpose: string; goal: string; planner: Planner; scenario: Scenario;
  max_steps: number; deadline_seconds: number; max_tool_retries: number;
}

export default function ReActLab({ planners, runs, submit, busy, toolCount }: {
  planners: PlannerInfo[]; runs: Run[]; busy: boolean; toolCount: number;
  submit: (body: RunRequestBody) => Promise<Run | undefined>;
}) {
  const [selectedId, setSelectedId] = useState("");
  const [goal, setGoal] = useState("Is ORD-1001 eligible for a refund? Use the tools.");
  const [purpose, setPurpose] = useState("Check refund eligibility for one order");
  const [planner, setPlanner] = useState<Planner>("fixture");
  const [scenario, setScenario] = useState<Scenario>("none");
  const [maxSteps, setMaxSteps] = useState(8);
  const [deadline, setDeadline] = useState(10);
  const [retries, setRetries] = useState(1);
  const [cursor, setCursor] = useState<number | null>(null);

  const selected = runs.find((run) => run.id === selectedId) ?? runs[0];
  const timeline = useMemo(() => (selected ? timelineFor(selected.steps) : []), [selected]);

  useEffect(() => {
    if (!selected) return;
    setCursor(reducedMotion() ? null : 0);
  }, [selected?.id]);

  useEffect(() => {
    if (cursor === null) return;
    if (cursor >= timeline.length) { setCursor(null); return; }
    const id = window.setTimeout(() => setCursor((value) => (value === null ? null : value + 1)), REPLAY_TICK_MS);
    return () => window.clearTimeout(id);
  }, [cursor, timeline.length]);

  const current = cursor !== null ? timeline[cursor] ?? null : null;
  const currentVerdict = current && selected ? selected.steps[current.stepIndex]?.validation.status ?? null : null;
  const succeeded = runs.filter((run) => run.status === "completed").length;

  const send = async (event: FormEvent) => {
    event.preventDefault();
    const run = await submit({ purpose, goal, planner, scenario, max_steps: maxSteps, deadline_seconds: deadline, max_tool_retries: retries });
    if (run) setSelectedId(run.id);
  };

  const stats = [
    ["REGISTERED TOOLS", String(toolCount).padStart(2, "0"), "One file per tool, schemas from the API", ShieldCheck],
    ["COMPLETED RUNS", String(succeeded).padStart(2, "0"), "In the latest 50 tenant runs", Send],
    ["LAST LOOP TURNS", String(selected?.steps.length ?? 0).padStart(2, "0"), selected ? countTools(selected).executed + " executed, " + countTools(selected).rejected + " rejected" : "No run yet", Play],
  ] as const;

  return <section className="fade-in">
    <div className="page-title"><div><span className="eyebrow">PROJECT 05 / TOOL USE</span><h1>Watch one bounded loop decide.</h1>
      <p>Send a goal. Watch the planner think, propose a typed call, face the gate, and read the observation it gets back.</p></div>
      <span className="chapter-tag"><Play size={14} /> Chapter 05</span></div>
    <div className="stat-grid">{stats.map(([label, value, caption, Icon]) => {
      const MetricIcon = Icon;
      return <article className="stat-card" key={label}><span>{label}<MetricIcon size={16} /></span><strong>{value}</strong><small>{caption}</small></article>;
    })}</div>
    <div className="lab-grid">
      <form className="card configuration" onSubmit={(event) => { void send(event); }}>
        <div className="card-heading"><div><span className="eyebrow">01 / GOAL AND LIMITS</span><h2>Start a run</h2></div><Send size={20} className="teal" /></div>
        <label className="purpose-label">Goal<textarea aria-label="Goal" rows={3} maxLength={500} value={goal} onChange={(event) => setGoal(event.target.value)} /></label>
        <div className="planner-strip" role="radiogroup" aria-label="Choose a planner">{planners.map((item) =>
          <button type="button" key={item.name} role="radio" aria-checked={planner === item.name} disabled={!item.configured}
            className={`provider-card ${planner === item.name ? "active" : ""}`} onClick={() => setPlanner(item.name)}>
            <strong>{item.name === "fixture" ? "Fixture planner" : "Azure OpenAI"}</strong>
            <small>{item.configured ? (item.model ?? "configured") : "not configured in this deployment"}</small>
          </button>)}</div>
        <div className="form-grid">
          <label>Injected scenario<select aria-label="Injected scenario" value={scenario} onChange={(event) => setScenario(event.target.value as Scenario)}>
            {scenarios.map((item) => <option key={item} value={item}>{item}</option>)}</select></label>
          <label>Step budget<input aria-label="Step budget" type="number" min={1} max={8} value={maxSteps} onChange={(event) => setMaxSteps(Number(event.target.value))} /></label>
          <label>Deadline (seconds)<input aria-label="Deadline (seconds)" type="number" min={0.5} max={30} step={0.5} value={deadline} onChange={(event) => setDeadline(Number(event.target.value))} /></label>
          <label>Read-only retries<input aria-label="Read-only retries" type="number" min={0} max={2} value={retries} onChange={(event) => setRetries(Number(event.target.value))} /></label>
        </div>
        <label className="purpose-label">Purpose<input value={purpose} minLength={5} maxLength={200} onChange={(event) => setPurpose(event.target.value)} /></label>
        <p className="muted small">{scenarioHelp[scenario]}</p>
        <div className="boundary-note"><ShieldCheck size={15} /><p>The tenant comes from your key. Tool output is untrusted data, and goals are stored only in this lab's database.</p></div>
        <button className="primary send-button" disabled={busy || goal.trim().length < 5}><Play size={13} /> {busy ? "Running..." : "Run the loop"}</button>
      </form>
      <div className="lab-stage">
        <ReActLoop phase={current?.phase ?? null} verdict={currentVerdict} label={current ? `Replay: ${phaseLabel(current.phase)}` : undefined} />
        {selected && <div className="replay-bar">
          <button className="secondary" onClick={() => setCursor(0)} disabled={timeline.length === 0}><RotateCcw size={14} /> Replay loop</button>
          <span className="muted small">{cursor === null ? "Replay finished" : `Replaying ${cursor + 1} of ${timeline.length} phases`}</span>
        </div>}
        {selected ? <RunPanel run={selected} cursorStep={current?.stepIndex ?? null} /> :
          <article className="card evidence-panel"><div className="empty"><ShieldCheck size={40} strokeWidth={1.2} /><h3>No run yet.</h3>
            <p>Run the loop to see its steps, typed proposals, gate verdicts and observations.</p></div></article>}
      </div>
    </div>
  </section>;
}
