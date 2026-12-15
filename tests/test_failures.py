"""Task 15: a failed or badly behaved part gives a clear result, never a crash or a wrong pass."""

import threading
from dataclasses import replace
from pathlib import Path

import pytest

from src.config import load_settings
from src.graph.workflow import answer_clarification, build_graph, get_result, resume, run
from src.human_loop.review import ReviewError
from src.prompts import templates
from src.retrieval.store import RetrievalError, build_index, retrieve
from tests.test_graph import ADMISSIONS, SETTINGS, ScriptedLLM, chunk, fake_retriever
from tests.test_retrieval import CHUNKS, FakeEmbeddings

COMPLAINT = {"intent": "escalation", "complexity": "simple", "doc_hints": [], "escalation_reason": "complaint"}
GOOD = {"score": 0.9, "retrieval_relevant": True, "grounded": True, "reason": "ok"}


class StoppableLLM(ScriptedLLM):
    stopped = False

    def invoke(self, messages):
        if self.stopped:
            raise ConnectionError("refused")
        return super().invoke(messages)


def _graph(llm, retriever=None):
    return build_graph(llm=llm, retriever=retriever or fake_retriever([chunk()]), settings=SETTINGS)


def _ask(llm, retriever=None) -> dict:
    return run({"question": "How much is Law?", "thread_id": "a", "user_role": "applicant"}, graph=_graph(llm, retriever))


# --- Unusable model replies --------------------------------------------------------


@pytest.mark.parametrize("score", ["high", None, 90, -1, [0.9]])
def test_an_unusable_score_is_an_error_not_a_pass(score) -> None:
    result = _ask(ScriptedLLM(ADMISSIONS, {**GOOD, "score": score}))

    assert result["status"] == "error" and "unusable score" in result["error"]
    assert result["answer"] == "" and result["draft_answer"] == ""


def test_nan_is_an_unusable_score() -> None:
    llm = ScriptedLLM(ADMISSIONS)
    llm.replies[templates.EVALUATE] = '{"score": NaN, "grounded": true, "retrieval_relevant": true}'

    assert _ask(llm)["status"] == "error"


@pytest.mark.parametrize(("grounded", "status"), [("false", "awaiting_review"), (None, "awaiting_review"),
                                                  ("no", "awaiting_review"), ("true", "answered"), (True, "answered")])
def test_only_a_clear_yes_counts_as_grounded(grounded, status: str) -> None:
    assert _ask(ScriptedLLM(ADMISSIONS, {**GOOD, "grounded": grounded}))["status"] == status


@pytest.mark.parametrize("hints", [[["tuition_fees"]], "tuition_fees", [None, 3], {"a": 1}, None])
def test_malformed_document_hints_are_ignored(hints) -> None:
    seen: dict = {}

    def retriever(query, user_role, doc_hints):
        seen["hints"] = doc_hints
        return [chunk()]

    assert _ask(ScriptedLLM({**ADMISSIONS, "doc_hints": hints}), retriever)["status"] == "answered"
    assert seen["hints"] == []


@pytest.mark.parametrize("prompt", [templates.GENERATE, templates.REFINE])
def test_an_empty_reply_is_never_an_answer(prompt: str) -> None:
    llm = ScriptedLLM(ADMISSIONS, {**GOOD, "grounded": prompt != templates.REFINE})
    llm.replies[prompt] = "<think>hm</think>  "

    result = _ask(llm)
    assert result["status"] == "error" and "empty reply" in result["error"]


# --- The model or the index stops working --------------------------------------------


def test_a_failed_run_stays_failed_when_it_is_read_again() -> None:
    llm = StoppableLLM(ADMISSIONS)
    llm.stopped = True
    graph = _graph(llm)
    result = run({"question": "Law?", "thread_id": "a", "user_role": "applicant"}, graph=graph)

    again = get_result("a", "applicant", graph=graph)
    assert result["status"] == again["status"] == "error"
    assert "Start Ollama" in again["error"] and result["error"] == again["error"]


def test_a_reply_to_staff_while_the_model_is_down_is_an_error_not_a_hang() -> None:
    llm = StoppableLLM(COMPLAINT)
    graph = _graph(llm)
    run({"question": "A complaint", "thread_id": "a", "user_role": "applicant"}, graph=graph)
    resume("a", {"action": "clarify", "reviewer_role": "reviewer", "clarification_question": "Which office?"}, graph=graph)
    llm.stopped = True

    result = answer_clarification("a", "The Cairo one", graph=graph)
    assert result["status"] == "error" and "The Cairo one" in result["question"]
    assert get_result("a", "applicant", graph=graph)["status"] == "error"


def test_an_index_from_another_embedding_model_is_a_clear_error(tmp_path: Path) -> None:
    class OtherEmbeddings(FakeEmbeddings):
        def embed_query(self, text: str) -> list[float]:
            return super().embed_query(text)[:32]

    settings = replace(load_settings(), vector_store_dir=tmp_path / "index", retrieval_min_score=0.0)
    build_index(CHUNKS, FakeEmbeddings(), settings)

    with pytest.raises(RetrievalError, match="--build"):
        retrieve("law", "applicant", embeddings=OtherEmbeddings(), settings=settings)


def test_a_damaged_index_is_a_clear_error(tmp_path: Path) -> None:
    (tmp_path / "index").mkdir()
    (tmp_path / "index" / "chroma.sqlite3").write_bytes(b"not a database" * 100)
    settings = replace(load_settings(), vector_store_dir=tmp_path / "index")

    with pytest.raises(RetrievalError, match="--build"):
        retrieve("law", "applicant", embeddings=FakeEmbeddings(), settings=settings)


def test_a_search_failure_reaches_the_applicant_as_an_error() -> None:
    def broken(*args):
        raise RetrievalError("The index is empty or missing.")

    result = _ask(ScriptedLLM(ADMISSIONS), broken)
    assert result["status"] == "error" and "index" in result["error"]


# --- Retry limit and simultaneous decisions ------------------------------------------


@pytest.mark.parametrize("limit", [0, 1, 3])
def test_the_retry_limit_is_the_configured_one(limit: int) -> None:
    searches: list[str] = []

    def nothing(query, user_role, doc_hints):
        searches.append(query)
        return []

    graph = build_graph(llm=ScriptedLLM(ADMISSIONS), retriever=nothing, settings=replace(SETTINGS, max_retries=limit))
    result = run({"question": "Law?", "thread_id": "a", "user_role": "applicant"}, graph=graph)

    assert result["retry_count"] == limit and len(searches) == limit + 1
    assert result["status"] == "awaiting_review" and result["review"]["reason"] == "insufficient_evidence"


def test_only_one_of_several_simultaneous_decisions_is_accepted() -> None:
    graph = _graph(ScriptedLLM(COMPLAINT))
    run({"question": "A complaint", "thread_id": "a", "user_role": "applicant"}, graph=graph)
    accepted: list[str] = []
    refused: list[str] = []
    start = threading.Barrier(8)

    def decide(number: int) -> None:
        start.wait()
        try:
            decision = {"action": "edit", "reviewer_role": "reviewer", "edited_answer": f"answer {number}"}
            accepted.append(resume("a", decision, graph=graph)["answer"])
        except ReviewError as error:
            refused.append(str(error))

    threads = [threading.Thread(target=decide, args=(number,)) for number in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(accepted) == 1 and len(refused) == 7
    assert get_result("a", "applicant", graph=graph)["answer"] == accepted[0]
