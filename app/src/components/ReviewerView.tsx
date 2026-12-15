// The staff page (/staff). Staff type the shared reviewer key, see the
// questions waiting for review with their draft answers, and approve, edit,
// reject or ask the applicant a question. Only the actions in
// review.allowed_actions are offered; the server checks them again. The key
// lives in this component's memory only.
//
// The queue is checked every few seconds. A question that arrives after the
// page opened notifies staff: a message in the page, a desktop notification
// (if allowed), a short sound, the count in the browser tab title, and a
// highlight on the new card.

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api } from "../api";
import { REASON_LABELS, label } from "../labels";
import type { DecisionInput, GraphResult, ReviewAction } from "../types";
import { Answer } from "./Answer";
import { ResultCard, ReviewSummary, Warnings } from "./ResultView";
import { useToast } from "./Toast";

const REFRESH_MS = 5000;
const LEAVE_MS = 280; // matches the card-leave animation in styles.css
const HIGHLIGHT_MS = 10000;
const PAGE_TITLE = "Staff review · Admissions Assistant";

const ACTION_LABELS: Record<ReviewAction, string> = {
  approve: "Approve",
  edit: "Edit",
  clarify: "Ask applicant",
  reject: "Reject",
};

type Permission = NotificationPermission | "unsupported";

