"""Nodes for the retrieval branch: retrieve, generate (Task 9), evaluate and
refine_query (Task 10)."""

import re
import time
from collections.abc import Callable
from datetime import date

from langchain_core.language_models import BaseChatModel

from src.language import ARABIC, has_foreign_script, western_digits
from src.llm.client import LLMError, ask, ask_json
from src.nodes.deadlines import passed_dates
from src.nodes.fee_check import AMOUNT, wrong_branch_amounts, wrong_row_amounts
from src.nodes.routing import step
from src.nodes.score_category import other_certificate, worked_categories, wrong_category
from src.nodes.tuition import tuition_note, wrong_column
from src.prompts import templates
from src.schemas import Evaluation, GraphState, Node, RetrievedChunk, SourceRef
from src.table_rows import names_a_row

# retrieve(query, user_role, doc_hints) -> chunks; src.retrieval.store.retrieve fits.
Retriever = Callable[..., list[RetrievedChunk]]

NO_DOCUMENTS = "No documents found for the search query"

_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s?%")
_ASKS_ABOUT_ASWAN = re.compile(r"aswan|south valley", re.IGNORECASE)


def _applies(question: str, chunk: RetrievedChunk) -> bool:
    """False for evidence the question rules out.

    The Aswan branch has its own fees, marked "needs confirmation", so it is used
    only when asked about. A score table is for one kind of certificate. Both are
    judged on the applicant's question, not on the rewritten search query.
    """
    info = chunk["metadata"]
    if info["doc_id"] == "aswan_branch":
        return bool(_ASKS_ABOUT_ASWAN.search(question))
    if info["doc_id"] == "fee_categories":
        return not other_certificate(question, info["section"].split(" > ")[-1])
    return True


def _lookup_tables(question: str, documents: list[RetrievedChunk]) -> list[RetrievedChunk]:
    """The fee and category tables the category was worked out from, if it was.

    A retry searches with other words and can lose them. The code then has nothing
    to work from, and the model guesses the category.
    """
    if not worked_categories(question, documents):
        return []
    return [
        chunk for chunk in documents
        if chunk["metadata"]["doc_id"] in ("fee_categories", "tuition_fees") and names_a_row(question, chunk["text"])
    ]


def _worked_note(question: str, documents: list[RetrievedChunk]) -> str:
    """The category and tuition worked out in code, outside the data blocks of the prompt."""
    note = ""
    if found := worked_categories(question, documents):
        note += "\n\nCategory worked out from the score:\n" + "\n".join(line for line, _ in found)
    if tuition := tuition_note(question, documents):
        note += "\n\nTuition per semester looked up for the category:\n" + tuition
    return note


def cited_numbers(answer: str, count: int) -> set[int]:
    """The document numbers cited as [2] or [2, 12], limited to 1..count."""
    groups = re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", answer)
    numbers = {int(n) for group in groups for n in group.split(",")}
    return {n for n in numbers if 1 <= n <= count}


def _has_figure(text: str, figure: str) -> bool:
    """True if `text` holds the figure as a whole number: 30% is not in 130%."""
    number = re.escape(figure.rstrip("%"))
    unit = r"\s?%" if figure.endswith("%") else r"(?![\d%])"
    return re.search(rf"(?<![\d.]){number}{unit}", text.replace(",", "")) is not None


def uncited_marked(
    question: str, answer: str, documents: list[RetrievedChunk], cited: list[RetrievedChunk]
) -> list[RetrievedChunk]:
    """"Needs confirmation" chunks that hold a figure of the answer no cited chunk holds.

    The model sometimes takes a percentage or fee from a marked section and cites
    another one, which would skip the human review of decision D13. Figures the
    applicant gave in the question are ignored.
    """
    figures = {f"{found.group(1)}%" for found in _PERCENT.finditer(answer)}
    figures |= {(found.group(1) or found.group(2)).replace(",", "") for found in AMOUNT.finditer(answer)}
    unsupported = [
        figure for figure in figures
        if not _has_figure(question, figure) and not any(_has_figure(c["text"], figure) for c in cited)
    ]
    return [
        chunk for chunk in documents
        if chunk["metadata"]["needs_confirmation"] and chunk not in cited
        and any(_has_figure(chunk["text"], figure) for figure in unsupported)
    ]


def source_warnings(sources: list[SourceRef], language: str = "en") -> list[str]:
    """Notices about the cited sections; a section path already starts with the title.

    Section names stay English in an Arabic notice: they name the English documents."""
    confirm, preliminary = (
        ("يحتاج إلى تأكيد", "أرقام قديمة ومبدئية") if language == ARABIC
        else ("Needs confirmation", "Older, preliminary figures")
    )
    warnings = [f"{confirm}: {s['section']}" for s in sources if s["needs_confirmation"]]
    # Preliminary figures are delivered without review, but never without saying so.
    warnings += [f"{preliminary}: {s['section']}" for s in sources if "preliminary" in s["section"]]
    return warnings


def english(state: GraphState) -> str:
    """The question the code checks read: the applicant's own words, or for an Arabic
    question its English translation, because the documents and checks are English."""
    return state.get("english_question") or state["question"]


def _question_block(state: GraphState) -> str:
    return templates.question_block(state["question"], english(state))


