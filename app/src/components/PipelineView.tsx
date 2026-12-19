// The "Pipeline" tab: a flowchart of the LangGraph workflow with a short
// explanation. Pick a path to light it up and read a script for it. The chart
// is drawn by hand as SVG (no library) and follows src/edges/conditions.py and
// DOCS/architecture/ARCHITECTURE.md; it shows no live data.

import { useState, type ReactNode } from "react";

type ModeId = "all" | "search" | "retry" | "limit" | "human" | "chat" | "scope";

const MODE_ORDER: ModeId[] = ["all", "search", "retry", "limit", "human", "chat", "scope"];

// Which paths each element belongs to. "all" lights everything.
const A: ModeId[] = ["search", "retry", "limit", "human", "chat", "scope"];
const SEARCH: ModeId[] = ["search", "retry", "limit"];

interface Mode {
  label: string;
  title: string;
  question?: string;
  steps: ReactNode[];
  result: string;
}

const MODES: Record<ModeId, Mode> = {
  all: {
    label: "Everything",
    title: "The whole graph",
    steps: [
      <>Every question starts at <b>validate</b>, then <b>classify</b> picks one of four routes.</>,
      <>Only admissions questions are searched. Chat and out-of-scope questions skip retrieval.</>,
      <>A failed answer can be retried, at most twice. After that, or for risky cases, a person decides.</>,
      <>The graph can <b>pause</b> for staff or for the applicant and <b>resume</b> from its saved checkpoint.</>,
    ],
    result: "One shared state, 12 nodes, and conditional edges that choose the next step.",
  },
  search: {
    label: "1. Search question",
    title: "Search question",
    question: "“What is the application fee?”",
    steps: [
      <><b>Validate</b>: the text is not empty, not too long and not an attack.</>,
      <><b>Classify</b>: the model labels it an admissions question, so the route is retrieve.</>,
      <><b>Retrieve</b>: the 4 best chunks of the knowledge base (similarity at least 0.62).</>,
      <><b>Generate</b>: the model writes an answer and cites the chunks it used.</>,
      <><b>Evaluate</b>: the score is at least 0.7 and every fact is grounded. Code checks on fees can override the model.</>,
      <><b>Finalize</b>: the applicant gets the answer with its sources.</>,
    ],
    result: "300 USD, non-refundable, with the source section.",
  },
  retry: {
    label: "2. Retry loop",
    title: "Retry loop (self-correction)",
    question: "“Can I get my money back?”",
    steps: [
      <>The first search finds nothing close, because the applicant did not use the documents' words.</>,
      <><b>Refine query</b>: the retry count becomes 1 and the model rewrites the search as “Can I get a refund for the tuition fee?”.</>,
      <><b>Retrieve</b> again: now the refund rules are found.</>,
      <><b>Generate</b> and <b>evaluate</b>: the answer passes.</>,
      <>The answer adds a warning that the date, 13 August 2026, has already passed.</>,
    ],
    result: "The loop worked after 1 retry. The chat shows it in the Self-correction tab.",
  },
  limit: {
    label: "3. Retry limit, then staff",
    title: "Retry limit, then staff",
    question: "“Does the Academy have a swimming pool for students?”",
    steps: [
      <>Nothing in the documents answers this, so the answer fails the evaluator.</>,
      <><b>Refine query</b> twice: the retry count reaches 2.</>,
      <>The edge after evaluate now has one exit: <b>human review</b>, reason “insufficient evidence”.</>,
      <>The run <b>pauses</b> at <code>interrupt()</code>. The applicant sees “Waiting for staff”, not an invented answer.</>,
      <>Staff approve, edit or reject, and the run resumes from the checkpoint to <b>finalize</b>.</>,
    ],
    result: "The counter is what makes an endless loop impossible.",
  },
  human: {
    label: "4. Human review",
    title: "Human review (an exception request)",
    question: "“I missed the payment deadline. Can you make an exception for me?”",
    steps: [
      <><b>Classify</b> sees an exception request. The route is human review directly: there is no search.</>,
      <><b>Human review</b> records the reason and the allowed actions. The checkpointer saves the state.</>,
      <><b>Staff decide</b> pauses with <code>interrupt()</code>. Staff open the question on their own page.</>,
      <><b>Approve, edit or reject</b> ends the run with their answer.</>,
      <><b>Ask applicant</b>: the question appears in the chat, the run waits again, and the reply restarts the graph from classify.</>,
    ],
    result: "Only a user with the reviewer role can decide, and applicants never see a draft until it is approved.",
  },
  chat: {
    label: "5. Conversation",
    title: "Conversation",
    question: "“Hi! What can you help me with?”",
    steps: [
      <><b>Validate</b> and <b>classify</b>: the route is conversation.</>,
      <>The model replies directly. There is <b>no search</b> and no evaluation.</>,
      <><b>Finalize</b>: the reply goes to the applicant.</>,
    ],
    result: "Chatting does not use a search, and there is no Sources tab.",
  },
  scope: {
    label: "6. Out of scope",
    title: "Out of scope (and bad input)",
    question: "“Can you write my physics homework?”",
    steps: [
      <><b>Classify</b>: the question is not about AASTMT admissions, so the route is out of scope.</>,
      <>A <b>fixed reply</b> points the applicant to AASTMT (19838). No model answer is written.</>,
      <>Bad input skips classify: empty, too long or injection attempts go straight to a fixed reply.</>,
    ],
    result: "Unrelated or unsafe questions never reach the documents.",
  },
};

