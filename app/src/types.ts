// Mirrors GraphResult and its parts in src/schemas.py. Keep the two in step.

export type WorkflowStatus =
  | "running"
  | "answered"
  | "awaiting_review"
  | "awaiting_applicant"
  | "resolved_by_reviewer"
  | "declined"
  | "invalid_input"
  | "error";

export type ReviewAction = "approve" | "edit" | "reject" | "clarify";

export interface SourceRef {
  doc_id: string;
  title: string;
  section: string;
  source_pages: string;
  version: string;
  needs_confirmation: boolean;
}

export interface Evaluation {
  score: number;
  retrieval_relevant: boolean;
  grounded: boolean;
  passed: boolean;
  reason: string;
}

export interface Step {
  node: string;
  summary: string;
  duration_ms: number;
}

export interface ReviewDecision {
  action: ReviewAction;
  reviewer_role: string;
  note?: string;
  edited_answer?: string;
  clarification_question?: string;
}

export interface ReviewState {
  status: string;
  reason: string | null;
  allowed_actions: ReviewAction[];
  decision: ReviewDecision | null;
}

// One earlier exchange, sent with a new question so a follow-up can be understood (D21).
export interface Turn {
  question: string;
  answer: string;
}

export interface GraphResult {
  thread_id: string;
  question: string; // the question the graph answered: a follow-up is completed first (D21)
  asked?: string; // what the applicant typed, when that differs from `question`
  language?: "en" | "ar"; // the language of the question and its answer (older saved chats have none)
  status: WorkflowStatus;
  intent: string | null;
  complexity: string | null;
  route: string | null;
  answer: string;
  draft_answer: string; // filled only for reviewers
  sources: SourceRef[];
  warnings: string[];
  evaluation: Evaluation | null;
  retry_count: number;
  refined_queries: string[];
  review: ReviewState;
  history: Step[];
  error: string | null;
  provider?: string; // added by the API: which model answered ("ollama" or "gemini")
}

// One saved chat message of a signed-in applicant (GET /api/history).
export interface HistoryItem {
  id: number;
  thread_id: string;
  role: "user" | "assistant";
  text: string | null; // what the applicant typed (user messages)
  reply_to: string | null; // the staff question this message answers, if any
  result: GraphResult | null; // the applicant's view of the reply (assistant messages)
  expired?: boolean; // a run that was waiting for staff was lost when the server restarted
  created_at: string;
}

// One line of POST /api/questions/stream.
export type StreamEvent =
  | { type: "step"; step: Step }
  | { type: "result"; result: GraphResult }
  | { type: "error"; message: string };

export interface ProvidersInfo {
  default: string;
  available: string[];
  models: Record<string, string>;
}

// What the reviewer sends; the server adds reviewer_role itself.
export interface DecisionInput {
  action: ReviewAction;
  note?: string;
  edited_answer?: string;
  clarification_question?: string;
}
