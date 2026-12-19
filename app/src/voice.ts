// Voice for the applicant chat.
//
// - Listening: the microphone is recorded here as 16 kHz WAV and sent to our own
//   server (POST /api/voice/transcribe, Whisper in src/speech.py). While the
//   applicant speaks, the recording so far is sent again every PARTIAL_MS, so the
//   words appear in the message box as they are said. Recording stops by itself
//   after a pause. The audio never leaves our server. (The browser's own
//   SpeechRecognition was tried first: Chrome and Edge returned no text for clear
//   speech, and Firefox does not have it.)
// - Speaking: the browser's own voice for the language if it has one (Edge has
//   natural Arabic voices), otherwise our server's Piper voice (POST /api/voice/speak).

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";

const RATE = 16_000; // what Whisper expects
const PARTIAL_MS = 600; // how often the words so far are transcribed while recording
const NO_SPEECH_MS = 8_000; // give up when nothing is said for this long
const MAX_RECORDING_MS = 60_000;
const SPEECH_LEVEL = 0.015; // RMS level above which the microphone hears speech

export type VoiceProblem = "denied" | "no-microphone" | "no-speech" | "failed";
export type VoiceLang = "en" | "ar";

// --- Recording ---------------------------------------------------------------------------

// Average the microphone's samples (usually 48 kHz) down to 16 kHz.
function resample(input: Float32Array, fromRate: number): Float32Array {
  if (fromRate === RATE) return input;
  const ratio = fromRate / RATE;
  const output = new Float32Array(Math.floor(input.length / ratio));
  for (let i = 0; i < output.length; i++) {
    const start = Math.floor(i * ratio);
    const end = Math.min(input.length, Math.floor((i + 1) * ratio));
    let sum = 0;
    for (let j = start; j < end; j++) sum += input[j];
    output[i] = sum / Math.max(1, end - start);
  }
  return output;
}

