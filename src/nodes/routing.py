"""Nodes for input checks, routing and the non-retrieval replies (Task 8).

Every node takes the state, returns only the fields it changes, and appends
one Step to `history` for the UI.
"""

import json
import time

from langchain_core.language_models import BaseChatModel

from src.language import ARABIC, detect_language, western_digits
from src.llm.client import LLMError, ask, ask_json
from src.prompts import templates
from src.schemas import (
    Complexity,
    DataSource,
    EscalationReason,
    GraphState,
    Intent,
    Node,
    ReviewAction,
    ReviewStatus,
    Route,
    Step,
    WorkflowStatus,
)
from src.security.validation import check_question

# The route and data source follow from the intent (ARCHITECTURE.md, section 5).
ROUTES = {
    Intent.ADMISSIONS: (Route.RETRIEVE, DataSource.KNOWLEDGE_BASE),
    Intent.CONVERSATION: (Route.CONVERSE, DataSource.NONE),
    Intent.OUT_OF_SCOPE: (Route.OUT_OF_SCOPE, DataSource.NONE),
    Intent.ESCALATION: (Route.HUMAN_REVIEW, DataSource.HUMAN),
}

KNOWN_DOC_IDS = {doc_id.strip() for doc_id in templates.DOC_IDS.split(",")}


def step(node: Node, summary: str, started: float) -> list[Step]:
    return [Step(node=node, summary=summary, duration_ms=round((time.perf_counter() - started) * 1000, 1))]


def validate_input(state: GraphState, max_chars: int) -> dict:
    started = time.perf_counter()
    # Detected here too, so a refused question gets its fixed reply in the right language.
    language = detect_language(state["question"])
    problem = check_question(state["question"], max_chars)
    if problem:
        return {
            "language": language,
            "status": WorkflowStatus.INVALID_INPUT,
            "error": problem,
            "history": step(Node.VALIDATE_INPUT, f"invalid: {problem}", started),
        }
    return {"language": language, "history": step(Node.VALIDATE_INPUT, f"valid, language={language}", started)}


def _english_question(reply: dict, question: str, language: str) -> str:
    """The question in English, for search and the code checks.

    An Arabic question is translated by the classifier in the same call, so Arabic
    costs no extra model call. A missing translation is an error (decision D3):
    searching the English index with Arabic words would find the wrong documents.
    """
    if language != ARABIC:
        return question
    translation = reply.get("english_question")
    if not isinstance(translation, str) or not translation.strip():
        raise LLMError(f"The classifier did not translate the Arabic question: {reply}")
    return western_digits(" ".join(translation.split()))


def classify(state: GraphState, llm: BaseChatModel) -> dict:
    started = time.perf_counter()
    # Detected again: after a clarification (D15) the run starts here, with new words.
    language = detect_language(state["question"])
    prompt = templates.for_language(templates.CLASSIFY, language)
    reply = ask_json(llm, prompt, templates.data_block("question", state["question"]))
    try:
        intent = Intent(reply.get("intent"))
        complexity = Complexity(reply.get("complexity") or Complexity.SIMPLE)
    except ValueError as error:
        # Decision D3: a bad model value is an error, not a guessed route.
        raise LLMError(f"The classifier returned an unknown value: {reply}") from error

    route, data_source = ROUTES[intent]
    english_question = _english_question(reply, state["question"], language)
    given = reply.get("doc_hints")
    hints = [h for h in given if isinstance(h, str) and h in KNOWN_DOC_IDS] if isinstance(given, list) else []
    update = {
        "intent": intent,
        "complexity": complexity,
        "data_source": data_source,
        "route": route,
        "doc_hints": hints if intent == Intent.ADMISSIONS else [],
        "search_query": english_question,
        "language": language,
        "english_question": english_question,
        "history": step(Node.CLASSIFY, f"route={route}, complexity={complexity}, language={language}", started),
    }
    if intent == Intent.ESCALATION:
        try:
            reason = EscalationReason(reply.get("escalation_reason"))
        except ValueError:
            reason = EscalationReason.STAFF_REFERRAL
        update["review"] = {**state["review"], "reason": reason}
    return update


