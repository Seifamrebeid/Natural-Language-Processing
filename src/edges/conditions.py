"""Conditional edges: each reads the state and names the next node
(ARCHITECTURE.md, section 4)."""

from src.schemas import GraphState, Language, Node, ReviewAction, Route, WorkflowStatus


def after_validation(state: GraphState) -> str:
    if state["status"] == WorkflowStatus.INVALID_INPUT:
        return Node.OUT_OF_SCOPE_REPLY
    if state.get("language") == Language.ARABIC:
        return Node.TRANSLATE_INPUT  # the rest of the graph works in English (decision D19)
    return Node.CLASSIFY


def after_translation(state: GraphState) -> str:
    if state["status"] == WorkflowStatus.INVALID_INPUT:  # the translation failed its number check
        return Node.OUT_OF_SCOPE_REPLY
    return Node.CLASSIFY


def route_question(state: GraphState) -> str:
    return {
        Route.RETRIEVE: Node.RETRIEVE,
        Route.CONVERSE: Node.CONVERSE,
        Route.OUT_OF_SCOPE: Node.OUT_OF_SCOPE_REPLY,
        Route.HUMAN_REVIEW: Node.HUMAN_REVIEW,
    }[state["route"]]


def after_retrieval(state: GraphState, max_retries: int) -> str:
    if state["documents"]:
        return Node.GENERATE
    return _retry_or_review(state, max_retries)


def after_evaluation(state: GraphState, max_retries: int) -> str:
    if state["evaluation"]["passed"]:
        if any(source["needs_confirmation"] for source in state["sources"]):
            return Node.HUMAN_REVIEW  # decision D13
        return Node.FINALIZE
    return _retry_or_review(state, max_retries)


def after_review(state: GraphState) -> str:
    # A clarification waits for the applicant; every other decision ends the run.
    if state["review"]["decision"]["action"] == ReviewAction.CLARIFY:
        return Node.AWAIT_CLARIFICATION
    return Node.FINALIZE


def _retry_or_review(state: GraphState, max_retries: int) -> str:
    # retry_count is the only thing that stops the loop (decision D6).
    if state["retry_count"] < max_retries:
        return Node.REFINE_QUERY
    return Node.HUMAN_REVIEW