// 16-bit mono WAV, the format src/speech.py reads.
function toWav(samples: Float32Array): Blob {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const text = (offset: number, value: string) => [...value].forEach((c, i) => view.setUint8(offset + i, c.charCodeAt(0)));
  text(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  text(8, "WAVE");
  text(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, RATE, true);
  view.setUint32(28, RATE * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  text(36, "data");
  view.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }
  return new Blob([buffer], { type: "audio/wav" });
}

export interface RecordOptions {
  hint: VoiceLang; // the interface language; Whisper detects the spoken one itself
  silenceMs: number; // stop after a pause this long once speech was heard
  onPartial: (text: string) => void; // the words so far, while recording
  onFinal: (text: string, language: VoiceLang) => void;
  onProblem: (problem: VoiceProblem, detail?: string) => void;
}

interface Session {
  stream: MediaStream;
  context: AudioContext;
  processor: ScriptProcessorNode;
  chunks: Float32Array[];
  rate: number;
  started: number;
  lastSpeech: number;
  heardSpeech: boolean;
  sentLength: number; // samples covered by the last partial transcription
  lastText: string; // the last partial transcription
  partialBusy: boolean;
  timer: number;
  finished: boolean;
  options: RecordOptions;
}

function allAudio(session: Session): Float32Array {
  const length = session.chunks.reduce((sum, chunk) => sum + chunk.length, 0);
  const joined = new Float32Array(length);
  let offset = 0;
  for (const chunk of session.chunks) {
    joined.set(chunk, offset);
    offset += chunk.length;
  }
  return resample(joined, session.rate);
}

export function useRecorder() {
  const [recording, setRecording] = useState(false);
  const [finishing, setFinishing] = useState(false); // stopped, final text on its way
  const [level, setLevel] = useState(0);
  const session = useRef<Session | null>(null);

  const release = (current: Session) => {
    window.clearInterval(current.timer);
    current.processor.disconnect();
    current.stream.getTracks().forEach((track) => track.stop());
    current.context.close().catch(() => undefined);
  };

  /** Stop recording and transcribe everything that was said. */
  const stop = useCallback(async () => {
    const current = session.current;
    if (!current || current.finished) return;
    current.finished = true;
    session.current = null;
    release(current);
    setRecording(false);
    setLevel(0);
    const audio = allAudio(current);
    // Transcribed even when the level never rose: a quiet microphone can still carry words.
    if (audio.length < RATE / 4) return current.options.onProblem("no-speech");
    setFinishing(true);
    try {
      const result = await api.transcribe(toWav(audio), current.options.hint, false);
      if (result.text.trim()) current.options.onFinal(result.text.trim(), result.language);
      else current.options.onProblem("no-speech");
    } catch (error) {
      current.options.onProblem("failed", (error as Error).message);
    } finally {
      setFinishing(false);
    }
  }, []);

  /** Stop without transcribing (the applicant cancelled, or the page closes). */
  const cancel = useCallback(() => {
    const current = session.current;
    if (!current) return;
    current.finished = true;
    session.current = null;
    release(current);
    setRecording(false);
    setLevel(0);
  }, []);

  const start = useCallback(
    async (options: RecordOptions) => {
      cancel();
      if (!navigator.mediaDevices?.getUserMedia) return options.onProblem("no-microphone");
      let stream: MediaStream;
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        });
      } catch (error) {
        const name = (error as DOMException).name;
        return options.onProblem(name === "NotAllowedError" || name === "SecurityError" ? "denied" : "no-microphone");
      }
      const context = new AudioContext();
      const source = context.createMediaStreamSource(stream);
      // ScriptProcessor is old but works in every browser without a separate worklet file.
      const processor = context.createScriptProcessor(4096, 1, 1);
      const now = performance.now();
      const current: Session = {
        stream, context, processor, chunks: [], rate: context.sampleRate, started: now, lastSpeech: now,
        heardSpeech: false, sentLength: 0, lastText: "", partialBusy: false, timer: 0, finished: false, options,
      };

      processor.onaudioprocess = (event) => {
        if (current.finished) return;
        const samples = new Float32Array(event.inputBuffer.getChannelData(0));
        current.chunks.push(samples);
        let sum = 0;
        for (const s of samples) sum += s * s;
        const rms = Math.sqrt(sum / samples.length);
        setLevel(Math.min(1, rms * 12));
        if (rms > SPEECH_LEVEL) {
          current.lastSpeech = performance.now();
          current.heardSpeech = true;
        }
      };
      source.connect(processor);
      processor.connect(context.destination); // needed for onaudioprocess; the output is silent

      current.timer = window.setInterval(() => {
        const elapsed = performance.now() - current.started;
        const quiet = performance.now() - current.lastSpeech;
        if ((current.heardSpeech && quiet > options.silenceMs) || elapsed > MAX_RECORDING_MS) return void stop();
        if (!current.heardSpeech && elapsed > NO_SPEECH_MS) return void stop();
        // The words so far, for the message box. One request at a time, and only for new audio.
        const total = current.chunks.reduce((sum, chunk) => sum + chunk.length, 0);
        // Under about a second, Whisper cannot tell Arabic from English and may write the wrong script.
        if (elapsed < 1200 || current.partialBusy || total === current.sentLength) return;
        current.partialBusy = true;
        current.sentLength = total;
        api
          .transcribe(toWav(allAudio(current)), options.hint, true)
          .then((result) => {
            const words = result.text.trim();
            if (current.finished || !words) return;
            if (words !== current.lastText) {
              // New words are speech too, whatever the level meter said.
              current.lastText = words;
              current.heardSpeech = true;
              current.lastSpeech = Math.max(current.lastSpeech, performance.now() - PARTIAL_MS);
            }
            options.onPartial(words);
          })
          .catch(() => undefined) // the final transcription reports a real failure
          .finally(() => {
            current.partialBusy = false;
          });
      }, PARTIAL_MS);

      session.current = current;
      setRecording(true);
    },
    [cancel, stop],
  );

  useEffect(() => cancel, [cancel]); // leaving the page stops the microphone
  return { recording, finishing, level, start, stop, cancel };
}

// --- Speaking --------------------------------------------------------------------------

// What is read aloud: the answer without citation markers, Markdown or list signs,
// with currency codes said as words.
export function speakableText(text: string, lang: VoiceLang): string {
  const words = lang === "ar" ? { USD: "دولار", EGP: "جنيه" } : { USD: "US dollars", EGP: "Egyptian pounds" };
  return text
    .replace(/\[\d+(?:\s*,\s*\d+)*\]/g, "")
    .replace(/\*\*(.+?)\*\*/g, "$1")
    .replace(/^\s*(?:[*•-]|\d+[.)])\s+/gm, "")
    .replace(/https?:\/\/\S+/g, "")
    .replace(/\bUSD\b/g, words.USD)
    .replace(/\bEGP\b/g, words.EGP)
    .replace(/[ \t]+/g, " ")
    .trim();
}

