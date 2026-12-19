"""Builds the LangGraph workflow, runs it, and resumes it after human review
(Tasks 8 to 10 and 12).

    from src.graph.workflow import answer_clarification, resume, run
    result = run({"question": "I missed the deadline, can I pay late?", "thread_id": "q1", "user_role": "applicant"})
    # result["status"] == "awaiting_review"
    result = resume("q1", {"action": "edit", "reviewer_role": "reviewer", "edited_answer": "..."})

Use a new thread_id for every question (decision D16). run(), resume() and
answer_clarification() must use the same compiled graph, because the in-memory
checkpointer lives inside it; without a `graph` argument they share get_graph().

Command line (Ollama must be running and the index built):

    python -m src.graph.workflow "How much is Law per semester?"
"""

import sys
import threading
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from functools import lru_cache, partial

from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from src.config import Settings, load_settings
from src.edges.conditions import after_evaluation, after_retrieval, after_review, after_validation, route_question
from src.human_loop.review import (
    ReviewError,
    await_clarification,
    check_applicant_reply,
    check_decision,
    review_decision,
)
from src.language import detect_language
from src.llm.client import LLMError, get_llm
from src.nodes import answering, routing
from src.retrieval.store import RetrievalError, retrieve
from src.schemas import (
    GraphInput,
    GraphResult,
    GraphState,
    Node,
    ReviewDecision,
    ReviewStatus,
    Step,
    UserRole,
    WorkflowStatus,
)
from src.security.validation import mask_personal_data


def build_graph(
    llm: BaseChatModel | None = None,
    retriever: answering.Retriever | None = None,
    settings: Settings | None = None,
):
    """Compile the graph. Tests pass a stand-in llm and retriever."""
    settings = settings or load_settings()
    llm = llm or get_llm(settings)
    retriever = retriever or partial(retrieve, settings=settings)

    graph = StateGraph(GraphState)
    graph.add_node(Node.VALIDATE_INPUT, partial(routing.validate_input, max_chars=settings.max_query_chars))
    graph.add_node(Node.CLASSIFY, partial(routing.classify, llm=llm))
    graph.add_node(Node.CONVERSE, partial(routing.converse, llm=llm))
    graph.add_node(Node.OUT_OF_SCOPE_REPLY, routing.out_of_scope_reply)
    graph.add_node(Node.RETRIEVE, partial(answering.retrieve_documents, retriever=retriever))
    graph.add_node(Node.GENERATE, partial(answering.generate, llm=llm))
    graph.add_node(Node.EVALUATE, partial(answering.evaluate, llm=llm, threshold=settings.quality_threshold))
    graph.add_node(Node.REFINE_QUERY, partial(answering.refine_query, llm=llm))
    graph.add_node(Node.HUMAN_REVIEW, routing.human_review)
    graph.add_node(Node.REVIEW_DECISION, review_decision)
    graph.add_node(Node.AWAIT_CLARIFICATION, await_clarification)
    graph.add_node(Node.FINALIZE, routing.finalize)

    graph.add_edge(START, Node.VALIDATE_INPUT)
    graph.add_conditional_edges(Node.VALIDATE_INPUT, after_validation)
    graph.add_conditional_edges(Node.CLASSIFY, route_question)
    graph.add_conditional_edges(Node.RETRIEVE, partial(after_retrieval, max_retries=settings.max_retries))
    graph.add_edge(Node.GENERATE, Node.EVALUATE)
    graph.add_conditional_edges(Node.EVALUATE, partial(after_evaluation, max_retries=settings.max_retries))
    graph.add_edge(Node.REFINE_QUERY, Node.RETRIEVE)
    graph.add_edge(Node.CONVERSE, Node.FINALIZE)
    graph.add_edge(Node.OUT_OF_SCOPE_REPLY, Node.FINALIZE)
    graph.add_edge(Node.HUMAN_REVIEW, Node.REVIEW_DECISION)  # pauses inside review_decision
    graph.add_conditional_edges(Node.REVIEW_DECISION, after_review)
    # answer_clarification() has already checked the reply; checking the combined text again would refuse it.
    graph.add_edge(Node.AWAIT_CLARIFICATION, Node.CLASSIFY)
    graph.add_edge(Node.FINALIZE, END)
    return graph.compile(checkpointer=InMemorySaver())  # decision D10


