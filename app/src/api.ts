// Client for the FastAPI service (src/api/app.py, ARCHITECTURE.md section 9).
// The reviewer key is passed in by the caller from what the reviewer typed;
// it is never stored here or in the browser's storage. The applicant's session
// is an HttpOnly cookie that the browser sends itself (credentials: "include");
// this code never sees it.

import type { DecisionInput, GraphResult, HistoryItem, ProvidersInfo, Step, StreamEvent } from "./types";

const BASE = (import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(BASE + path, {
      ...init,
      credentials: "include",
      headers: { "Content-Type": "application/json", ...init.headers },
    });
  } catch {
    throw new ApiError(0, `Cannot reach the API at ${BASE}. Is it running?`);
  }
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      // A body the API refuses as malformed or too long comes back as a list of problems.
      detail = Array.isArray(body.detail)
        ? body.detail.map((problem: { msg?: string }) => problem.msg ?? "Invalid request").join(". ")
        : String(body.detail);
    } catch {
      // keep the status text
    }
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

const thread = (id: string) => encodeURIComponent(id);

async function errorDetail(response: Response): Promise<string> {
  try {
    const body = await response.json();
    return Array.isArray(body.detail)
      ? body.detail.map((problem: { msg?: string }) => problem.msg ?? "Invalid request").join(". ")
      : String(body.detail);
  } catch {
    return response.statusText;
  }
}

// POST /api/questions/stream: the server writes one JSON object per line as each
// step of the graph finishes, then the result. onStep sees every step on arrival.
async function askStream(question: string, provider: string | undefined, onStep: (step: Step) => void): Promise<GraphResult> {
  let response: Response;
  try {
    response = await fetch(`${BASE}/api/questions/stream`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, provider }),
    });
  } catch {
    throw new ApiError(0, `Cannot reach the API at ${BASE}. Is it running?`);
  }
  if (!response.ok || !response.body) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      detail = Array.isArray(body.detail)
        ? body.detail.map((problem: { msg?: string }) => problem.msg ?? "Invalid request").join(". ")
        : String(body.detail);
    } catch {
      // keep the status text
    }
    throw new ApiError(response.status, detail);
  }

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffered = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (value) buffered += value;
    const lines = buffered.split("\n");
    buffered = done ? "" : (lines.pop() ?? "");
    for (const line of lines) {
      if (!line.trim()) continue;
      const event = JSON.parse(line) as StreamEvent;
      if (event.type === "step") onStep(event.step);
      else if (event.type === "result") return event.result;
      else throw new ApiError(500, event.message);
    }
    if (done) throw new ApiError(0, "The connection to the API closed before the answer arrived. Please try again.");
  }
}

export const api = {
  providers: () => call<ProvidersInfo>("/api/providers"),

  ask: (question: string, provider?: string) =>
    call<GraphResult>("/api/questions", { method: "POST", body: JSON.stringify({ question, provider }) }),

  askStream,

  // Voice (src/speech.py): what the server offers, speech to text, and text to speech.
  voiceStatus: () => call<{ transcribe: boolean; voices: string[] }>("/api/voice"),

  transcribe: async (wav: Blob, hint: "en" | "ar", partial: boolean) => {
    let response: Response;
    try {
      response = await fetch(`${BASE}/api/voice/transcribe?hint=${hint}&partial=${partial}`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "audio/wav" },
        body: wav,
      });
    } catch {
      throw new ApiError(0, `Cannot reach the API at ${BASE}. Is it running?`);
    }
    if (!response.ok) throw new ApiError(response.status, await errorDetail(response));
    return (await response.json()) as { text: string; language: "en" | "ar" };
  },

  speak: async (text: string, language: "en" | "ar") => {
    const response = await fetch(`${BASE}/api/voice/speak`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, language }),
    });
    if (!response.ok) throw new ApiError(response.status, await errorDetail(response));
    return response.blob();
  },

  // Loads the local model on the server, so the first question is not slowed down by it.
  warmup: () => call<{ started: boolean }>("/api/warmup", { method: "POST" }),

  get: (threadId: string) => call<GraphResult>(`/api/questions/${thread(threadId)}`),

  clarify: (threadId: string, reply: string) =>
    call<GraphResult>(`/api/questions/${thread(threadId)}/clarification`, {
      method: "POST",
      body: JSON.stringify({ reply }),
    }),

  reviews: (key: string) => call<GraphResult[]>("/api/reviews", { headers: { "X-Reviewer-Key": key } }),

  decide: (key: string, threadId: string, decision: DecisionInput) =>
    call<GraphResult>(`/api/reviews/${thread(threadId)}/decision`, {
      method: "POST",
      headers: { "X-Reviewer-Key": key },
      body: JSON.stringify(decision),
    }),

  // Accounts and saved history (decision D18, proposed)
  me: () => call<{ username: string | null }>("/api/auth/me"),

  register: (username: string, password: string) =>
    call<{ username: string }>("/api/auth/register", { method: "POST", body: JSON.stringify({ username, password }) }),

  login: (username: string, password: string) =>
    call<{ username: string }>("/api/auth/login", { method: "POST", body: JSON.stringify({ username, password }) }),

  logout: () => call<{ username: null }>("/api/auth/logout", { method: "POST" }),

  history: () => call<HistoryItem[]>("/api/history"),

  deleteHistory: () => call<{ deleted: number }>("/api/history", { method: "DELETE" }),
};