def converse(state: GraphState, llm: BaseChatModel) -> dict:
    started = time.perf_counter()
    language = state.get("language", "en")
    prompt = templates.for_language(templates.CONVERSE, language)
    text = ask(llm, prompt, templates.data_block("question", state["question"]))
    kind, answer = _small_talk(text, language)
    return {"final_answer": answer, "history": step(Node.CONVERSE, f"replied ({kind})", started)}


def _small_talk(text: str, language: str) -> tuple[str, str]:
    """The kind CONVERSE named and the reply to send.

    A known kind gets its fixed reply; "other" gets the model's own reply. A reply
    that is not the expected JSON is sent as it is, as before this format existed.
    """
    start = text.find("{")
    try:
        reply = json.JSONDecoder().raw_decode(text, start)[0] if start >= 0 else None
    except json.JSONDecodeError:
        reply = None
    if not isinstance(reply, dict):
        return "other", text
    kind = str(reply.get("kind", "other"))
    fixed = templates.small_talk_reply(kind, language)
    if fixed:
        return kind, fixed
    written = str(reply.get("reply") or "").strip()
    # "other" without a reply of its own: say what the assistant can do.
    return "other", written or templates.small_talk_reply("capabilities", language)


def out_of_scope_reply(state: GraphState) -> dict:
    started = time.perf_counter()
    arabic = state.get("language", "en") == ARABIC
    if state["status"] == WorkflowStatus.INVALID_INPUT:
        reply = templates.INVALID_INPUT_REPLY_ARABIC if arabic else templates.INVALID_INPUT_REPLY
        answer = reply.format(reason=state["error"])
    else:
        answer = templates.fixed_reply(templates.OUT_OF_SCOPE_REPLY, state.get("language", "en"))
    return {"final_answer": answer, "history": step(Node.OUT_OF_SCOPE_REPLY, "fixed reply", started)}


def human_review(state: GraphState) -> dict:
    """Mark the run as waiting for a reviewer.

    The checkpointer saves this state; the next node, review_decision
    (src/human_loop/review.py), pauses the graph with interrupt() (Task 12).
    """
    started = time.perf_counter()
    reason = state["review"]["reason"]
    if reason is None:
        evaluation = state["evaluation"]
        if evaluation and evaluation["passed"]:
            reason = EscalationReason.NEEDS_CONFIRMATION
        else:
            reason = EscalationReason.INSUFFICIENT_EVIDENCE
    actions = [ReviewAction.EDIT, ReviewAction.REJECT, ReviewAction.CLARIFY]
    if state["draft_answer"]:
        actions.insert(0, ReviewAction.APPROVE)
    return {
        "review": {"status": ReviewStatus.PENDING, "reason": reason, "allowed_actions": actions, "decision": None},
        "status": WorkflowStatus.AWAITING_REVIEW,
        "final_answer": "",
        "history": step(Node.HUMAN_REVIEW, f"pending: {reason}", started),
    }


def finalize(state: GraphState) -> dict:
    started = time.perf_counter()
    if state["status"] == WorkflowStatus.INVALID_INPUT:
        return {"history": step(Node.FINALIZE, "invalid input", started)}
    if state["status"] in (WorkflowStatus.RESOLVED_BY_REVIEWER, WorkflowStatus.DECLINED):
        # The reviewer already chose the answer and the outcome (Task 12).
        return {"history": step(Node.FINALIZE, state["status"], started)}
    answer = state["final_answer"] or state["draft_answer"]
    return {
        "final_answer": answer,
        "status": WorkflowStatus.ANSWERED,
        "history": step(Node.FINALIZE, "answered", started),
    }