def retrieve_documents(state: GraphState, retriever: Retriever) -> dict:
    started = time.perf_counter()
    # The audience filter is applied inside the retriever, by user_role (decision D8).
    found = retriever(state["search_query"], state["user_role"], state["doc_hints"])
    documents = [chunk for chunk in found if _applies(english(state), chunk)]
    if state.get("retry_count"):
        texts = {chunk["text"] for chunk in documents}
        documents += [c for c in _lookup_tables(english(state), state["documents"]) if c["text"] not in texts]
    update: dict = {
        "documents": documents,
        "history": step(Node.RETRIEVE, f"{len(documents)} chunks for '{state['search_query']}'", started),
    }
    if not documents:
        # Decision D12: skip generate and evaluate, record a failed evaluation.
        update["evaluation"] = Evaluation(
            score=0.0, retrieval_relevant=False, grounded=False, passed=False, reason=NO_DOCUMENTS
        )
    return update


def generate(state: GraphState, llm: BaseChatModel) -> dict:
    started = time.perf_counter()
    documents = state["documents"]
    question = english(state)
    user = f"{_question_block(state)}\n\n{templates.documents_block(documents)}"
    user += _worked_note(question, documents)
    answer = ask(llm, templates.for_language(templates.GENERATE, state.get("language", "en")), user)
    if state.get("language", "en") == ARABIC:
        # The checks below and in evaluate read amounts and scores written with 0-9.
        answer = western_digits(answer)

    # Sources are the chunks the answer cites as [n]. If it cites none: the tables the
    # category and fee were looked up in, or else all chunks.
    cited = cited_numbers(answer, len(documents))
    used = [documents[n - 1] for n in sorted(cited)] or _lookup_tables(question, documents) or documents
    used = used + uncited_marked(question, answer, documents, used)
    sources: list[SourceRef] = []
    for chunk in used:
        info = chunk["metadata"]
        source = SourceRef(
            doc_id=info["doc_id"], title=info["title"], section=info["section"],
            source_pages=info["source_pages"], version=info["version"],
            needs_confirmation=bool(info["needs_confirmation"]),
        )
        if source not in sources:
            sources.append(source)
    language = state.get("language", "en")
    warnings = source_warnings(sources, language) + passed_dates(answer, date.today(), language)
    return {
        "draft_answer": answer,
        "sources": sources,
        "warnings": warnings,
        "history": step(Node.GENERATE, f"{len(sources)} sources cited", started),
    }


def _score(value) -> float:
    """The evaluator's score. Anything but a number from 0 to 1 is an error, not a guess (decision D3)."""
    try:
        score = float(value)
    except (TypeError, ValueError):
        score = -1.0
    if not 0.0 <= score <= 1.0:  # also false for NaN
        raise LLMError(f"The evaluator returned an unusable score: {value!r}")
    return score


def _yes(value) -> bool:
    """True only for true or "true": bool("false") would let a failed check pass."""
    return value is True or str(value).strip().lower() == "true"


def evaluate(state: GraphState, llm: BaseChatModel, threshold: float) -> dict:
    started = time.perf_counter()
    user = (
        f"{_question_block(state)}\n\n"
        f"{templates.documents_block(state['documents'])}\n\n"
        f"{templates.data_block('answer', state['draft_answer'])}"
        + _worked_note(english(state), state["documents"])
    )
    reply = ask_json(llm, templates.for_language(templates.EVALUATE, state.get("language", "en")), user)
    score = _score(reply.get("score"))
    grounded = _yes(reply.get("grounded"))
    evaluation = Evaluation(
        score=score,
        retrieval_relevant=_yes(reply.get("retrieval_relevant")),
        grounded=grounded,
        passed=score >= threshold and grounded,  # decision D5
        reason=str(reply.get("reason", "")),
    )
    asked = (english(state), state["draft_answer"], state["documents"])
    problem = ""
    if has_foreign_script(state["draft_answer"]):
        problem = "the answer contains text in another language"
    elif category_problem := wrong_category(*asked):
        problem = category_problem
    elif wrong := wrong_branch_amounts(*asked):
        problem = f"{', '.join(wrong)} is not an Aswan branch fee"
    elif wrong := wrong_row_amounts(*asked):
        problem = f"{', '.join(wrong)} is from a table row about another program"
    elif column_problem := wrong_column(*asked):
        problem = column_problem
    if problem:
        evaluation["passed"] = evaluation["grounded"] = False
        evaluation["reason"] = problem
    summary = f"score={score:.2f}, passed={evaluation['passed']}"
    return {"evaluation": evaluation, "history": step(Node.EVALUATE, summary, started)}


def refine_query(state: GraphState, llm: BaseChatModel) -> dict:
    started = time.perf_counter()
    reason = state["evaluation"]["reason"] if state["evaluation"] else ""
    user = (
        f"{templates.data_block('question', english(state))}\n"
        f"Last search query: {state['search_query']}\n"
        f"Why it failed: {reason}"
    )
    new_query = ask(llm, templates.REFINE, user).splitlines()[0].strip() or english(state)
    return {
        "search_query": new_query,
        "retry_count": state["retry_count"] + 1,
        "refined_queries": [new_query],
        "history": step(Node.REFINE_QUERY, f"retry {state['retry_count'] + 1}: '{new_query}'", started),
    }
