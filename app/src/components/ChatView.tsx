// The applicant's chat. Each message is a new question with its own thread
// (decision D16) and is answered on its own, without memory of earlier
// messages (decision D14), so the composer asks for complete questions.
//
// When staff ask a clarifying question, the composer switches to reply mode:
// the next message goes to answer_clarification() for that thread.
// Replies waiting for staff are checked again every few seconds.
//
// Questions are sent to the streaming endpoint, so the chat shows each step of
// the graph as it finishes. Questions can be spoken (voice.ts): the microphone
// types what is said into the message box as it is said; a spoken question gets
// its answer read aloud; voice chat sends at each pause and keeps going hands-free.
// The interface is English or Arabic (i18n.ts); answers follow the question's language.

import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import { ApiError, api } from "../api";
import { STRINGS, SPEECH_LANG, tr, useStrings, type Lang } from "../i18n";
import { PROVIDER_LABELS, withoutConfirmLine } from "../labels";
import type { GraphResult, HistoryItem, ProvidersInfo, Step, Turn } from "../types";
import { useRecorder, useSpeaker, type VoiceProblem } from "../voice";
import { Answer } from "./Answer";
import { Logo } from "./Header";
import { DetailTabs, ReviewSummary, StatusBadge, Warnings } from "./ResultView";
import { useToast } from "./Toast";

const MAX_CHARS = 1000; // the server enforces MAX_QUERY_CHARS; this only guides the applicant
const POLL_MS = 5000;
const ARABIC_TEXT = /[\u0600-\u06FF]/;

type Entry =
  | { id: number; role: "user"; text: string; replyTo?: string; spoken?: boolean }
  | { id: number; role: "assistant"; result: GraphResult; expired?: boolean }
  | { id: number; role: "failed"; text: string };

let nextId = 1;

// The answered exchanges a follow-up may refer to, oldest first (D21). Only what the
// chat shows is sent; questions waiting for staff or a reply, and failures, are left out.
const FOLLOW_UP_TURNS = 3;
function recentTurns(entries: Entry[]): Turn[] {
  const turns: Turn[] = [];
  entries.forEach((entry, index) => {
    const asked = entries[index - 1];
    if (entry.role !== "assistant" || entry.expired || asked?.role !== "user" || asked.replyTo) return;
    const { status, answer, question } = entry.result;
    if ((status === "answered" || status === "resolved_by_reviewer") && answer) turns.push({ question, answer });
  });
  return turns.slice(-FOLLOW_UP_TURNS);
}

// Saved messages from GET /api/history, shown as chat entries.
function fromHistory(items: HistoryItem[]): Entry[] {
  return items.flatMap((item): Entry[] => {
    if (item.role === "user") return [{ id: nextId++, role: "user", text: item.text ?? "", replyTo: item.reply_to ?? undefined }];
    return item.result ? [{ id: nextId++, role: "assistant", result: item.result, expired: item.expired }] : [];
  });
}

// The language of a reply: the server says it; older saved replies are guessed from their text.
const resultLang = (result: GraphResult): Lang =>
  result.language ?? (ARABIC_TEXT.test(result.answer || result.question) ? "ar" : "en");

// The text the chat shows (and reads aloud) for a reply, in the reply's language.
function spokenReply(result: GraphResult): string {
  const s = STRINGS[resultLang(result)];
  if (result.status === "awaiting_review") return s.passedToStaff(tr(s.reasons, result.review.reason));
  if (result.status === "awaiting_applicant") return `${s.staffAsks} ${result.answer}`;
  const answer = withoutConfirmLine(result.answer) || result.error || "";
  // A listener cannot see the warnings under the answer, so a passed deadline is read too
  // (PROJECT_INSTRUCTIONS.md: say when a deadline has passed). Only these: the other
  // warnings name document sections, which do not read well aloud.
  const passed = result.warnings.filter((warning) => PASSED_DEADLINE.test(warning));
  return [answer, ...passed].filter(Boolean).join(" ");
}

// The wording of passed_dates() in src/nodes/deadlines.py, in English and Arabic.
const PASSED_DEADLINE = /has already passed\.$|قد فات\.$/;

