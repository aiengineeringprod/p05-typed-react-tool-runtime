import { ArrowRight, BookOpen, Code2, Layers, ShieldCheck, Timer } from "lucide-react";
import { glossary, tools } from "./knowledge-data";
import { PolicyGate, ReActLoop } from "./Loop";

export const sourceModules = [
  "contracts", "policy", "runtime", "telemetry", "store", "main",
  "tools_base", "tools_registry", "tool_order_status", "tool_customer_tier", "tool_policy_lookup", "tool_calculate_refund",
  "planner_base", "planner_fixture", "planner_azure",
] as const;

const moduleCaptions: Record<string, string> = {
  contracts: "Versioned Pydantic contracts: strict requests, bounded budgets, steps, audit events and the error taxonomy.",
  policy: "The enforcement point: deny unknown tools, check scopes, refuse identity fields, validate arguments.",
  runtime: "The ReAct loop as a LangGraph state machine: think, validate, act, record, with explicit terminal states.",
  telemetry: "Spans for each loop phase without goal text or arguments, and counters for outcomes and rejections.",
  store: "Run records, tenant-scoped idempotency, audit rows and reconciliation of interrupted runs.",
  main: "FastAPI routes, authentication, the idempotent run endpoint, the audit endpoint and the allowlisted source reader.",
  tools_base: "The Tool contract: name, scope, schemas, timeout, side-effect flag and the handler signature.",
  tools_registry: "A deny-by-default registry that refuses duplicate names and returns nothing for unknown ones.",
  tool_order_status: "One read-only tool: tenant-scoped order lookup. Contact details are never returned.",
  tool_customer_tier: "One read-only tool: loyalty tier and country code only, never the name.",
  tool_policy_lookup: "One read-only tool: controlled policy clauses, labelled untrusted where the source is untrusted.",
  tool_calculate_refund: "One pure tool: refund eligibility with inclusive window boundaries.",
  planner_base: "The planner protocol and the strict decision schema every planner must satisfy.",
  planner_fixture: "Deterministic scripted planner with scenarios that inject one misbehaviour each.",
  planner_azure: "Azure OpenAI through LangChain, JSON decisions parsed strictly, SDK retries disabled.",
};

export function Architecture() {
  return <div className="architecture" aria-label="Goal flows through the policy gate, a typed tool, and a recorded observation">
    {[["01", "Goal", "Bounded by budgets"], ["02", "Propose", "One typed call"], ["03", "Gate", "Scope + schema"], ["04", "Observe", "Untrusted data"]].map(
      ([number, title, caption], index) => <div className="arch-pair" key={number}>
        <div className={`arch-node node-${index}`}><span>{number}</span><strong>{title}</strong><small>{caption}</small></div>
        {index < 3 && <ArrowRight className="flow-arrow" size={18} />}
      </div>)}
  </div>;
}

export function ToolsFrameworks() {
  return <div className="tools-grid">{tools.map(([name, description, tag]) =>
    <article className="card tool-card" key={name}><span className="tag">{tag}</span><Layers size={24} className="teal" />
      <h2>{name}</h2><p>{description}</p></article>)}</div>;
}

export default function Knowledge({ page, module, setModule, source }: {
  page: string; module: string; setModule: (module: string) => void; source: string;
}) {
  return <section className="fade-in">
    <div className="section-heading"><span className="eyebrow">KNOWLEDGE BASE / P05</span>
      <h1>{page}</h1><p>Give a model tools, and keep every tool call inside a typed, bounded and audited loop.</p></div>
    {page === "About this Project" && <>
      <article className="hero knowledge-hero"><div><span className="pill">TOOL USE / CHAPTER 05</span>
        <h2>Observe. Decide.<br />Validate. Act.</h2>
        <p>A goal enters a bounded loop. The planner proposes one typed tool call at a time. A policy gate validates it before anything runs, and every observation goes back in as untrusted data.</p></div>
        <ShieldCheck size={100} strokeWidth={1} /></article>
      <div className="knowledge-grid two-up">
        <ReActLoop phase={null} label="Animated ReAct loop: thought, typed tool call, validation, observation" />
        <article className="card"><Timer className="teal" /><h2>What bounds the loop</h2>
          <p>Up to eight turns, a run deadline, per-tool timeouts and at most two retries for read-only tools. A side-effecting call that times out is reported as unknown and never repeated.</p>
          <h2>Where trust sits</h2><p>The tenant comes from the credential. The model can propose arguments, never identity. Tool output is data, even when it contains instructions.</p></article>
      </div>
      <PolicyGate />
      <div className="knowledge-grid">
        <article className="card"><BookOpen className="teal" /><h2>Typed, not trusted</h2>
          <p>Every proposal is parsed into a schema with extra fields forbidden. A failed check becomes an observation so the planner can recover, and it still spends a turn.</p></article>
        <article className="card"><ShieldCheck className="teal" /><h2>Deny by default</h2>
          <p>Unknown tool names, missing scopes and identity fields are refused before validation. Nothing is discovered at run time.</p></article>
        <article className="card"><Layers className="teal" /><h2>Evidence, not assertions</h2>
          <p>Each run stores its steps, validation verdicts, attempts, latencies and an audit trail. The UI shows the same data the API returns.</p></article>
        <article className="card"><Code2 className="teal" /><h2>Honest limits</h2>
          <p>The default planner is scripted, so it proves the runtime's behaviour and not model quality. Live Azure was not verified in this build.</p></article>
      </div></>}
    {page === "Term Glossary" && <div className="glossary-grid">{glossary.map(([term, definition], index) =>
      <article className="card" key={term}><span className="term-number">{String(index + 1).padStart(2, "0")}</span>
        <h2>{term}</h2><p>{definition}</p></article>)}</div>}
    {page === "Tools & Frameworks" && <ToolsFrameworks />}
    {page === "Code Explained" && <>
      <div className="card code-intro"><Code2 className="teal" /><div><h2>Read the code that is actually running</h2>
        <p>These are allowlisted backend modules, read from the API. Configuration, keys and environment files are never exposed.</p></div></div>
      <div className="tabs">{sourceModules.map((name) =>
        <button key={name} className={module === name ? "selected" : ""} onClick={() => setModule(name)}>{name}.py</button>)}</div>
      <div className="code-caption">{moduleCaptions[module]}</div>
      <pre className="source-code"><code>{source || "Connect to the API to load source."}</code></pre>
    </>}
  </section>;
}
