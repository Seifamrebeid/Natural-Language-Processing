// Readable names for the values in src/schemas.py.

import type { WorkflowStatus } from "./types";

export const STATUS_LABELS: Record<WorkflowStatus, string> = {
  running: "Working",
  answered: "Answered",
  awaiting_review: "Waiting for staff",
  awaiting_applicant: "Staff asked a question",
  resolved_by_reviewer: "Answered by staff",
  declined: "Referred to admissions",
  invalid_input: "Not accepted",
  error: "Error",
};

export const ROUTE_LABELS: Record<string, string> = {
  retrieve: "Knowledge-base search",
  converse: "Conversation",
  out_of_scope: "Out of scope",
  human_review: "Human review",
};

export const REASON_LABELS: Record<string, string> = {
  complaint: "Complaint",
  exception_request: "Exception request",
  individual_eligibility: "Individual eligibility",
  staff_referral: "Staff case",
  insufficient_evidence: "Not enough evidence",
  needs_confirmation: "Source needs confirmation",
};

export const NODE_LABELS: Record<string, string> = {
  validate_input: "Validate input",
  classify: "Classify question",
  retrieve: "Search knowledge base",
  generate: "Draft answer",
  evaluate: "Check answer",
  refine_query: "Refine search",
  human_review: "Hand to staff",
  review_decision: "Staff decision",
  await_clarification: "Applicant reply",
  converse: "Conversation reply",
  out_of_scope_reply: "Out-of-scope reply",
  finalize: "Finalize",
};

export const PROVIDER_LABELS: Record<string, string> = {
  ollama: "Local",
  gemini: "Gemini",
};

// The model ends answers with this sentence, in English or in Arabic
// (src/prompts/templates.py). The chat shows the same advice once under the
// message box instead of on every answer.
const CONFIRM_SENTENCE = /\s*Please confirm with AASTMT \(19838, www\.aast\.edu\)\.?\s*$/i;
const CONFIRM_SENTENCE_ARABIC = /\s*يرجى التأكد من الأكاديمية\s*\(19838\s*[،,]\s*www\.aast\.edu\)\s*\.?\s*$/;
export const withoutConfirmLine = (text: string) =>
  text.replace(CONFIRM_SENTENCE, "").replace(CONFIRM_SENTENCE_ARABIC, "");

export const label =(labels: Record<string, string>, value: string | null) =>
  value ? (labels[value] ?? value.replaceAll("_", " ")) : "—";