type Kind = "n" | "r" | "h";

interface EdgeDef {
  d: string;
  tags: ModeId[];
  kind?: Kind;
  arrow?: boolean;
}

const EDGES: EdgeDef[] = [
  { d: "M560,46 V70", tags: A, arrow: true },
  { d: "M560,110 V150", tags: A, arrow: true },
  { d: "M480,90 H200 V246", tags: ["scope"], arrow: true },
  { d: "M470,175 H70 V246", tags: ["chat"], arrow: true },
  { d: "M470,175 H200", tags: ["scope"] },
  { d: "M560,200 V250", tags: SEARCH, arrow: true },
  { d: "M650,185 H880 V250", tags: ["human"], kind: "h", arrow: true },
  { d: "M560,300 V330", tags: SEARCH, arrow: true },
  { d: "M560,370 V397", tags: SEARCH, arrow: true },
  { d: "M560,477 V545", tags: ["search", "retry"], arrow: true },
  { d: "M470,437 H360 V375", tags: ["retry", "limit"], kind: "r", arrow: true },
  { d: "M490,288 H410 V325", tags: ["retry", "limit"], kind: "r", arrow: true },
  { d: "M330,325 V262 H490", tags: ["retry", "limit"], kind: "r", arrow: true },
  { d: "M650,437 H740 V275 H800", tags: ["limit"], kind: "h", arrow: true },
  { d: "M880,300 V340", tags: ["limit", "human"], kind: "h", arrow: true },
  { d: "M880,390 V450", tags: ["human"], kind: "h", arrow: true },
  { d: "M960,475 H985 V160 H650", tags: ["human"], kind: "h", arrow: true },
  { d: "M800,365 H770 V565 H630", tags: ["limit", "human"], kind: "h", arrow: true },
  { d: "M70,300 V565 H490", tags: ["chat"], arrow: true },
  { d: "M200,300 V565 H490", tags: ["scope"], arrow: true },
  { d: "M560,585 V620", tags: A, arrow: true },
];

interface LabelDef {
  x: number;
  y: number;
  text: string;
  tags: ModeId[];
  end?: boolean;
}

const LABELS: LabelDef[] = [
  { x: 340, y: 84, text: "bad input", tags: ["scope"] },
  { x: 78, y: 215, text: "conversation", tags: ["chat"] },
  { x: 208, y: 215, text: "out of scope", tags: ["scope"] },
  { x: 568, y: 229, text: "admissions question", tags: SEARCH },
  { x: 662, y: 203, text: "complaint, exception,", tags: ["human"] },
  { x: 662, y: 216, text: "or one person's case", tags: ["human"] },
  { x: 568, y: 320, text: "found", tags: SEARCH },
  { x: 486, y: 282, text: "nothing found", tags: ["retry", "limit"], end: true },
  { x: 338, y: 256, text: "new query", tags: ["retry", "limit"] },
  { x: 372, y: 454, text: "failed, retries left", tags: ["retry", "limit"] },
  { x: 734, y: 388, text: "failed, no retries left,", tags: ["limit"], end: true },
  { x: 734, y: 401, text: "or needs confirmation", tags: ["limit"], end: true },
  { x: 568, y: 514, text: "passed", tags: ["search", "retry"] },
  { x: 888, y: 425, text: "ask applicant", tags: ["human"] },
  { x: 762, y: 520, text: "approve, edit or reject", tags: ["limit", "human"], end: true },
  { x: 700, y: 153, text: "applicant's reply restarts here", tags: ["human"] },
];

