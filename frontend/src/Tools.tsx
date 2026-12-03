import { Lock, ShieldCheck, Unlock } from "lucide-react";
import { scopeLabel } from "./format";
import type { ToolDescriptor } from "./types";

export function SchemaFields({ schema, label }: { schema: ToolDescriptor["input_schema"]; label: string }) {
  const required = new Set(schema.required ?? []);
  const entries = Object.entries(schema.properties ?? {});
  return <table className="schema-table" aria-label={label}>
    <thead><tr><th>Field</th><th>Type</th><th>Rule</th></tr></thead>
    <tbody>{entries.map(([name, field]) => <tr key={name}>
      <td><code>{name}</code>{required.has(name) && <small> required</small>}</td>
      <td>{field.enum ? field.enum.map((value) => `"${value}"`).join(" | ") : field.type ?? "any"}</td>
      <td>{field.pattern ? <code>{field.pattern}</code> : field.minimum !== undefined || field.maximum !== undefined
        ? `${field.minimum ?? "-"} to ${field.maximum ?? "-"}` : field.description ?? "-"}</td>
    </tr>)}</tbody>
  </table>;
}

export default function Tools({ tools }: { tools: ToolDescriptor[] }) {
  return <section className="fade-in">
    <div className="section-heading"><span className="eyebrow">TYPED REGISTRY / DENY BY DEFAULT</span>
      <h1>Tool Registry</h1><p>Each tool is one file with a Pydantic input and output schema. The schemas below come from the live API.</p></div>
    <div className="notice"><ShieldCheck size={15} /> A name that is not in this registry is refused. Scopes decide which tools this credential may run.</div>
    <div className="tool-grid">{tools.map((tool) => <article className="card tool-registry-card" key={tool.name}>
      <div className="card-heading"><div><span className="eyebrow">v{tool.version} · READ-ONLY</span><h2><code>{tool.name}</code></h2></div>
        {tool.allowed_for_caller ? <span className="tag allowed"><Unlock size={13} /> allowed</span> : <span className="tag denied"><Lock size={13} /> not granted</span>}</div>
      <p>{tool.description}</p>
      <div className="chip-row"><span className="chip">scope {scopeLabel(tool.required_scope)}</span>
        <span className="chip">timeout {tool.timeout_seconds}s</span>
        <span className="chip">{tool.side_effects ? "side effects" : "no side effects"}</span>
        <span className="chip">{tool.idempotent ? "retry-safe" : "not retry-safe"}</span></div>
      <h3 className="panel-subheading">Input schema</h3>
      <SchemaFields schema={tool.input_schema} label={`${tool.name} input schema`} />
      <h3 className="panel-subheading">Output fields</h3>
      <p className="muted small">{Object.keys(tool.output_schema.properties ?? {}).join(", ")}</p>
    </article>)}</div>
  </section>;
}
