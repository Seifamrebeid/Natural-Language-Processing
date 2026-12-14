"""Builds the LangGraph workflow and runs it (Tasks 8 to 10).

    from src.graph.workflow import run
    result = run({"question": "How much is Law?", "thread_id": "t1", "user_role": "applicant"})

Command line (Ollama must be running and the index built):

    python -m src.graph.workflow "How much is Law per semester?"
"""

import sys
from functools import partial

from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from src.config import Settings, load_settings
from src.edges.conditions import after_evaluation, after_retrieval, after_validation, route_question
from src.llm.client import LLMError, get_llm
from src.nodes import answering, routing
from src.retrieval.store import RetrievalError, retrieve
from src.schemas import GraphInput, GraphResult, GraphState, Node, ReviewStatus, UserRole, WorkflowStatus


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
    graph.add_edge(Node.HUMAN_REVIEW, END)  # Task 12 adds interrupt() and the resume path
    graph.add_edge(Node.FINALIZE, END)
    return graph.compile(checkpointer=InMemorySaver())  # decision D10


def initial_state(request: GraphInput) -> GraphState:
    return GraphState(
        question=request["question"], user_role=UserRole(request["user_role"]),
        intent=None, complexity=None, data_source=None, route=None, doc_hints=[],
        search_query="", documents=[], draft_answer="", final_answer="", sources=[],
        warnings=[], evaluation=None, retry_count=0, refined_queries=[],
        review={"status": ReviewStatus.NOT_REQUIRED, "reason": None, "allowed_actions": [], "decision": None},
        status=WorkflowStatus.RUNNING, error=None, history=[],
    )


def run(request: GraphInput, graph=None) -> GraphResult:
    """Run one question and return what the UI shows."""
    graph = graph or build_graph()
    state = initial_state(request)
    try:
        state = graph.invoke(state, config={"configurable": {"thread_id": request["thread_id"]}})
    except (LLMError, RetrievalError) as error:
        # Never hide a failed component (PROJECT_INSTRUCTIONS.md).
        state = {**state, "status": WorkflowStatus.ERROR, "error": str(error)}
    return to_result(request["thread_id"], state)


def to_result(thread_id: str, state: GraphState) -> GraphResult:
    return GraphResult(
        thread_id=thread_id, status=state["status"], intent=state["intent"],
        complexity=state["complexity"], route=state["route"], answer=state["final_answer"],
        draft_answer=state["draft_answer"], sources=state["sources"], warnings=state["warnings"],
        evaluation=state["evaluation"], retry_count=state["retry_count"],
        refined_queries=state["refined_queries"], review=state["review"],
        history=state["history"], error=state["error"],
    )


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "How much is Law per semester?"
    result = run({"question": question, "thread_id": "cli", "user_role": "applicant"})
    print(f"route={result['route']}  status={result['status']}  retries={result['retry_count']}")
    print(result["answer"] or result["error"] or "(waiting for a reviewer)")
    for source in result["sources"]:
        print(f"- {source['title']} > {source['section']} [{source['source_pages']}]")