// What the assistant is doing, from the step that has just finished.
function progressKey(step: Step): string {
  // A passed check is followed by the answer, a failed one by a new search.
  if (step.node === "evaluate") return step.summary.includes("passed=True") ? "finalize" : "evaluate";
  if (step.node !== "classify") return step.node;
  return `classify:${/route=(\w+)/.exec(step.summary)?.[1] ?? "retrieve"}`;
}

// The parent re-mounts this view (a new `key`) when the applicant logs in or
// out or deletes their history, so each of those starts from a clean state.
export function ChatView({
  username,
  lang,
  onLangChange,
}: {
  username: string | null;
  lang: Lang;
  onLangChange: (lang: Lang) => void;
}) {
  const toast = useToast();
  const s = useStrings();
  const [voiceInfo, setVoiceInfo] = useState<{ transcribe: boolean; voices: string[] } | null>(null);
  const recorder = useRecorder();
  const speaker = useSpeaker(voiceInfo?.voices ?? []);
  const [entries, setEntries] = useState<Entry[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(!!username);
  const [draft, setDraft] = useState("");
  const [working, setWorking] = useState(false);
  const [progress, setProgress] = useState<string | null>(null);
  const [replyTo, setReplyTo] = useState<GraphResult | null>(null);
  const [providers, setProviders] = useState<ProvidersInfo | null>(null);
  const [provider, setProvider] = useState<string>("");
  const [voiceChat, setVoiceChat] = useState(false);
  const [speakingId, setSpeakingId] = useState<number | null>(null);
  const messagesRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  // Read by callbacks that outlive the render they were made in (speech ends, polling).
  const voiceChatRef = useRef(false);
  voiceChatRef.current = voiceChat;
  const warnedNoVoice = useRef(new Set<Lang>());
  // The question in the box came from the microphone, so its answer is read aloud.
  const dictated = useRef(false);

  useEffect(() => {
    api
      .providers()
      .then((info) => {
        setProviders(info);
        setProvider(info.available.includes(info.default) ? info.default : info.available[0]);
      })
      .catch(() => undefined); // the switch stays hidden; questions use the server default
    // Which voice features the server has; the microphone is hidden without speech to text.
    api
      .voiceStatus()
      .then(setVoiceInfo)
      .catch(() => setVoiceInfo({ transcribe: false, voices: [] }));
    // Load the local models now, while the applicant is still reading or typing.
    api.warmup().catch(() => undefined);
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
      .catch((err) => toast(STRINGS[lang].historyError((err as Error).message), "error"))
      .finally(() => setLoadingHistory(false));
    // `lang` only changes the words of the error, so it is not a reason to reload the history.
  }, [username, toast]);

  // Read a reply aloud in its own language; `then` runs when it has been read.
  const speakResult = useCallback(
    (result: GraphResult, entryId: number | null, then?: () => void) => {
      const replyLang = resultLang(result);
      const text = spokenReply(result);
      if (!text) return then?.();
      if (!speaker.canSpeak(replyLang, SPEECH_LANG[replyLang])) {
        if (!warnedNoVoice.current.has(replyLang)) {
          warnedNoVoice.current.add(replyLang);
          toast(STRINGS[lang].noVoice, "info");
        }
        return then?.();
      }
      setSpeakingId(entryId);
      speaker.speak(text, replyLang, SPEECH_LANG[replyLang], () => {
        setSpeakingId(null);
        then?.();
      });
    },
    [speaker, toast, lang],
  );
  // Polling reads the latest speakResult through this ref, so its timer is not restarted on every render.
  const speakRef = useRef(speakResult);
  speakRef.current = speakResult;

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
            const words = STRINGS[resultLang(result)];
            if (result.status === "awaiting_applicant") {
              setReplyTo(result);
              toast(words.staffAskedToast, "info");
            } else {
              toast(words.staffRepliedToast, "success");
            }
            if (voiceChatRef.current) speakRef.current(result, null);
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

  async function send(text: string, spoken = dictated.current) {
    const message = text.trim();
    if (!message || working) return;
    dictated.current = false;
    const target = replyTo;
    setEntries((current) => [
      ...current,
      { id: nextId++, role: "user", text: message, replyTo: target?.answer, spoken },
    ]);
    setDraft("");
    setWorking(true);
    setProgress(s.progress.start);
    const answerId = nextId++;
    let answered: GraphResult | null = null;
    try {
      // A reply continues on the model that started the thread; the server knows which.
      const result = target
        ? await api.clarify(target.thread_id, message)
        : await api.askStream(
            message,
            provider || undefined,
            (step) => setProgress(s.progress[progressKey(step)] ?? s.working),
            recentTurns(entries),
          );
      if (target) setReplyTo(null);
      setEntries((current) => [...current, { id: answerId, role: "assistant", result }]);
      answered = result;
    } catch (err) {
      // Nothing can be replied to any more: leave reply mode, so the next message is a new question.
      if (target && err instanceof ApiError && err.status === 404) expireThread(target.thread_id);
      setEntries((current) => [...current, { id: nextId++, role: "failed", text: (err as Error).message }]);
    } finally {
      setWorking(false);
      setProgress(null);
      if (!spoken) inputRef.current?.focus();
    }
    // A spoken question is answered aloud. In voice chat the microphone then opens
    // again, unless staff now have the question: their reply can take a while.
    if (answered && (spoken || voiceChatRef.current)) {
      const result = answered;
      speakResult(result, answerId, () => {
        if (voiceChatRef.current && result.status !== "awaiting_review") startListening("voicechat");
      });
    } else if (!answered && voiceChatRef.current) {
      setVoiceChat(false); // the failure is shown; do not keep listening after it
    }
  }

  // The latest send() and draft, for speech callbacks that finish after a re-render.
  const sendRef = useRef(send);
  sendRef.current = send;
  const draftRef = useRef(draft);
  draftRef.current = draft;

  function onVoiceProblem(problem: VoiceProblem, detail?: string) {
    const words = STRINGS[lang];
    if (problem === "denied") toast(words.micDenied, "error");
    else if (problem === "no-microphone") toast(words.noMicrophone, "error");
    else if (problem === "failed") toast(words.transcribeFailed(detail ?? ""), "error");
    else toast(words.heardNothing, "info");
    voiceChatRef.current = false;
    setVoiceChat(false); // a problem or silence ends voice chat instead of listening for ever
  }

  // "dictate": what is said is typed into the box, after what is already there, and
  // the applicant sends it. "voicechat": the same, but sent at the first pause.
  function startListening(mode: "dictate" | "voicechat") {
    speaker.stop();
    setSpeakingId(null);
    const before = mode === "dictate" && draftRef.current.trim() ? `${draftRef.current.trim()} ` : "";
    void recorder.start({
      hint: lang,
      silenceMs: mode === "voicechat" ? 1500 : 2000, // people pause mid-sentence; 1.2 s cut some questions short
      onPartial: (words) => setDraft(before + words),
      onFinal: (words) => {
        const question = before + words;
        if (mode === "voicechat" && voiceChatRef.current) {
          void sendRef.current(question, true);
          return;
        }
        setDraft(question);
        dictated.current = true;
        inputRef.current?.focus();
      },
      onProblem: onVoiceProblem,
    });
  }

  function toggleMic() {
    // While recording, the button finishes: the words are transcribed (and sent in voice chat).
    if (recorder.recording) return void recorder.stop();
    startListening(voiceChatRef.current ? "voicechat" : "dictate");
  }

  function toggleVoiceChat() {
    if (voiceChat) {
      voiceChatRef.current = false;
      setVoiceChat(false);
      recorder.cancel();
      speaker.stop();
      setSpeakingId(null);
      return;
    }
    api.warmup().catch(() => undefined);
    voiceChatRef.current = true;
    setVoiceChat(true);
    if (!working) startListening("voicechat");
  }

  function readAloud(result: GraphResult, entryId: number) {
    if (speakingId === entryId) {
      speaker.stop();
      setSpeakingId(null);
      return;
    }
    speakResult(result, entryId);
  }

  const micAvailable = !!voiceInfo?.transcribe;
  const listening = recorder.recording || recorder.finishing;

  return (
    <div className="chat" dir={lang === "ar" ? "rtl" : "ltr"} lang={lang}>
      <div className="messages" aria-live="polite" ref={messagesRef}>
        {loadingHistory && (
          <div className="msg msg-assistant">
            <div className="bubble bubble-assistant typing-bubble">
              <span className="typing" aria-hidden="true">
                <i />
                <i />
                <i />
              </span>
              <span className="muted">{s.loadingHistory}</span>
            </div>
          </div>
        )}

        {entries.length === 0 && !loadingHistory && (
          <div className="welcome">
            <div className="avatar avatar-lg" aria-hidden="true">
              <Logo />
            </div>
            <h2>{s.welcomeTitle}</h2>
            <p className="muted">{s.welcomeText}</p>
            <div className="suggestions">
              {s.suggestions.map((suggestion) => (
                <button key={suggestion.text} type="button" className="suggestion" dir="auto" onClick={() => send(suggestion.text)}>
                  <span className="example-tag">{suggestion.tag}</span>
                  {suggestion.text}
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
                  {entry.replyTo && (
                    <div className="reply-quote">
                      {s.replyToStaff}: “{entry.replyTo}”
                    </div>
                  )}
                  {entry.spoken && <MicIcon className="spoken-mark" />}
                  {entry.text}
                </div>
              </div>
            );
          }
          if (entry.role === "failed") {
            return (
              <div key={entry.id} className="msg msg-assistant">
                <Avatar />
                <div className="bubble bubble-assistant bubble-error" dir="auto">
                  {entry.text}
                </div>
              </div>
            );
          }
          return (
            <AssistantMessage
              key={entry.id}
              entryId={entry.id}
              result={entry.result}
              expired={!!entry.expired}
              speaking={speakingId === entry.id && speaker.speaking}
              onReadAloud={() => readAloud(entry.result, entry.id)}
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
            <div className="bubble bubble-assistant typing-bubble" aria-label={progress ?? s.working}>
              <span className="typing" aria-hidden="true">
                <i />
                <i />
                <i />
              </span>
              <span className="muted progress-text" key={progress}>
                {progress ?? s.working}
              </span>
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
            <span dir="auto">
              <strong>{s.replyingToStaff}</strong> “{replyTo.answer}”
            </span>
            <button type="button" className="link" onClick={() => setReplyTo(null)}>
              {s.cancel}
            </button>
          </div>
        )}
        <div className="chat-bar">
          <div className="segmented" role="radiogroup" aria-label={s.interfaceLanguage}>
            {(["en", "ar"] as const).map((option) => (
              <button
                key={option}
                type="button"
                role="radio"
                aria-checked={lang === option}
                lang={option}
                className={lang === option ? "seg active" : "seg"}
                onClick={() => onLangChange(option)}
              >
                {option === "en" ? "English" : "العربية"}
              </button>
            ))}
          </div>
          {providers && (
            <>
              <span className="muted">{s.model}</span>
              <div className="segmented" role="radiogroup" aria-label={s.model}>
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
          {micAvailable && (
            <button
              type="button"
              className={voiceChat ? "voice-chat-toggle active" : "voice-chat-toggle"}
              aria-pressed={voiceChat}
              title={s.voiceChatHint}
              onClick={toggleVoiceChat}
            >
              <WaveIcon />
              {voiceChat ? s.voiceChatOn : s.voiceChat}
            </button>
          )}
          {speaker.speaking && (
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => {
                speaker.stop();
                setSpeakingId(null);
              }}
            >
              {s.stopSpeaking}
            </button>
          )}
        </div>
        <div className={listening ? "composer-row listening" : "composer-row"}>
          <textarea
            ref={inputRef}
            dir="auto"
            aria-label={replyTo ? s.replyLabel : s.askLabel}
            value={draft}
            readOnly={listening}
            rows={1}
            maxLength={MAX_CHARS}
            placeholder={listening ? s.listeningPlaceholder : replyTo ? s.replyPlaceholder : s.placeholder}
            onChange={(event) => {
              setDraft(event.target.value);
              if (!event.target.value.trim()) dictated.current = false;
            }}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                send(draft);
              }
            }}
          />
          {voiceInfo && (
            <button
              type="button"
              className={recorder.recording ? "mic active" : recorder.finishing ? "mic finishing" : "mic"}
              onClick={toggleMic}
              disabled={working || recorder.finishing || !micAvailable}
              aria-pressed={recorder.recording}
              aria-label={recorder.recording ? s.micStop : s.mic}
              title={!micAvailable ? s.voiceUnavailable : recorder.recording ? s.micStop : s.mic}
              // The ring around the button follows the microphone level, so the applicant sees it hears them.
              style={{ "--level": recorder.level } as CSSProperties}
            >
              {recorder.finishing ? <span className="spinner spinner-dark" /> : <MicIcon />}
            </button>
          )}
          <button type="submit" className="send" disabled={working || !draft.trim() || listening} aria-label={s.send}>
            {working ? (
              <span className="spinner" />
            ) : (
              <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2.2" className="send-arrow">
                <path d="M5 12h14M13 6l6 6-6 6" />
              </svg>
            )}
          </button>
        </div>
        <p className="composer-note">
          {recorder.recording ? (voiceChat ? s.listeningVoiceChat : s.listeningDictate) : recorder.finishing ? s.finishingSpeech : s.note}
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
  speaking,
  onReadAloud,
  onReply,
}: {
  entryId: number;
  result: GraphResult;
  expired: boolean;
  speaking: boolean;
  onReadAloud?: () => void; // absent when the browser cannot speak
  onReply?: () => void; // absent once the applicant has replied
}) {
  // A reply is labelled in its own language, so an English answer in the Arabic
  // interface reads naturally, and the other way round.
  const s = STRINGS[resultLang(result)];
  const hasDetails = result.history.length > 0 && result.status !== "awaiting_applicant";
  if (expired) {
    return (
      <div className="msg msg-assistant">
        <Avatar />
        <div className="bubble bubble-assistant" dir="auto">
          <div className="bubble-head">
            <span className="who">{s.assistant}</span>
            <span className="badge badge-error">{s.expiredBadge}</span>
          </div>
          <p className="bubble-text">{s.expiredText}</p>
        </div>
      </div>
    );
  }
  return (
    <div className="msg msg-assistant">
      <Avatar />
      <div className={speaking ? "bubble bubble-assistant speaking" : "bubble bubble-assistant"}>
        <div className="bubble-head">
          <span className="who">{s.assistant}</span>
          <StatusBadge status={result.status} text={s.status[result.status]} />
          {result.route && <span className={`tag tag-route-${result.route}`}>{tr(s.routes, result.route)}</span>}
          {result.provider && <span className="tag tag-subtle">{tr(PROVIDER_LABELS, result.provider)}</span>}
          {onReadAloud && (
            <button
              type="button"
              className={speaking ? "read-aloud active" : "read-aloud"}
              onClick={onReadAloud}
              aria-pressed={speaking}
              aria-label={speaking ? s.stopSpeaking : s.readAloud}
              title={speaking ? s.stopSpeaking : s.readAloud}
            >
              <SpeakerIcon />
            </button>
          )}
        </div>

        {result.asked && (
          // A follow-up was completed before it was answered: show how, so a wrong guess is seen.
          <p className="understood-as" dir="auto">
            {s.understoodAs} <em>{result.question}</em>
          </p>
        )}

        {result.status === "awaiting_review" && (
          <p className="bubble-text" dir="auto">
            {s.passedToStaff(tr(s.reasons, result.review.reason))}
          </p>
        )}

        {result.status === "awaiting_applicant" ? (
          <>
            <p className="bubble-text" dir="auto">
              <strong>{s.staffAsks}</strong> {result.answer}
            </p>
            {onReply && (
              <button type="button" className="btn btn-ghost btn-sm" onClick={onReply}>
                {s.reply}
              </button>
            )}
          </>
        ) : (
          result.answer && <Answer className="bubble-text" text={withoutConfirmLine(result.answer)} />
        )}

        {result.error && <p className="alert alert-error">{result.error}</p>}
        <Warnings result={result} />
        <ReviewSummary result={result} />
        {/* The detail tabs are the technical view the assignment asks for; they stay English. */}
        {hasDetails && (
          <div dir="ltr" lang="en">
            <DetailTabs result={result} idPrefix={`m-${entryId}`} />
          </div>
        )}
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

function MicIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
    </svg>
  );
}

function SpeakerIcon() {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M11 5 6 9H3v6h3l5 4z" />
      <path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13" />
    </svg>
  );
}

function WaveIcon() {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <path d="M4 10v4M8 7v10M12 4v16M16 7v10M20 10v4" />
    </svg>
  );
}
