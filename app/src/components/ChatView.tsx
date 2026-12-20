// The applicant's chat. Each message is a new question with its own thread
// (decision D16) and is answered on its own, without memory of earlier
// messages (decision D14), so the composer asks for complete questions.
//
// When staff ask a clarifying question, the composer switches to reply mode:
// the next message goes to answer_clarification() for that thread.
// Replies waiting for staff are checked again every few seconds.

import { useEffect, useRef, useState } from "react";
import { ApiError, api } from "../api";
import { PROVIDER_LABELS, REASON_LABELS, ROUTE_LABELS, label, withoutConfirmLine } from "../labels";
import type { GraphResult, HistoryItem, Language, ProvidersInfo } from "../types";
import { Answer } from "./Answer";
import { Logo } from "./Header";
import { DetailTabs, ReviewSummary, StatusBadge, Warnings } from "./ResultView";
import { useToast } from "./Toast";

const MAX_CHARS = 1000; // the server enforces MAX_QUERY_CHARS; this only guides the applicant
const POLL_MS = 5000;

// Demo questions, one per branch of the graph, plus one whose first search fails and is retried.
const SUGGESTIONS = [
  { tag: "Fee", text: "What is the application fee?" },
  { tag: "Multi-step", text: "I got 75% in Thanaweya Amma. How much is Engineering per semester?" },
  { tag: "Self-correction", text: "Can I get my money back?" },
  { tag: "Conversation", text: "Hello, what can you help me with?" },
  { tag: "Out of scope", text: "What is the weather in Cairo today?" },
  { tag: "Staff review", text: "I missed the payment deadline. Can you make an exception for me?" },
];

// Arabic questions are translated, answered and translated back (decision D19). The
// switch changes the language of the answer and of the texts around the composer;
// the tabs and technical labels stay in English.
const LANGUAGE_KEY = "aastmt.language";

const SUGGESTIONS_AR = [
  { tag: "الرسوم", text: "كم رسوم التقديم؟" },
  { tag: "عدة خطوات", text: "حصلت على 75% في الثانوية العامة. كم مصاريف كلية الهندسة في الفصل الدراسي؟" },
  { tag: "محادثة", text: "مرحبا! ماذا يمكنك أن تفعل؟" },
  { tag: "خارج النطاق", text: "ما حالة الطقس في القاهرة اليوم؟" },
  { tag: "مراجعة الموظفين", text: "فاتني موعد السداد. هل يمكنكم عمل استثناء لي؟" },
];

const TEXT = {
  en: {
    ask: "Your admissions question",
    reply: "Your reply to staff",
    placeholderReply: "Type your reply to staff…",
    placeholder: "Ask a complete question, e.g. How much is Law per semester?",
    note: "Answers can be wrong. Confirm with AASTMT: 19838 · www.aast.edu. Ask one complete question at a time.",
    language: "Language",
  },
  ar: {
    ask: "سؤالك عن القبول",
    reply: "ردك على الموظف",
    placeholderReply: "اكتب ردك على الموظف…",
    placeholder: "اكتب سؤالاً كاملاً، مثال: كم مصروفات كلية الحقوق في الفصل الدراسي؟",
    note: "قد تكون الإجابات خاطئة. تأكد من الأكاديمية: 19838 · www.aast.edu. اسأل سؤالاً كاملاً واحداً في كل مرة.",
    language: "اللغة",
  },
} as const;

function savedLanguage(): Language {
  try {
    return localStorage.getItem(LANGUAGE_KEY) === "ar" ? "ar" : "en";
  } catch {
    return "en"; // storage can be blocked; the choice then lasts until the page is closed
  }
}

type Entry =
  | { id: number; role: "user"; text: string; replyTo?: string }
  | { id: number; role: "assistant"; result: GraphResult; expired?: boolean }
  | { id: number; role: "failed"; text: string };

let nextId = 1;

// Saved messages from GET /api/history, shown as chat entries.
function fromHistory(items: HistoryItem[]): Entry[] {
  return items.flatMap((item): Entry[] => {
    if (item.role === "user") return [{ id: nextId++, role: "user", text: item.text ?? "", replyTo: item.reply_to ?? undefined }];
    return item.result ? [{ id: nextId++, role: "assistant", result: item.result, expired: item.expired }] : [];
  });
}

