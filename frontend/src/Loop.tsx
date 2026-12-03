import { LOOP_PHASES, phaseLabel } from "./logic";
import type { LoopPhase } from "./logic";

const NODE_POSITIONS: Record<LoopPhase, { x: number; y: number; caption: string }> = {
  thought: { x: 200, y: 48, caption: "Planner writes a short rationale" },
  call: { x: 312, y: 160, caption: "One typed proposal, nothing runs yet" },
  validation: { x: 200, y: 272, caption: "Policy gate checks scope, identity, schema" },
  observation: { x: 88, y: 160, caption: "Validated result or typed error returns" },
};

const CYCLE = "M200 48 A112 112 0 0 1 312 160 A112 112 0 0 1 200 272 A112 112 0 0 1 88 160 A112 112 0 0 1 200 48";

/** An animated observe-decide-act loop. Rotation is CSS only and is disabled by prefers-reduced-motion. */
export function ReActLoop({ phase, verdict, label }: { phase: LoopPhase | null; verdict?: "accepted" | "rejected" | null; label?: string }) {
  const activeLabel = phase ? phaseLabel(phase) : "Idle";
  return (
    <figure className="react-loop card" aria-label={label ?? "ReAct loop: thought, typed tool call, validation, observation"}>
      <svg viewBox="0 0 400 320" role="img" aria-labelledby="react-loop-title" className="loop-svg">
        <title id="react-loop-title">Thought to typed tool call to validation to observation, then back to thought</title>
        <path className="loop-track" d={CYCLE} />
        <g className="loop-rotor" aria-hidden="true">
          <circle cx={200} cy={48} r={6} className="loop-dot" />
          <circle cx={200} cy={48} r={14} className="loop-halo" />
        </g>
        {LOOP_PHASES.map((node) => {
          const { x, y } = NODE_POSITIONS[node];
          const isActive = phase === node;
          const rejected = node === "validation" && isActive && verdict === "rejected";
          return (
            <g key={node} className={`loop-node node-${node} ${isActive ? "active" : ""} ${rejected ? "rejected" : ""}`}
              data-phase={node} data-active={isActive ? "true" : "false"}>
              <rect x={x - 62} y={y - 20} width={124} height={40} rx={10} />
              <text x={x} y={y + 5} textAnchor="middle">{phaseLabel(node)}</text>
            </g>
          );
        })}
      </svg>
      <figcaption>
        <strong className="loop-status" aria-live="polite">{activeLabel}</strong>
        <span>{phase ? NODE_POSITIONS[phase].caption : "Replay a run or send a goal to watch the loop."}</span>
        {isRejectedAtGate(phase, verdict) && <span className="loop-rejected">Rejected at the gate: the tool did not run.</span>}
      </figcaption>
    </figure>
  );
}

function isRejectedAtGate(phase: LoopPhase | null, verdict?: string | null): boolean {
  return phase === "validation" && verdict === "rejected";
}

/** Inline infographic: a proposal passes authentication and the policy gate before any tool runs. */
export function PolicyGate() {
  const nodes = ["Credential", "Tenant from key", "Policy gate", "Tool runs", "Untrusted result"];
  return (
    <figure className="policy-gate card" aria-label="Credential and policy gate before tool execution">
      <svg viewBox="0 0 760 130" role="img" aria-labelledby="policy-gate-title">
        <title id="policy-gate-title">A proposal is checked by the gate; only validated, scoped calls reach a tool</title>
        <path className="flow-track" d="M70 60 H690" />
        <path className="flow-pulse" d="M70 60 H690" />
        {nodes.map((label, index) => {
          const x = 70 + index * 155;
          return <g key={label}>
            <rect x={x - 62} y={38} width={124} height={44} rx={10} className={index === 2 ? "node-gate" : "node-step"} />
            <text x={x} y={65} textAnchor="middle" className="svg-label">{label}</text>
          </g>;
        })}
      </svg>
      <figcaption>Denials stop at the gate. Tool output returns as data, never as a command.</figcaption>
    </figure>
  );
}