type NodeClass = "s" | "r" | "h" | "g" | "q";

interface NodeDef {
  x: number;
  y: number;
  w: number;
  h: number;
  cls: NodeClass;
  title: string;
  sub?: string;
  tags: ModeId[];
  shape?: "pill" | "pause";
}

const NODES: NodeDef[] = [
  { x: 480, y: 12, w: 160, h: 34, cls: "q", title: "Applicant question", tags: A, shape: "pill" },
  { x: 480, y: 70, w: 160, h: 40, cls: "s", title: "1 Validate input", sub: "length, empty, injection", tags: A },
  { x: 470, y: 150, w: 180, h: 50, cls: "s", title: "2 Classify", sub: "intent, complexity, route", tags: A },
  { x: 10, y: 246, w: 120, h: 54, cls: "g", title: "Conversation", sub: "no search", tags: ["chat"] },
  { x: 140, y: 246, w: 120, h: 54, cls: "g", title: "Out of scope", sub: "fixed reply", tags: ["scope"] },
  { x: 490, y: 250, w: 140, h: 50, cls: "s", title: "3 Retrieve", sub: "top 4 chunks, min 0.62", tags: SEARCH },
  { x: 490, y: 330, w: 140, h: 40, cls: "s", title: "4 Generate answer", tags: SEARCH },
  { x: 290, y: 325, w: 140, h: 50, cls: "r", title: "6 Refine query", sub: "retry count + 1 (max 2)", tags: ["retry", "limit"] },
  { x: 800, y: 250, w: 160, h: 50, cls: "h", title: "7 Human review", sub: "records reason + actions", tags: ["limit", "human"] },
  { x: 800, y: 340, w: 160, h: 50, cls: "h", title: "Staff decide", sub: "interrupt(): run pauses", tags: ["limit", "human"], shape: "pause" },
  { x: 800, y: 450, w: 160, h: 50, cls: "h", title: "Applicant replies", sub: "interrupt(): run pauses", tags: ["human"], shape: "pause" },
  { x: 490, y: 545, w: 140, h: 40, cls: "s", title: "8 Finalize", tags: A },
  { x: 480, y: 620, w: 160, h: 34, cls: "q", title: "Result to the interface", tags: A, shape: "pill" },
];

const FACTS: { value: string; text: string }[] = [
  { value: "12", text: "nodes in the graph" },
  { value: "4", text: "routes: search, chat, out of scope, human" },
  { value: "2", text: "retries at most" },
  { value: "0.7", text: "pass score, and the answer must be grounded" },
  { value: "4 / 0.62", text: "chunks per search / minimum similarity" },
  { value: "4", text: "staff actions: approve, edit, reject, ask applicant" },
];