def initial_state(request: GraphInput) -> GraphState:
    return GraphState(
        question=request["question"], user_role=UserRole(request["user_role"]),
        language=detect_language(request["question"]), english_question=request["question"],
        intent=None, complexity=None, data_source=None, route=None, doc_hints=[],
        search_query="", documents=[], draft_answer="", final_answer="", sources=[],
        warnings=[], evaluation=None, retry_count=0, refined_queries=[],
        review={"status": ReviewStatus.NOT_REQUIRED, "reason": None, "allowed_actions": [], "decision": None},
        status=WorkflowStatus.RUNNING, error=None, history=[],
    )


@lru_cache(maxsize=1)
def get_graph():
    """The shared graph for the app, built once so paused runs can be resumed."""
    return build_graph()


def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


def _paused_at(graph, thread_id: str) -> tuple[str, ...]:
    """Names of the nodes the thread is paused before; () when not paused."""
    return tuple(graph.get_state(_config(thread_id)).next)


_busy: set[tuple[int, str]] = set()
_busy_lock = threading.Lock()


@contextmanager
def _claim(graph, thread_id: str) -> Iterator[None]:
    """Let one caller at a time continue a paused run.

    Without it, two staff members deciding at the same moment would both be told
    that their answer was sent.
    """
    key = (id(graph), thread_id)
    with _busy_lock:
        if key in _busy:
            raise ReviewError("This question is already being handled by someone else.")
        _busy.add(key)
    try:
        yield
    finally:
        with _busy_lock:
            _busy.discard(key)


def run(request: GraphInput, graph=None) -> GraphResult:
    """Run one question and return what the applicant sees."""
    graph = graph or get_graph()
    _check_new_thread(graph, request["thread_id"])
    return _invoke(graph, request["thread_id"], initial_state(request), UserRole(request["user_role"]))


def run_stream(request: GraphInput, graph=None) -> Iterator[dict]:
    """Like run(), but yields each step the moment its node finishes, then the result.

    Yields {"type": "step", "step": Step} for every node and finally
    {"type": "result", "result": GraphResult}. The run, its checks and its result
    are exactly those of run(); only the progress is reported earlier, so the chat
    can show what the assistant is doing instead of waiting in silence.
    """
    graph = graph or get_graph()
    _check_new_thread(graph, request["thread_id"])
    steps = _execute(graph, request["thread_id"], initial_state(request), UserRole(request["user_role"]))
    while True:
        try:
            yield {"type": "step", "step": next(steps)}
        except StopIteration as finished:
            yield {"type": "result", "result": finished.value}
            return


def _check_new_thread(graph, thread_id: str) -> None:
    if graph.get_state(_config(thread_id)).values:
        # Reusing a thread would mix two questions' history and could drop a pending review.
        raise ReviewError(f"thread_id {thread_id!r} is already used; use a new one per question.")


def resume(thread_id: str, decision: ReviewDecision, graph=None) -> GraphResult:
    """Apply a reviewer's decision to a paused run and continue it (Task 12).

    Raises ReviewError, leaving the run paused, if the thread is not waiting for
    a reviewer or the decision is not allowed.
    """
    graph = graph or get_graph()
    with _claim(graph, thread_id):
        if _paused_at(graph, thread_id) != (Node.REVIEW_DECISION,):
            raise ReviewError("This question is not waiting for a reviewer. It may already be decided.")
        state = graph.get_state(_config(thread_id)).values
        problem = check_decision(decision, state["review"])
        if problem:
            raise ReviewError(problem)
        return _invoke(graph, thread_id, Command(resume=decision), UserRole.REVIEWER)


