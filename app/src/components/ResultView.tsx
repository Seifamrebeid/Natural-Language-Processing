// One question's result as a card with tabs: the first tab is given by the
// view (the answer for applicants, the draft and decision for staff); the
// others show what the assignment asks the UI to make visible: sources,
// evaluation, refinements and retries, and the route trace.

import { useState, type ReactNode } from "react";
import { NODE_LABELS, PROVIDER_LABELS, REASON_LABELS, ROUTE_LABELS, STATUS_LABELS, label } from "../labels";
import type { GraphResult } from "../types";
import { TabPanel, Tabs } from "./Tabs";

const IN_PROGRESS = new Set(["running", "awaiting_review", "awaiting_applicant"]);

const seconds = (ms: number) => `${(ms / 1000).toFixed(1)} s`;
const totalMs = (result: GraphResult) => result.history.reduce((sum, step) => sum + step.duration_ms, 0);

// `text` replaces the English label, for the Arabic chat.
export function StatusBadge({ status, text }: { status: GraphResult["status"]; text?: string }) {
  return (
    <span className={`badge badge-${status}`}>
      {IN_PROGRESS.has(status) && <span className="pulse" aria-hidden="true" />}
      {text ?? STATUS_LABELS[status] ?? status}
    </span>
  );
}

interface ResultCardProps {
  result: GraphResult;
  firstTab: { label: string; content: ReactNode };
  className?: string;
}

export function ResultCard({ result, firstTab, className = "" }: ResultCardProps) {
  const [tab, setTab] = useState("main");
  const prefix = `r-${result.thread_id}`;
  const items = [
    { id: "main", label: firstTab.label },
    { id: "sources", label: "Sources", count: result.sources.length },
    { id: "evaluation", label: "Evaluation" },
    { id: "retries", label: "Self-correction", count: result.retry_count },
    { id: "trace", label: "Route trace" },
  ];

  return (
    <article className={`card result ${className}`}>
      <header className="result-head">
        <div className="result-title">
          <p className="question">{result.question}</p>
          <div className="meta">
            <span className={`tag tag-route-${result.route ?? "none"}`}>{label(ROUTE_LABELS, result.route)}</span>
            {result.complexity && <span className="tag">{result.complexity.replaceAll("_", "-")}</span>}
            {result.review.reason && <span className="tag tag-warn">{label(REASON_LABELS, result.review.reason)}</span>}
            {result.provider && <span className="tag tag-subtle">{label(PROVIDER_LABELS, result.provider)}</span>}
            {result.history.length > 0 && <span className="tag tag-subtle">{seconds(totalMs(result))}</span>}
          </div>
        </div>
        <StatusBadge status={result.status} />
      </header>

      {result.error && <p className="alert alert-error">{result.error}</p>}

      <Tabs items={items} active={tab} onChange={setTab} idPrefix={prefix} />
      <TabPanel key={tab} idPrefix={prefix} id={tab}>
        {tab === "main" && firstTab.content}
        {tab === "sources" && <SourcesPanel result={result} />}
        {tab === "evaluation" && <EvaluationPanel result={result} />}
        {tab === "retries" && <RetriesPanel result={result} />}
        {tab === "trace" && <TracePanel result={result} />}
      </TabPanel>
    </article>
  );
}

// The detail tabs on their own, closed until one is chosen; clicking the open
// tab closes it again. Used under each chat reply.
export function DetailTabs({ result, idPrefix }: { result: GraphResult; idPrefix: string }) {
  const [tab, setTab] = useState<string | null>(null);
  // Only the tabs that have something to show; the route trace always does.
  const items = [
    ...(result.sources.length ? [{ id: "sources", label: "Sources", count: result.sources.length }] : []),
    ...(result.evaluation ? [{ id: "evaluation", label: "Evaluation" }] : []),
    ...(result.retry_count ? [{ id: "retries", label: "Self-correction", count: result.retry_count }] : []),
    { id: "trace", label: "Route trace" },
  ];
  return (
    <div className={tab ? "detail-tabs open" : "detail-tabs"}>
      <Tabs
        items={items}
        active={tab ?? ""}
        onChange={(id) => setTab((current) => (current === id ? null : id))}
        idPrefix={idPrefix}
      />
      {tab && (
        <TabPanel key={tab} idPrefix={idPrefix} id={tab}>
          {tab === "sources" && <SourcesPanel result={result} />}
          {tab === "evaluation" && <EvaluationPanel result={result} />}
          {tab === "retries" && <RetriesPanel result={result} />}
          {tab === "trace" && <TracePanel result={result} />}
        </TabPanel>
      )}
    </div>
  );
}