export function ReviewerView() {
  const toast = useToast();
  const [keyInput, setKeyInput] = useState("");
  const [key, setKey] = useState("");
  const [waiting, setWaiting] = useState<GraphResult[]>([]);
  const [decided, setDecided] = useState<GraphResult[]>([]);
  const [fresh, setFresh] = useState<Set<string>>(new Set());
  const [refreshedAt, setRefreshedAt] = useState<Date | null>(null);
  const [error, setError] = useState("");
  const [sound, setSound] = useState(true);
  const [permission, setPermission] = useState<Permission>(
    "Notification" in window ? Notification.permission : "unsupported",
  );

  const seen = useRef<Set<string> | null>(null); // null until the first load of this session
  const audio = useRef<AudioContext | null>(null);
  const soundOn = useRef(sound);
  soundOn.current = sound;

  const announce = useCallback(
    (arrived: GraphResult[]) => {
      const first = arrived[0];
      const reason = label(REASON_LABELS, first.review.reason);
      const text =
        arrived.length === 1
          ? `New question needs review (${reason}): “${first.question.slice(0, 80)}”`
          : `${arrived.length} new questions need review.`;
      toast(text, "info");
      if (soundOn.current && audio.current) chime(audio.current);
      if ("Notification" in window && Notification.permission === "granted" && document.hidden) {
        new Notification("Admissions Assistant: staff review", { body: text, icon: "/aastmt-logo.png", tag: "review" });
      }
      setFresh((current) => new Set([...current, ...arrived.map((r) => r.thread_id)]));
      setTimeout(
        () =>
          setFresh((current) => {
            const next = new Set(current);
            arrived.forEach((r) => next.delete(r.thread_id));
            return next;
          }),
        HIGHLIGHT_MS,
      );
    },
    [toast],
  );

  const load = useCallback(async () => {
    if (!key) return;
    try {
      const list = await api.reviews(key);
      const known = seen.current;
      if (known) {
        const arrived = list.filter((r) => !known.has(r.thread_id));
        if (arrived.length) announce(arrived);
      }
      seen.current = new Set(list.map((r) => r.thread_id));
      setWaiting(list);
      setRefreshedAt(new Date());
      setError("");
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) setKey("");
      setError((err as Error).message);
    }
  }, [key, announce]);

  useEffect(() => {
    if (!key) return;
    load();
    const timer = setInterval(load, REFRESH_MS);
    return () => clearInterval(timer);
  }, [key, load]);

  useEffect(() => {
    document.title = key && waiting.length ? `(${waiting.length}) ${PAGE_TITLE}` : PAGE_TITLE;
  }, [key, waiting.length]);

  function unlock(value: string) {
    // Typing the key is a user action, so the browser allows sound from here on.
    audio.current ??= new AudioContext();
    seen.current = null;
    setKey(value);
  }

  function lock() {
    setKey("");
    setKeyInput("");
    setWaiting([]);
    seen.current = null;
  }

  async function askPermission() {
    if ("Notification" in window) setPermission(await Notification.requestPermission());
  }

  const done = (result: GraphResult) => {
    setWaiting((current) => current.filter((r) => r.thread_id !== result.thread_id));
    // A question can be decided twice (ask the applicant, then answer): keep its latest outcome only.
    setDecided((current) => [result, ...current.filter((r) => r.thread_id !== result.thread_id)]);
    toast(`Decision sent: ${result.review.status.replaceAll("_", " ")}.`, "success");
  };

  if (!key) {
    return (
      <div className="stack">
        <form
          className="card lock"
          onSubmit={(event) => {
            event.preventDefault();
            unlock(keyInput.trim());
          }}
        >
          <div className="lock-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="currentColor" strokeWidth="2">
              <rect x="4" y="11" width="16" height="10" rx="2" />
              <path d="M8 11V7a4 4 0 0 1 8 0v4" />
            </svg>
          </div>
          <h2>Staff sign-in</h2>
          <p className="muted">
            Enter the reviewer key (the server's <code>REVIEWER_API_KEY</code>). It is kept only while this page is
            open.
          </p>
          <input
            id="key"
            type="password"
            aria-label="Reviewer key"
            autoComplete="off"
            placeholder="Reviewer key"
            value={keyInput}
            onChange={(event) => setKeyInput(event.target.value)}
          />
          <button type="submit" className="btn btn-primary" disabled={!keyInput.trim()}>
            Open review queue
          </button>
          {error && <p className="alert alert-error">{error}</p>}
        </form>
      </div>
    );
  }

  return (
    <div className="stack">
      <div className="toolbar">
        <div>
          <h2>
            Review queue <span className="queue-count">{waiting.length}</span>
          </h2>
          <p className="muted live">
            <span className="live-dot" aria-hidden="true" /> Live · checks every 5 s
            {refreshedAt && <> · last check {refreshedAt.toLocaleTimeString()}</>}
          </p>
        </div>
        <div className="toolbar-actions">
          {permission === "default" && (
            <button type="button" className="btn btn-ghost" onClick={askPermission}>
              Enable desktop alerts
            </button>
          )}
          {permission === "granted" && <span className="tag tag-ok">Desktop alerts on</span>}
          {permission === "denied" && (
            <span className="tag tag-subtle" title="Allow notifications for this site in the browser settings">
              Desktop alerts blocked
            </span>
          )}
          <button type="button" className="btn btn-ghost" aria-pressed={sound} onClick={() => setSound((s) => !s)}>
            Sound {sound ? "on" : "off"}
          </button>
          <button type="button" className="btn btn-ghost" onClick={load}>
            Refresh
          </button>
          <button type="button" className="btn btn-ghost" onClick={lock}>
            Lock
          </button>
        </div>
      </div>

      {error && <p className="alert alert-error">{error}</p>}

      {waiting.length === 0 && (
        <div className="empty-state">
          <p>Nothing is waiting for review. New questions appear here and you will be notified.</p>
        </div>
      )}

      {waiting.map((result) => (
        <ReviewCard
          key={result.thread_id}
          result={result}
          reviewerKey={key}
          isNew={fresh.has(result.thread_id)}
          onDone={done}
        />
      ))}

      {decided.length > 0 && (
        <>
          <h3 className="section-title">Decided in this session</h3>
          {decided.map((result) => (
            <ResultCard
              key={result.thread_id}
              result={result}
              firstTab={{
                label: "Outcome",
                content: (
                  <>
                    {result.answer && <Answer className="answer" text={result.answer} />}
                    <ReviewSummary result={result} />
                  </>
                ),
              }}
            />
          ))}
        </>
      )}
    </div>
  );
}