def answer_clarification(thread_id: str, reply: str, graph=None, settings: Settings | None = None) -> GraphResult:
    """Give the applicant's reply to a reviewer's question; the run starts again (Task 12)."""
    graph = graph or get_graph()
    settings = settings or load_settings()
    with _claim(graph, thread_id):
        if _paused_at(graph, thread_id) != (Node.AWAIT_CLARIFICATION,):
            raise ReviewError(f"Thread {thread_id!r} is not waiting for the applicant.")
        problem = check_applicant_reply(reply, settings.max_query_chars)
        if problem:
            raise ReviewError(problem)
        return _invoke(graph, thread_id, Command(resume=reply), UserRole.APPLICANT)


def get_result(thread_id: str, viewer_role: UserRole, graph=None) -> GraphResult:
    """The current result of a thread, for example for a reviewer's list of paused runs."""
    graph = graph or get_graph()
    state = graph.get_state(_config(thread_id)).values
    if not state:
        raise ReviewError(f"Unknown thread_id {thread_id!r}.")
    return to_result(thread_id, state, viewer_role)


def _invoke(graph, thread_id: str, graph_input, viewer_role: UserRole) -> GraphResult:
    steps = _execute(graph, thread_id, graph_input, viewer_role)
    while True:
        try:
            next(steps)
        except StopIteration as finished:
            return finished.value


def _execute(graph, thread_id: str, graph_input, viewer_role: UserRole) -> Generator[Step, None, GraphResult]:
    """Run the graph, yielding each new history step as its node finishes; return the result."""
    config = _config(thread_id)
    try:
        # "updates" gives each node's returned fields as soon as the node is done.
        for update in graph.stream(graph_input, config=config, stream_mode="updates"):
            for fields in update.values():
                if isinstance(fields, dict):  # an interrupt reports a tuple, not fields
                    yield from fields.get("history", [])
        state = graph.get_state(config).values
    except (LLMError, RetrievalError) as error:
        # Never hide a failed component (PROJECT_INSTRUCTIONS.md).
        # The message can quote a model reply that repeats the applicant's text, so it is masked.
        # The checkpoint holds every step that finished before the failure.
        failure = {"status": WorkflowStatus.ERROR, "error": mask_personal_data(str(error))}
        # Saved as the end of the run: otherwise a later read would say "running" for ever.
        graph.update_state(config, failure, as_node=Node.FINALIZE)
        state = graph.get_state(config).values
    return to_result(thread_id, state, viewer_role)


def to_result(thread_id: str, state: GraphState, viewer_role: UserRole = UserRole.APPLICANT) -> GraphResult:
    # Draft answers are for reviewers only (DOCS/security/CHECKLIST.md), and so is
    # what would give them away: staff's notes and the reason a withheld draft got its score.
    draft, evaluation, review = state["draft_answer"], state["evaluation"], state["review"]
    if viewer_role != UserRole.REVIEWER:
        if evaluation and state["final_answer"] != draft:
            evaluation = {**evaluation, "reason": "The details are shown to staff only."}
        if review["decision"]:
            review = {**review, "decision": {k: v for k, v in review["decision"].items() if k != "note"}}
        draft = ""
    return GraphResult(
        thread_id=thread_id, question=state["question"], language=state.get("language", "en"),
        status=state["status"], intent=state["intent"],
        complexity=state["complexity"], route=state["route"], answer=state["final_answer"],
        draft_answer=draft, sources=state["sources"], warnings=state["warnings"],
        evaluation=evaluation, retry_count=state["retry_count"],
        refined_queries=state["refined_queries"], review=review,
        history=state["history"], error=state["error"],
    )


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "How much is Law per semester?"
    result = run({"question": question, "thread_id": "cli", "user_role": "applicant"})
    print(f"route={result['route']}  status={result['status']}  retries={result['retry_count']}")
    print(result["answer"] or result["error"] or "(waiting for a reviewer)")
    for source in result["sources"]:
        print(f"- {source['title']} > {source['section']} [{source['source_pages']}]")