// The parent re-mounts this view (a new `key`) when the applicant logs in or
// out or deletes their history, so each of those starts from a clean state.
export function ChatView({ username }: { username: string | null }) {
  const toast = useToast();
  const [entries, setEntries] = useState<Entry[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(!!username);
  const [draft, setDraft] = useState("");
  const [working, setWorking] = useState(false);
  const [replyTo, setReplyTo] = useState<GraphResult | null>(null);
  const [providers, setProviders] = useState<ProvidersInfo | null>(null);
  const [provider, setProvider] = useState<string>("");
  const [language, setLanguage] = useState<Language>(savedLanguage);
  const messagesRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    api
      .providers()
      .then((info) => {
        setProviders(info);
        setProvider(info.available.includes(info.default) ? info.default : info.available[0]);
      })
      .catch(() => undefined); // the switch stays hidden; questions use the server default
  }, []);

  useEffect(() => {
    if (!username) return;
    api
      .history()
      .then((items) => {
        const restored = fromHistory(items);
        setEntries(restored);
        // If staff were waiting for this applicant's reply, go back to reply mode.
        const latest = new Map<string, Entry & { role: "assistant" }>();
        for (const entry of restored) if (entry.role === "assistant") latest.set(entry.result.thread_id, entry);
        const pending = [...latest.values()].reverse().find((e) => !e.expired && e.result.status === "awaiting_applicant");
        if (pending) setReplyTo(pending.result);
      })
      .catch((err) => toast(`Could not load your saved chat: ${(err as Error).message}`, "error"))
      .finally(() => setLoadingHistory(false));
  }, [username, toast]);

  // The newest assistant entry of a thread shows its live result.
  const updateThread = (result: GraphResult) =>
    setEntries((current) => {
      const index = current.findLastIndex((e) => e.role === "assistant" && e.result.thread_id === result.thread_id);
      if (index < 0) return current;
      const copy = [...current];
      copy[index] = { ...copy[index], result } as Entry;
      return copy;
    });

  // The server no longer knows the thread: it restarted, and the waiting run was lost (D10).
  const expireThread = (threadId: string) => {
    setEntries((current) => {
      const index = current.findLastIndex((e) => e.role === "assistant" && e.result.thread_id === threadId);
      if (index < 0) return current;
      const copy = [...current];
      copy[index] = { ...copy[index], expired: true } as Entry;
      return copy;
    });
    setReplyTo((current) => (current?.thread_id === threadId ? null : current));
  };

  const latest = new Map<string, GraphResult>();
  for (const entry of entries) {
    if (entry.role !== "assistant") continue;
    if (entry.expired) latest.delete(entry.result.thread_id); // lost in a restart: nothing to wait for
    else latest.set(entry.result.thread_id, entry.result);
  }
  const waitingKey = [...latest.values()]
    .filter((r) => r.status === "awaiting_review")
    .map((r) => r.thread_id)
    .join(",");

  useEffect(() => {
    if (!waitingKey) return;
    const timer = setInterval(() => {
      for (const id of waitingKey.split(",")) {
        api
          .get(id)
          .then((result) => {
            if (result.status === "awaiting_review") return;
            updateThread(result);
            if (result.status === "awaiting_applicant") {
              setReplyTo(result);
              toast("Staff asked you a question.", "info");
            } else {
              toast("Staff replied to your question.", "success");
            }
          })
          .catch((err) => {
            if (err instanceof ApiError && err.status === 404) expireThread(id);
            // anything else: try again on the next tick
          });
      }
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [waitingKey, toast]);

  useEffect(() => {
    // Go to the message just sent, so its answer is read from the top. While the
    // chat below it is still short, this simply shows the bottom.
    const sent = messagesRef.current?.querySelectorAll(".msg-user");
    sent?.[sent.length - 1]?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [entries.length, working]);

  function chooseLanguage(next: Language) {
    setLanguage(next);
    try {
      localStorage.setItem(LANGUAGE_KEY, next);
    } catch {
      // not saved; the choice still applies to this page
    }
    inputRef.current?.focus();
  }

  const ui = TEXT[language];

  async function send(text: string) {
    const message = text.trim();
    if (!message || working) return;
    const target = replyTo;
    setEntries((current) => [
      ...current,
      { id: nextId++, role: "user", text: message, replyTo: target?.answer },
    ]);
    setDraft("");
    setWorking(true);
    try {
      // A reply continues on the model that started the thread; the server knows which.
      const result = target
        ? await api.clarify(target.thread_id, message)
        : await api.ask(message, provider || undefined, language);
      if (target) setReplyTo(null);
      setEntries((current) => [...current, { id: nextId++, role: "assistant", result }]);
    } catch (err) {
      // Nothing can be replied to any more: leave reply mode, so the next message is a new question.
      if (target && err instanceof ApiError && err.status === 404) expireThread(target.thread_id);
      setEntries((current) => [...current, { id: nextId++, role: "failed", text: (err as Error).message }]);
    } finally {
      setWorking(false);
      inputRef.current?.focus();
    }
  }

  return (
    <div className="chat">
      <div className="messages" aria-live="polite" ref={messagesRef}>
        {loadingHistory && (
          <div className="msg msg-assistant">
            <div className="bubble bubble-assistant typing-bubble">
              <span className="typing" aria-hidden="true">
                <i />
                <i />
                <i />
              </span>
              <span className="muted">Loading your saved chat…</span>
            </div>
          </div>
        )}

        {entries.length === 0 && !loadingHistory && (
          <div className="welcome">
            <div className="avatar avatar-lg" aria-hidden="true">
              <Logo />
            </div>
            <h2>Ask about AASTMT admissions</h2>
            <p className="muted">
              Programs, tuition fees, fee categories, discounts, payment, requirements and transfers. Every answer shows
              its sources and how it was checked.
            </p>
            <div className="suggestions">
              {(language === "ar" ? SUGGESTIONS_AR : SUGGESTIONS).map((s) => (
                <button key={s.text} type="button" className="suggestion" dir="auto" onClick={() => send(s.text)}>
                  <span className="example-tag">{s.tag}</span>
                  {s.text}
                </button>
              ))}
            </div>
          </div>
        )}

        {entries.map((entry) => {
          if (entry.role === "user") {
            return (
              <div key={entry.id} className="msg msg-user">
                <div className="bubble bubble-user" dir="auto">
                  {entry.replyTo && <div className="reply-quote">Reply to staff: “{entry.replyTo}”</div>}
                  {entry.text}
                </div>
              </div>
            );
          }
          if (entry.role === "failed") {
            return (
              <div key={entry.id} className="msg msg-assistant">
                <Avatar />
                <div className="bubble bubble-assistant bubble-error">{entry.text}</div>
              </div>
            );
          }
          return (
            <AssistantMessage
              key={entry.id}
              entryId={entry.id}
              result={entry.result}
              expired={!!entry.expired}
              onReply={
                // Only the newest entry of a thread can still be waiting for a reply.
                latest.get(entry.result.thread_id) === entry.result
                  ? () => {
                      setReplyTo(entry.result);
                      inputRef.current?.focus();
                    }
                  : undefined
              }
            />
          );
        })}

        {working && (
          <div className="msg msg-assistant">
            <Avatar />
            <div className="bubble bubble-assistant typing-bubble" aria-label="The assistant is working">
              <span className="typing" aria-hidden="true">
                <i />
                <i />
                <i />
              </span>
              <span className="muted">Searching the documents and checking the answer… up to a minute</span>
            </div>
          </div>
        )}
      </div>

      <form
        className="composer"
        onSubmit={(event) => {
          event.preventDefault();
          send(draft);
        }}
      >
        {replyTo && (
          <div className="reply-banner">
            <span>
              <strong>Replying to staff:</strong> “{replyTo.answer}”
            </span>
            <button type="button" className="link" onClick={() => setReplyTo(null)}>
              Cancel
            </button>
          </div>
        )}
        <div className="chat-bar">
          <span className="muted">{ui.language}</span>
          <div className="segmented" role="radiogroup" aria-label="Language">
            {(
              [
                ["en", "English"],
                ["ar", "العربية"],
              ] as const
            ).map(([code, name]) => (
              <button
                key={code}
                type="button"
                role="radio"
                aria-checked={language === code}
                lang={code}
                className={language === code ? "seg active" : "seg"}
                onClick={() => chooseLanguage(code)}
              >
                {name}
              </button>
            ))}
          </div>
          {providers && (
            <>
              <span className="muted bar-gap">Model</span>
              <div className="segmented" role="radiogroup" aria-label="Model">
                {(["ollama", "gemini"] as const).map((name) => {
                  const available = providers.available.includes(name);
                  return (
                    <button
                      key={name}
                      type="button"
                      role="radio"
                      aria-checked={provider === name}
                      disabled={!available}
                      title={available ? providers.models[name] : "Not configured: set GOOGLE_API_KEY in the server's .env"}
                      className={provider === name ? "seg active" : "seg"}
                      onClick={() => setProvider(name)}
                    >
                      {PROVIDER_LABELS[name]}
                    </button>
                  );
                })}
              </div>
            </>
          )}
        </div>
        <div className="composer-row">
          <textarea
            ref={inputRef}
            dir="auto"
            lang={language}
            aria-label={replyTo ? ui.reply : ui.ask}
            value={draft}
            rows={1}
            maxLength={MAX_CHARS}
            placeholder={replyTo ? ui.placeholderReply : ui.placeholder}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                send(draft);
              }
            }}
          />
          <button type="submit" className="send" disabled={working || !draft.trim()} aria-label="Send">
            {working ? (
              <span className="spinner" />
            ) : (
              <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2.2">
                <path d="M5 12h14M13 6l6 6-6 6" />
              </svg>
            )}
          </button>
        </div>
        <p className="composer-note" dir={language === "ar" ? "rtl" : "ltr"} lang={language}>
          {ui.note}
          {draft.length > MAX_CHARS * 0.8 && ` ${draft.length}/${MAX_CHARS}`}
        </p>
      </form>
    </div>
  );
}

