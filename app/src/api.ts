// Client for the FastAPI service (src/api/app.py, ARCHITECTURE.md section 9).
// The reviewer key is passed in by the caller from what the reviewer typed;
// it is never stored here or in the browser's storage. The applicant's session
// is an HttpOnly cookie that the browser sends itself (credentials: "include");
// this code never sees it.

import type { DecisionInput, GraphResult, HistoryItem, Language, ProvidersInfo } from "./types";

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

export const api = {
  providers: () => call<ProvidersInfo>("/api/providers"),

  ask: (question: string, provider?: string, language: Language = "en") =>
    call<GraphResult>("/api/questions", { method: "POST", body: JSON.stringify({ question, provider, language }) }),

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
