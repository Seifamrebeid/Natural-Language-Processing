"""Human-in-the-loop pause and resume (Task 12).

`human_review` (src/nodes/routing.py) marks a run pending and the checkpointer
saves that. The next node, `review_decision`, calls LangGraph's interrupt(), so
the run stops there until `resume()` in src/graph/workflow.py sends a
ReviewDecision. A `clarify` decision sends the run to `await_clarification`,
which pauses again until the applicant replies (decision D15).

interrupt() works by re-running the node from the top when the graph resumes,
so nothing before the interrupt() call may have side effects.
"""

import time

from langgraph.types import interrupt

from src.nodes.routing import step
from src.prompts import templates
from src.schemas import (
    GraphState,
    Node,
    ReviewAction,
    ReviewDecision,
    ReviewState,
    ReviewStatus,
    UserRole,
    WorkflowStatus,
)
from src.security.validation import check_question


class ReviewError(ValueError):
    """A review decision or applicant reply that cannot be applied."""


def check_decision(decision: ReviewDecision, review: ReviewState) -> str | None:
    """Return why a decision is refused, or None when it can be applied."""
    if decision.get("reviewer_role") != UserRole.REVIEWER:
        return "Only the reviewer role can act on a review."  # role-based access control
    try:
        action = ReviewAction(decision.get("action"))
    except ValueError:
        return f"Unknown review action: {decision.get('action')!r}."
    if action not in review["allowed_actions"]:
        return f"'{action}' is not allowed here; allowed: {', '.join(review['allowed_actions'])}."
    if action == ReviewAction.EDIT and not (decision.get("edited_answer") or "").strip():
        return "An edit needs the corrected answer."
    if action == ReviewAction.CLARIFY and not (decision.get("clarification_question") or "").strip():
        return "A clarification needs the question to ask the applicant."
    return None


def check_applicant_reply(reply: str, max_chars: int) -> str | None:
    """The applicant's reply is untrusted input, checked like a new question."""
    return check_question(reply, max_chars)


def review_decision(state: GraphState) -> dict:
    """Pause for a reviewer, then apply their decision."""
    review = state["review"]
    decision: ReviewDecision = interrupt({
        "kind": "review",
        "reason": review["reason"],
        "allowed_actions": review["allowed_actions"],
        "draft_answer": state["draft_answer"],
    })
    started = time.perf_counter()
    problem = check_decision(decision, review)
    if problem:
        # resume() checks first, so this only happens if the graph is driven directly.
        raise ReviewError(problem)

    action = ReviewAction(decision["action"])
    if action == ReviewAction.APPROVE:
        answer, review_status, status = state["draft_answer"], ReviewStatus.APPROVED, WorkflowStatus.RESOLVED_BY_REVIEWER
    elif action == ReviewAction.EDIT:
        answer, review_status, status = decision["edited_answer"].strip(), ReviewStatus.EDITED, WorkflowStatus.RESOLVED_BY_REVIEWER
    elif action == ReviewAction.REJECT:
        answer = templates.fixed_reply(templates.REVIEW_DECLINED_REPLY, state.get("language", "en"))
        review_status, status = ReviewStatus.REJECTED, WorkflowStatus.DECLINED
    else:  # CLARIFY: the reviewer's question is what the applicant sees next
        answer = decision["clarification_question"].strip()
        review_status, status = ReviewStatus.CLARIFICATION_REQUESTED, WorkflowStatus.AWAITING_APPLICANT

    return {
        "review": {**review, "status": review_status, "decision": decision},
        "status": status,
        "final_answer": answer,
        "history": step(Node.REVIEW_DECISION, f"reviewer: {action}", started),
    }


def await_clarification(state: GraphState) -> dict:
    """Pause until the applicant answers the reviewer, then start the question again.

    The reply is added to `question` because it is the applicant's own words
    (decision D2 only forbids overwriting it with a model rewrite). Every field
    of the previous attempt is reset so the new pass is judged on its own.
    """
    clarification = state["final_answer"]
    reply: str = interrupt({"kind": "clarification", "question": clarification})
    started = time.perf_counter()
    question = f'{state["question"]}\n\nReviewer asked: "{clarification}"\nApplicant replied: {reply.strip()}'
    return {
        "question": question,
        "intent": None, "complexity": None, "data_source": None, "route": None, "doc_hints": [],
        "english_question": "", "search_query": "", "documents": [], "draft_answer": "", "final_answer": "",
        "sources": [], "warnings": [], "evaluation": None, "retry_count": 0,
        "review": {"status": ReviewStatus.NOT_REQUIRED, "reason": None, "allowed_actions": [], "decision": None},
        "status": WorkflowStatus.RUNNING, "error": None,
        "history": step(Node.AWAIT_CLARIFICATION, "applicant replied", started),
    }