// A short two-note chime, made in the browser so no sound file is needed.
function chime(context: AudioContext) {
  const start = context.currentTime;
  [880, 1320].forEach((frequency, index) => {
    const oscillator = context.createOscillator();
    const gain = context.createGain();
    oscillator.frequency.value = frequency;
    oscillator.type = "sine";
    const at = start + index * 0.14;
    gain.gain.setValueAtTime(0.0001, at);
    gain.gain.exponentialRampToValueAtTime(0.15, at + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.0001, at + 0.3);
    oscillator.connect(gain).connect(context.destination);
    oscillator.start(at);
    oscillator.stop(at + 0.32);
  });
}

function ReviewCard({
  result,
  reviewerKey,
  isNew,
  onDone,
}: {
  result: GraphResult;
  reviewerKey: string;
  isNew: boolean;
  onDone: (r: GraphResult) => void;
}) {
  const allowed = result.review.allowed_actions;
  const [action, setAction] = useState<ReviewAction>(allowed[0] ?? "reject");
  const [edited, setEdited] = useState(result.draft_answer);
  const [clarification, setClarification] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const [error, setError] = useState("");

  const ready = action === "edit" ? !!edited.trim() : action === "clarify" ? !!clarification.trim() : true;

  async function submit() {
    const decision: DecisionInput = { action, note: note.trim() || undefined };
    if (action === "edit") decision.edited_answer = edited;
    if (action === "clarify") decision.clarification_question = clarification;
    setBusy(true);
    setError("");
    try {
      const updated = await api.decide(reviewerKey, result.thread_id, decision);
      setLeaving(true);
      setTimeout(() => onDone(updated), LEAVE_MS);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  const content = (
    <>
      {result.draft_answer ? (
        <>
          <p className="label">Draft answer (not shown to the applicant)</p>
          <Answer className="answer draft" text={result.draft_answer} />
        </>
      ) : (
        <p className="empty">No draft: this question was sent straight to staff.</p>
      )}
      <Warnings result={result} />

      <div className="decision">
        <p className="label">Decision</p>
        <div className="segmented" role="radiogroup" aria-label="Decision">
          {allowed.map((option) => (
            <button
              key={option}
              type="button"
              role="radio"
              aria-checked={action === option}
              className={action === option ? `seg active seg-${option}` : "seg"}
              onClick={() => setAction(option)}
            >
              {ACTION_LABELS[option]}
            </button>
          ))}
        </div>

        <div className="decision-body" key={action}>
          {action === "approve" && <p className="muted">Send the draft above to the applicant as it is.</p>}
          {action === "reject" && (
            <p className="muted">The applicant gets the standard message pointing to 19838 and www.aast.edu.</p>
          )}
          {action === "edit" && (
            <textarea aria-label="Answer to send" rows={5} value={edited} onChange={(e) => setEdited(e.target.value)} />
          )}
          {action === "clarify" && (
            <input
              aria-label="Question for the applicant"
              placeholder="For example: Which program are you asking about?"
              value={clarification}
              onChange={(e) => setClarification(e.target.value)}
            />
          )}
          <input
            aria-label="Note"
            placeholder="Note for staff (optional, not shown to the applicant)"
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
          <button
            type="button"
            className={action === "reject" ? "btn btn-danger" : "btn btn-primary"}
            disabled={busy || !ready}
            onClick={submit}
          >
            {busy ? <span className="spinner" aria-label="Working" /> : `Confirm: ${ACTION_LABELS[action]}`}
          </button>
        </div>
      </div>
      {error && <p className="alert alert-error">{error}</p>}
    </>
  );

  const classes = ["review", leaving ? "leaving" : "", isNew ? "is-new" : ""].filter(Boolean).join(" ");
  return <ResultCard result={result} className={classes} firstTab={{ label: "Draft & decision", content }} />;
}
