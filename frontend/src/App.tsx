import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import {
  Activity, ArrowDown, ArrowRight, BookOpen, Braces, ChevronRight, CircleHelp, Code2, ExternalLink,
  Info, Layers, ListTree, LogOut, ShieldCheck, Wrench, X,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import Knowledge from "./Knowledge";
import Quiz from "./Quiz";
import BookLink from "./BookLink";
import { QrCode } from "lucide-react";
import ReActLab from "./ReActLab";
import type { RunRequestBody } from "./ReActLab";
import Tools from "./Tools";
import { RunPanel, StatusBadge } from "./Trace";
import { formatLatency, statusLabel } from "./logic";
import type { ApiOperation, AuditEvent, PlannerInfo, Run, Session, TaxonomyEntry, ToolDescriptor } from "./types";

const knowledgePages = ["About this Project", "From the Book", "Code Explained", "Tools & Frameworks", "Term Glossary", "API Explorer"];
const workspacePages = ["ReAct Lab", "Tool Registry", "Run History"];

export default function App() {
  const [page, setPage] = useState("ReAct Lab");
  const [key, setKey] = useState("");
  const [keyDraft, setKeyDraft] = useState("");
  const [session, setSession] = useState<Session | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [planners, setPlanners] = useState<PlannerInfo[]>([]);
  const [tools, setTools] = useState<ToolDescriptor[]>([]);
  const [taxonomy, setTaxonomy] = useState<TaxonomyEntry[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [historyId, setHistoryId] = useState("");
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const [module, setModule] = useState("contracts");
  const [source, setSource] = useState("");
  const [operations, setOperations] = useState<ApiOperation[]>([]);
  const [swagger, setSwagger] = useState(false);

  const api = useCallback(async <T,>(path: string, init?: RequestInit): Promise<T> => {
    const response = await fetch(path, {
      ...init,
      headers: { "Content-Type": "application/json", "X-API-Key": key, ...init?.headers },
    });
    const data = await response.json();
    if (!response.ok) throw new Error(`${data.error?.code || response.status}: ${data.error?.message || "Request failed"}`);
    return data;
  }, [key]);

  useEffect(() => {
    if (!session) return;
    let disposed = false;
    void Promise.all([api<PlannerInfo[]>("/api/v1/planners"), api<ToolDescriptor[]>("/api/v1/tools"),
      api<TaxonomyEntry[]>("/api/v1/taxonomy"), api<Run[]>("/api/v1/runs")]).then(([plannerList, toolList, taxonomyList, history]) => {
      if (disposed) return;
      setPlanners(plannerList); setTools(toolList); setTaxonomy(taxonomyList); setRuns(history);
    }).catch((failure: unknown) => {
      if (!disposed) setError(failure instanceof Error ? failure.message : "Loading failed");
    });
    return () => { disposed = true; };
  }, [api, session]);

  useEffect(() => {
    if (page !== "Code Explained" || !session) return;
    let disposed = false;
    setSource("");
    api<{ source: string }>(`/api/v1/code/${module}`).then((result) => {
      if (!disposed) setSource(result.source);
    }).catch((failure: unknown) => {
      if (!disposed) setError(failure instanceof Error ? failure.message : "Source loading failed");
    });
    return () => { disposed = true; };
  }, [api, module, page, session]);

  useEffect(() => {
    if (page !== "API Explorer") return;
    let disposed = false;
    api<{ paths: Record<string, Record<string, { summary?: string }>> }>("/openapi.json").then((schema) => {
      if (!disposed) setOperations(Object.entries(schema.paths).flatMap(([path, methods]) =>
        Object.entries(methods).filter(([method]) => ["get", "post"].includes(method))
          .map(([method, operation]) => ({ path, method, summary: operation.summary || path }))));
    }).catch((failure: unknown) => {
      if (!disposed) setError(failure instanceof Error ? failure.message : "OpenAPI loading failed");
    });
    return () => { disposed = true; };
  }, [api, page]);

  const shownRunId = historyId || runs[0]?.id || "";

  useEffect(() => {
    if (!shownRunId || !session) { setAudit([]); return; }
    let disposed = false;
    api<AuditEvent[]>(`/api/v1/runs/${shownRunId}/audit`).then((events) => {
      if (!disposed) setAudit(events);
    }).catch(() => { if (!disposed) setAudit([]); });
    return () => { disposed = true; };
  }, [api, shownRunId, session]);

  const connect = async (event: FormEvent) => {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const response = await fetch("/api/v1/session", { headers: { "X-API-Key": keyDraft } });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error?.message || "Connection failed");
      setKey(keyDraft); setKeyDraft(""); setSession(result);
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Connection failed"); }
    finally { setBusy(false); }
  };

  const submit = async (body: RunRequestBody): Promise<Run | undefined> => {
    if (!session) return undefined;
    setBusy(true); setError("");
    try {
      const run = await api<Run>("/api/v1/runs", {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({ tenant_id: session.tenant_id, caller_id: session.caller_id, ...body }),
      });
      setRuns((previous) => [run, ...previous.filter((item) => item.id !== run.id)]);
      return run;
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Run failed");
      return undefined;
    } finally { setBusy(false); }
  };

  const selectedHistory = runs.find((item) => item.id === historyId) ?? runs[0];
  const nav = (label: string, Icon: LucideIcon, sub = false) => <button key={label}
    className={`nav-item ${page === label ? "active" : ""} ${sub ? "sub" : ""}`}
    aria-current={page === label ? "page" : undefined} onClick={() => setPage(label)}>
    <Icon size={17} /><span>{label}</span>{page === label && <span className="nav-indicator" />}</button>;

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-icon"><Layers size={23} /></div><div>AGENT<span>ENGINEERING LABS</span></div></div>
      <div className="project-switch"><span className="project-icon">05</span><div>Typed ReAct Runtime<small>Volume 05 / Project 05</small></div><ChevronRight size={15} /></div>
      <nav aria-label="Main navigation">
        <span className="nav-label">WORKSPACE</span>
        {workspacePages.map((label, index) => nav(label, [Activity, QrCode, Wrench, ListTree][index]))}
        <span className="nav-label knowledge-label"><BookOpen size={13} /> KNOWLEDGE BASE</span>
        {knowledgePages.map((label, index) => nav(label, [Info, QrCode, Code2, Layers, BookOpen, Braces][index], true))}
      </nav>
      <div className="sidebar-bottom">
        {nav("Check My Understanding", CircleHelp)}
        <div className="environment"><span className={`connection-dot ${session ? "online" : ""}`} />
          <div>{session ? "Connected workspace" : "Workspace disconnected"}<small>{session ? session.tenant_id : "Connect with your API key"}</small></div>
          {session && <button className="icon-button" aria-label="Disconnect" onClick={() => {
            setKey(""); setSession(null); setPlanners([]); setTools([]); setTaxonomy([]); setRuns([]); setSource(""); setHistoryId("");
          }}><LogOut size={15} /></button>}</div>
      </div>
    </aside>
    <div className="main-shell">
      <header className="topbar"><div>Projects <ChevronRight size={13} /> <span>P05</span><ChevronRight size={13} /><strong>{page}</strong></div>
        <span className="top-label"><ShieldCheck size={14} /> Deny by default</span></header>
      <main>
        {error && <div className="error-banner" role="alert">{error}<button aria-label="Dismiss error" onClick={() => setError("")}><X size={16} /></button></div>}
        {!session && <form className="connection-card card" onSubmit={(event) => { void connect(event); }}>
          <div><strong>Connect to your learning workspace</strong><p>Use P05_API_KEY from your local .env. The key stays in memory and is cleared on refresh.</p></div>
          <label className="sr-only" htmlFor="api-key">API key</label>
          <input id="api-key" type="password" autoComplete="off" placeholder="Enter your API key" value={keyDraft} onChange={(event) => setKeyDraft(event.target.value)} required />
          <button className="primary" disabled={busy}>{busy ? "Connecting..." : "Connect"}</button>
        </form>}

        {page === "ReAct Lab" && <ReActLab planners={planners} runs={runs} busy={busy || !session} toolCount={tools.length} submit={submit} />}

        {page === "Tool Registry" && <Tools tools={tools} />}

        {page === "Run History" && <section className="fade-in">
          <div className="section-heading"><span className="eyebrow">OBSERVE / VERIFY / AUDIT</span><h1>Run History</h1>
            <p>Latest 50 runs in your tenant. Select a row to inspect its trace and audit trail.</p></div>
          <div className="history-layout">
            <div className="card history-table">{runs.length === 0 ? <div className="empty"><Activity /><h3>No runs yet</h3><p>Run the loop in ReAct Lab.</p></div> :
              <table><thead><tr><th>Run</th><th>Planner</th><th>Turns</th><th>Status</th></tr></thead><tbody>{runs.map((item) => <tr key={item.id}>
                <td><button className="text-button" onClick={() => setHistoryId(item.id)}>{item.id.slice(0, 8)}</button><small>{new Date(item.created_at).toLocaleTimeString()}</small></td>
                <td>{item.planner}<small>{item.error ? item.error.code : `${formatLatency(item.latency_ms)}`}</small></td>
                <td>{item.steps.length}<small>{item.rejected_calls} rejected</small></td><td><StatusBadge status={item.status} /></td>
              </tr>)}</tbody></table>}</div>
            <div className="history-detail">
              {selectedHistory && <>
                <RunPanel run={selectedHistory} cursorStep={null} />
                <article className="card audit-card"><h2>Audit trail</h2>
                  {audit.length === 0 ? <p className="muted small">No audit events for this run.</p> :
                    <ol className="audit-list">{audit.map((event) => <li key={`${event.run_id}-${event.sequence}`}>
                      <code>{event.action}</code><span>{event.resource}</span><small>{event.outcome} · {statusLabel(event.outcome.split(":")[0])}</small>
                    </li>)}</ol>}
                </article>
              </>}
            </div>
          </div>
        </section>}

        {page === "API Explorer" && <section className="fade-in">
          <div className="page-title"><div><span className="eyebrow">VERSIONED CONTRACTS / OPENAPI 3.1</span><h1>API Explorer</h1><p>Every endpoint below is loaded from the running backend's OpenAPI schema.</p></div>
            <a className="secondary" href="/docs" target="_blank" rel="noreferrer">Open Swagger <ExternalLink size={14} /></a></div>
          <div className="notice">Send X-API-Key on protected routes. POST /api/v1/runs also requires Idempotency-Key. Tenant and caller must match the credential. Swagger authorization is separate and is not persisted.</div>
          <div className="api-list">{operations.map((operation) => <article className="card api-row" key={`${operation.method}${operation.path}`}>
            <span className={`http-method ${operation.method}`}>{operation.method.toUpperCase()}</span><div><code>{operation.path}</code><p>{operation.summary}</p></div><Braces size={18} className="muted" />
          </article>)}</div>
          <button className="primary" onClick={() => setSwagger(!swagger)}>{swagger ? "Hide" : "Show"} interactive Swagger <ArrowDown size={15} /></button>
          {swagger && <iframe className="swagger-frame" title="Interactive Swagger API documentation" src="/docs" />}
          <div className="knowledge-grid api-examples">
            <article className="card"><h2>Error taxonomy</h2>
              <table className="taxonomy"><thead><tr><th>Category</th><th>Retry</th><th>Meaning</th></tr></thead><tbody>{taxonomy.map((entry) =>
                <tr key={entry.category}><td><code>{entry.category}</code></td><td>{entry.retryable ? "yes" : "no"}</td><td>{entry.meaning}</td></tr>)}</tbody></table></article>
            <article className="card"><h2>Start a run</h2><pre>{JSON.stringify({
              tenant_id: session?.tenant_id || "learning-lab", caller_id: session?.caller_id || "local-engineer",
              purpose: "Check refund eligibility for one order", goal: "Is ORD-1001 eligible for a refund?",
              planner: "fixture", scenario: "none", max_steps: 8, deadline_seconds: 10, max_tool_retries: 1,
            }, null, 2)}</pre><p className="muted small">Ask for an order status. <ArrowRight size={12} /> Read the run back with GET /api/v1/runs/{"{run_id}"}.</p></article>
          </div>
        </section>}

        {knowledgePages.filter((label) => label !== "API Explorer" && label !== "From the Book").includes(page) &&
          <Knowledge page={page} module={module} setModule={setModule} source={source} />}
        {page === "From the Book" && <BookLink />}
        {page === "Check My Understanding" && <Quiz />}
        <footer><span>P05 / Typed ReAct Tool Runtime</span><span>Learning project. Fixture planner by default. No production certification.</span></footer>
      </main>
    </div>
  </div>;
}