function AssistantMessage({
  entryId,
  result,
  expired,
  onReply,
}: {
  entryId: number;
  result: GraphResult;
  expired: boolean;
  onReply?: () => void; // absent once the applicant has replied
}) {
  const hasDetails = result.history.length > 0 && result.status !== "awaiting_applicant";
  if (expired) {
    return (
      <div className="msg msg-assistant">
        <Avatar />
        <div className="bubble bubble-assistant">
          <div className="bubble-head">
            <span className="who">Assistant</span>
            <span className="badge badge-error">Expired</span>
          </div>
          <p className="bubble-text">
            This question was waiting for staff when the server restarted, so the review was lost. Please ask it again
            or call AASTMT on 19838.
          </p>
        </div>
      </div>
    );
  }
  return (
    <div className="msg msg-assistant">
      <Avatar />
      <div className="bubble bubble-assistant">
        <div className="bubble-head">
          <span className="who">Assistant</span>
          <StatusBadge status={result.status} />
          {result.route && <span className={`tag tag-route-${result.route}`}>{label(ROUTE_LABELS, result.route)}</span>}
          {result.provider && <span className="tag tag-subtle">{label(PROVIDER_LABELS, result.provider)}</span>}
        </div>

        {result.status === "awaiting_review" && (
          <p className="bubble-text">
            I passed your question to a staff member ({label(REASON_LABELS, result.review.reason).toLowerCase()}). Their
            reply will appear here. You can also call AASTMT on 19838.
          </p>
        )}

        {result.status === "awaiting_applicant" ? (
          <>
            <p className="bubble-text">
              <strong>A staff member asks:</strong> {result.answer}
            </p>
            {onReply && (
              <button type="button" className="btn btn-ghost btn-sm" onClick={onReply}>
                Reply
              </button>
            )}
          </>
        ) : (
          result.answer && <Answer className="bubble-text" text={withoutConfirmLine(result.answer)} />
        )}

        {result.error && <p className="alert alert-error">{result.error}</p>}
        <Warnings result={result} />
        <ReviewSummary result={result} />
        {hasDetails && <DetailTabs result={result} idPrefix={`m-${entryId}`} />}
      </div>
    </div>
  );
}

function Avatar() {
  return (
    <div className="avatar" aria-hidden="true">
      <Logo />
    </div>
  );
}