export function Warnings({ result }: { result: GraphResult }) {
  if (result.warnings.length === 0) return null;
  return (
    <ul className="warnings">
      {result.warnings.map((warning) => (
        <li key={warning}>{warning}</li>
      ))}
    </ul>
  );
}

export function ReviewSummary({ result }: { result: GraphResult }) {
  const { review } = result;
  if (review.status === "not_required" || review.status === "pending") return null;
  return (
    <p className="review-summary">
      Reviewed by staff: <strong>{review.status.replaceAll("_", " ")}</strong>
      {review.decision?.note && <> · note: “{review.decision.note}”</>}
    </p>
  );
}

function SourcesPanel({ result }: { result: GraphResult }) {
  if (result.sources.length === 0) {
    return <p className="empty">No knowledge-base sources were used for this reply.</p>;
  }
  return (
    <ol className="sources">
      {result.sources.map((source, index) => (
        <li key={`${source.doc_id}|${source.section}`} className="source" style={{ animationDelay: `${index * 60}ms` }}>
          <span className="source-num">{index + 1}</span>
          <div>
            <strong>{source.title}</strong>
            <div>{source.section.split(" > ").at(-1)}</div>
            <div className="muted">
              {source.source_pages} · {source.version} · <code>{source.doc_id}</code>
            </div>
          </div>
          {source.needs_confirmation && <span className="tag tag-warn">needs confirmation</span>}
        </li>
      ))}
    </ol>
  );
}

function EvaluationPanel({ result }: { result: GraphResult }) {
  const evaluation = result.evaluation;
  if (!evaluation) {
    return (
      <p className="empty">
        Not evaluated: no knowledge-base answer was drafted (a conversation, an out-of-scope question, or a question
        sent straight to staff).
      </p>
    );
  }
  const percent = Math.round(evaluation.score * 100);
  return (
    <div className="evaluation">
      <div className="score">
        <div className="score-head">
          <span>Quality score</span>
          <strong>{evaluation.score.toFixed(2)}</strong>
        </div>
        <div className="meter" role="meter" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
          <div className={`meter-fill ${evaluation.passed ? "ok" : "bad"}`} style={{ width: `${percent}%` }} />
        </div>
      </div>
      <div className="checks">
        <Check ok={evaluation.passed} text={evaluation.passed ? "Passed" : "Did not pass"} />
        <Check ok={evaluation.grounded} text={evaluation.grounded ? "Grounded in sources" : "Not grounded"} />
        <Check
          ok={evaluation.retrieval_relevant}
          text={evaluation.retrieval_relevant ? "Relevant documents" : "Documents not relevant"}
        />
      </div>
      <p className="muted">{evaluation.reason}</p>
    </div>
  );
}

function Check({ ok, text }: { ok: boolean; text: string }) {
  return (
    <span className={`check ${ok ? "ok" : "bad"}`}>
      <span aria-hidden="true">{ok ? "✓" : "✕"}</span> {text}
    </span>
  );
}

function RetriesPanel({ result }: { result: GraphResult }) {
  if (result.refined_queries.length === 0) {
    return <p className="empty">No retries were needed: the first search was used.</p>;
  }
  return (
    <ol className="timeline">
      <li>
        <span className="dot" />
        <div>
          <strong>First search</strong>
          <div className="muted">The question as asked</div>
        </div>
      </li>
      {result.refined_queries.map((query, index) => (
        <li key={index} style={{ animationDelay: `${(index + 1) * 80}ms` }}>
          <span className="dot dot-accent" />
          <div>
            <strong>Retry {index + 1}</strong>
            <div>Searched again for “{query}”</div>
          </div>
        </li>
      ))}
    </ol>
  );
}

function TracePanel({ result }: { result: GraphResult }) {
  const longest = Math.max(1, ...result.history.map((step) => step.duration_ms));
  return (
    <>
      <ol className="timeline trace">
        {result.history.map((step, index) => (
          <li key={index} style={{ animationDelay: `${index * 50}ms` }}>
            <span className="dot" />
            <div className="trace-body">
              <div className="trace-head">
                <strong>{label(NODE_LABELS, step.node)}</strong>
                <span className="muted">{seconds(step.duration_ms)}</span>
              </div>
              <div className="muted">{step.summary}</div>
              <div className="bar">
                <div className="bar-fill" style={{ width: `${(step.duration_ms / longest) * 100}%` }} />
              </div>
            </div>
          </li>
        ))}
      </ol>
      <p className="muted">
        {result.history.length} steps · total {seconds(totalMs(result))}
      </p>
    </>
  );
}