// Sentences of at most about 180 characters, so the first one starts sooner and
// Chrome does not stop a long utterance after about 15 seconds.
export function sentences(text: string): string[] {
  const parts = text.match(/[^.!?؟\n]+[.!?؟]*|\n+/g) ?? [];
  const pieces: string[] = [];
  for (const raw of parts) {
    let part = raw.trim();
    while (part.length > 180) {
      const cut = Math.max(part.lastIndexOf(",", 180), part.lastIndexOf("،", 180), part.lastIndexOf(" ", 180));
      const at = cut > 60 ? cut + 1 : 180;
      pieces.push(part.slice(0, at).trim());
      part = part.slice(at).trim();
    }
    if (part) pieces.push(part);
  }
  return pieces;
}

const canSpeakInBrowser = () => typeof window !== "undefined" && "speechSynthesis" in window;

// The best browser voice for a language: the exact dialect first, then natural online voices.
function browserVoice(voices: SpeechSynthesisVoice[], lang: string): SpeechSynthesisVoice | undefined {
  const tag = (voice: SpeechSynthesisVoice) => voice.lang.toLowerCase().replace("_", "-");
  const base = lang.split("-")[0].toLowerCase();
  const score = (voice: SpeechSynthesisVoice) =>
    (tag(voice) === lang.toLowerCase() ? 2 : 0) + (/natural|online|google/i.test(voice.name) ? 1 : 0);
  return voices.filter((voice) => tag(voice).startsWith(base)).sort((a, b) => score(b) - score(a))[0];
}

export function useSpeaker(serverVoices: string[]) {
  const [speaking, setSpeaking] = useState(false);
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const run = useRef(0); // stops callbacks of a reading that was stopped
  const audio = useRef<HTMLAudioElement | null>(null);

  // The browser's voice list arrives after the page loads.
  useEffect(() => {
    if (!canSpeakInBrowser()) return;
    const load = () => setVoices(window.speechSynthesis.getVoices());
    load();
    window.speechSynthesis.addEventListener("voiceschanged", load);
    return () => window.speechSynthesis.removeEventListener("voiceschanged", load);
  }, []);

  const stop = useCallback(() => {
    run.current += 1;
    if (canSpeakInBrowser()) window.speechSynthesis.cancel();
    audio.current?.pause();
    audio.current = null;
    setSpeaking(false);
  }, []);

  useEffect(() => stop, [stop]);

  const canSpeak = useCallback(
    (lang: VoiceLang, speechLang: string) => !!browserVoice(voices, speechLang) || serverVoices.includes(lang),
    [voices, serverVoices],
  );

  /** Read text aloud; onDone runs after the last sentence, but not when stopped. */
  const speak = useCallback(
    (text: string, lang: VoiceLang, speechLang: string, onDone?: () => void) => {
      stop();
      const mine = run.current;
      const pieces = sentences(speakableText(text, lang));
      if (!pieces.length) return onDone?.();
      const finish = () => {
        if (mine !== run.current) return;
        setSpeaking(false);
        onDone?.();
      };
      const voice = browserVoice(voices, speechLang);
      setSpeaking(true);

      if (voice) {
        pieces.forEach((piece, index) => {
          const utterance = new SpeechSynthesisUtterance(piece);
          utterance.voice = voice;
          utterance.lang = voice.lang;
          utterance.rate = 1.05;
          if (index === pieces.length - 1) utterance.onend = finish;
          utterance.onerror = (event) => {
            if (event.error !== "interrupted" && event.error !== "canceled") finish();
          };
          window.speechSynthesis.speak(utterance); // queued: the first sentence starts at once
        });
        return;
      }

      if (!serverVoices.includes(lang)) return finish();
      // Our server's voice: each sentence is fetched while the one before it plays.
      const fetchPiece = (index: number) => (index < pieces.length ? api.speak(pieces[index], lang) : null);
      const playFrom = async (index: number, next: Promise<Blob> | null) => {
        if (!next || mine !== run.current) return finish();
        let blob: Blob;
        try {
          blob = await next;
        } catch {
          return finish();
        }
        if (mine !== run.current) return;
        const following = fetchPiece(index + 1);
        const url = URL.createObjectURL(blob);
        const player = new Audio(url);
        audio.current = player;
        player.onended = () => {
          URL.revokeObjectURL(url);
          void playFrom(index + 1, following);
        };
        player.onerror = () => {
          URL.revokeObjectURL(url);
          finish();
        };
        player.play().catch(() => finish());
      };
      void playFrom(0, fetchPiece(0));
    },
    [voices, serverVoices, stop],
  );

  return { speaking, speak, stop, canSpeak };
}