export function PipelineView() {
  const [mode, setMode] = useState<ModeId>("all");
  const lit = (tags: ModeId[]) => (mode === "all" || tags.includes(mode) ? "" : " pl-dim");
  const info = MODES[mode];

  return (
    <div className="pipeline">
      <div className="pipeline-inner">
        <h2>How a question moves through the assistant</h2>
        <p className="pipeline-lead">
          Each question runs through a LangGraph state graph. It is checked, sorted into one of four routes, searched
          against the knowledge base when it is an admissions question, and the answer is checked before it is shown.
          A weak answer can be retried at most twice. Risky cases pause the run for a staff member, and the run resumes
          from its saved checkpoint. Pick a path to light it up.
        </p>

        <div className="pipeline-modes" role="group" aria-label="Choose a path">
          {MODE_ORDER.map((id) => (
            <button
              key={id}
              type="button"
              className="pipeline-mode"
              aria-pressed={mode === id}
              onClick={() => setMode(id)}
            >
              {MODES[id].label}
            </button>
          ))}
        </div>

        <div className="pipeline-chart">
          <svg
            viewBox="0 0 1000 672"
            role="img"
            aria-label="Flowchart: validate, classify into four routes, retrieve, generate and evaluate with a retry loop limited to two, human review with a staff pause and resume, then finalize."
          >
            <defs>
              <marker id="pl-ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
                <path className="pl-mk" d="M0,0 L10,5 L0,10 z" />
              </marker>
              <marker id="pl-arR" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
                <path className="pl-mk pl-mk-r" d="M0,0 L10,5 L0,10 z" />
              </marker>
              <marker id="pl-arH" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
                <path className="pl-mk pl-mk-h" d="M0,0 L10,5 L0,10 z" />
              </marker>
            </defs>

            {EDGES.map((edge) => {
              const kind = edge.kind ?? "n";
              const marker = kind === "r" ? "pl-arR" : kind === "h" ? "pl-arH" : "pl-ar";
              return (
                <path
                  key={edge.d + edge.tags.join()}
                  className={`pl-ed pl-ed-${kind}${lit(edge.tags)}`}
                  d={edge.d}
                  markerEnd={edge.arrow ? `url(#${marker})` : undefined}
                />
              );
            })}

            {LABELS.map((label) => (
              <text
                key={label.text}
                className={`pl-lb${lit(label.tags)}`}
                x={label.x}
                y={label.y}
                textAnchor={label.end ? "end" : "start"}
              >
                {label.text}
              </text>
            ))}

            {NODES.map((node) => {
              const cx = node.x + node.w / 2;
              const titleY = node.sub ? node.y + node.h / 2 - 3 : node.y + node.h / 2 + 5;
              return (
                <g key={node.title} className={lit(node.tags).trim()}>
                  <rect
                    className={`pl-nd pl-nd-${node.cls}${node.shape === "pause" ? " pl-pause" : ""}`}
                    x={node.x}
                    y={node.y}
                    width={node.w}
                    height={node.h}
                    rx={node.shape === "pill" ? node.h / 2 : 8}
                  />
                  <text className="pl-t" x={cx} y={titleY}>
                    {node.title}
                  </text>
                  {node.sub && (
                    <text className="pl-u" x={cx} y={node.y + node.h / 2 + 13}>
                      {node.sub}
                    </text>
                  )}
                </g>
              );
            })}

            {/* The evaluator is a decision, so it is a diamond */}
            <g className={lit(SEARCH).trim()}>
              <polygon className="pl-nd pl-nd-s" points="560,397 650,437 560,477 470,437" />
              <text className="pl-t" x={560} y={434}>
                5 Evaluate
              </text>
              <text className="pl-u" x={560} y={449}>
                score ≥ 0.7 + grounded
              </text>
            </g>
          </svg>
        </div>
        <p className="pipeline-key">
          <span><i className="pl-key pl-key-s" />main search path</span>
          <span><i className="pl-key pl-key-r" />retry loop</span>
          <span><i className="pl-key pl-key-h" />human review</span>
          <span><i className="pl-key pl-key-g" />no search needed</span>
          <span>dashed box = the run stops and waits</span>
        </p>

        <section className="pipeline-info" aria-live="polite">
          <h3>{info.title}</h3>
          {info.question && <p className="pipeline-q">{info.question}</p>}
          <ol>
            {info.steps.map((step, index) => (
              <li key={index}>{step}</li>
            ))}
          </ol>
          <p className="pipeline-result">{info.result}</p>
        </section>

        <div className="pipeline-facts">
          {FACTS.map((fact) => (
            <div key={fact.text}>
              <b>{fact.value}</b>
              <span>{fact.text}</span>
            </div>
          ))}
        </div>
        <p className="pipeline-note">
          A search that finds nothing follows the same retry rule: it is rewritten up to twice, and after that the
          question goes to staff. More detail: the architecture document in the project repository.
        </p>
      </div>
    </div>
  );
}
