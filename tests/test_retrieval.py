"""Tests for the vector store and retrieval.

Most tests use FakeEmbeddings, a word-counting stand-in that needs no model, so
they check the filtering, ranking and error handling, not search quality. The
last test uses the real Ollama embedding model and is skipped when it is not
available; it measures whether the right document is found.
"""

import re
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from src.config import PROJECT_ROOT, Settings, load_settings
from src.retrieval.store import RetrievalError, build_index, indexed_text, retrieve
from src.schemas import ChunkMetadata


class FakeEmbeddings(Embeddings):
    """Test stand-in, not a real model: counts words in 64 hashed buckets."""

    def embed_query(self, text: str) -> list[float]:
        vector = [0.0] * 64
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            vector[sum(map(ord, word)) % 64] += 1.0
        return vector

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]


def make_chunk(doc_id: str, index: int, text: str, audience: str = "customer") -> Document:
    metadata = {
        "chunk_id": f"{doc_id}:{index}", "chunk_index": index, "doc_id": doc_id,
        "title": doc_id.title(), "section": f"{doc_id.title()} > Part {index}",
        "version": "2026-2027", "source_type": "translation", "sources": "fee_brochure",
        "source_pages": "Fee brochure, page 1", "audience": audience, "language": "en",
        "file_name": f"{doc_id}.md", "needs_confirmation": False,
    }
    return Document(page_content=text, metadata=metadata)


CHUNKS = [
    make_chunk("tuition", 0, "law tuition per semester 5005 dollars"),
    make_chunk("tuition", 1, "engineering tuition per semester 6260 dollars"),
    make_chunk("categories", 0, "score 75 percent is category B for engineering"),
    make_chunk("refunds", 0, "deposit refund within two weeks"),
    make_chunk("escalation", 0, "staff decide every exception request", audience="internal"),
]


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return replace(load_settings(), vector_store_dir=tmp_path / "index", retrieval_min_score=0.0)


@pytest.fixture
def built(settings: Settings) -> Settings:
    assert build_index(CHUNKS, FakeEmbeddings(), settings) == len(CHUNKS)
    return settings


def search(settings: Settings, query: str, role: str = "applicant", **options) -> list:
    return retrieve(query, role, embeddings=FakeEmbeddings(), settings=settings, **options)


def test_best_chunk_comes_first_with_its_metadata(built: Settings) -> None:
    results = search(built, "law tuition per semester")

    assert results[0]["metadata"]["chunk_id"] == "tuition:0"
    assert set(results[0]["metadata"]) == set(ChunkMetadata.__annotations__)
    scores = [chunk["score"] for chunk in results]
    assert scores == sorted(scores, reverse=True)
    assert len(results) <= built.top_k


def test_stored_text_starts_with_section_and_version(built: Settings) -> None:
    text = search(built, "law tuition")[0]["text"]

    assert text == indexed_text(CHUNKS[0])
    assert text.startswith("Tuition > Part 0 (version 2026-2027)")


def test_applicant_never_receives_internal_documents(built: Settings) -> None:
    results = search(built, "staff decide every exception request", top_k=10)
    hinted = search(built, "staff decide exception", doc_hints=["escalation"])

    assert all(c["metadata"]["audience"] == "customer" for c in results)
    assert len(results) == 4  # every customer chunk, and no internal one
    assert all(c["metadata"]["audience"] == "customer" for c in hinted)


def test_reviewer_can_receive_internal_documents(built: Settings) -> None:
    results = search(built, "staff decide every exception request", role="reviewer")

    assert results[0]["metadata"]["chunk_id"] == "escalation:0"


def test_unknown_role_is_refused(built: Settings) -> None:
    with pytest.raises(ValueError):
        search(built, "law tuition", role="admin")


def test_doc_hints_add_to_the_general_search(built: Settings) -> None:
    query = "engineering score category tuition"
    without = {c["metadata"]["chunk_id"] for c in search(built, query, top_k=1)}
    hinted = {c["metadata"]["chunk_id"] for c in search(built, query, top_k=1, doc_hints=["refunds"])}

    assert without < hinted  # nothing is lost by hinting an unrelated document
    assert "refunds:0" in hinted


def test_pieces_of_a_split_section_come_together(settings: Settings) -> None:
    pieces = [make_chunk("tuition", i, text) for i, text in enumerate(["law fee", "dentistry fee"])]
    for piece in pieces:
        piece.metadata["section"] = "Tuition > Table"
    build_index(pieces, FakeEmbeddings(), settings)

    results = search(settings, "dentistry", top_k=1)

    assert [c["metadata"]["chunk_id"] for c in results] == ["tuition:0", "tuition:1"]


def test_fee_question_always_gets_the_table_with_the_named_program(settings: Settings) -> None:
    table = make_chunk("tuition_fees", 0, "| Program | A |\n|---|---|\n| Law | 5005 |")
    extra = make_chunk("tuition_fees", 1, "how much is the law extra fee")
    build_index([table, extra], FakeEmbeddings(), settings)

    asked = search(settings, "how much is the law extra fee", top_k=1)
    other = search(settings, "law extra", top_k=1)  # not a fee question

    assert "tuition_fees:0" in [c["metadata"]["chunk_id"] for c in asked]
    assert [c["metadata"]["chunk_id"] for c in other] == ["tuition_fees:1"]


def test_nothing_found_returns_empty_list(built: Settings) -> None:
    assert search(built, "zebra giraffe", min_score=0.9) == []
    assert search(built, "   ") == []


def test_rebuilding_replaces_the_index(built: Settings) -> None:
    build_index(CHUNKS[:2], FakeEmbeddings(), built)

    results = search(built, "deposit refund", top_k=10)
    assert {c["metadata"]["chunk_id"] for c in results} == {"tuition:0", "tuition:1"}


def test_index_survives_a_new_session(built: Settings) -> None:
    first = search(built, "law tuition")
    second = search(built, "law tuition")  # opens the saved index again

    assert first == second


def test_missing_index_is_a_clear_error(settings: Settings) -> None:
    with pytest.raises(RetrievalError, match="--build"):
        search(settings, "law tuition")


def test_building_without_chunks_is_an_error(settings: Settings) -> None:
    with pytest.raises(RetrievalError):
        build_index([], FakeEmbeddings(), settings)


def test_unreachable_model_gives_a_readable_error(settings: Settings) -> None:
    class Offline(FakeEmbeddings):
        def embed_documents(self, texts: list[str]) -> list[list[float]]:
            raise httpx.ConnectError("connection refused")

    with pytest.raises(RetrievalError, match="Start Ollama"):
        build_index(CHUNKS, Offline(), settings)


# Questions written from the knowledge base, with the document that answers each.
LABELLED = [
    ("How much is Law per semester for an Egyptian student?", "tuition_fees"),
    ("What is the refund policy?", "payment_and_refunds"),
    ("I got 75% in Thanaweya Amma, which fee category am I in?", "fee_categories"),
    ("Can I transfer from another university?", "transfers"),
    ("What is the minimum score for Engineering?", "admission_requirements"),
    ("Does AAST accept IGCSE certificates?", "certificates"),
    ("Is there a discount for siblings?", "discounts"),
    ("How much is tuition at the Aswan branch?", "aswan_branch"),
    ("How much extra do I pay for the Hull dual degree?", "international_programs"),
    ("Which programs are offered on the Alamein campus?", "campuses"),
    ("Do I need an English placement test?", "admission_requirements"),
    ("When is the deadline to pay tuition?", "payment_and_refunds"),
    ("Who is AASTMT ranked by?", "about_aast"),
]
OFF_TOPIC = [
    "What is the weather today?", "Write my physics homework", "Best pizza in Cairo",
    "What is the capital of France?", "Tell me a joke",
]


def _ollama_ready() -> bool:
    try:
        httpx.get(f"{load_settings().ollama_base_url}/api/tags", timeout=2).raise_for_status()
        return True
    except httpx.HTTPError:
        return False


@pytest.mark.skipif(not _ollama_ready(), reason="Ollama is not running")
def test_real_embeddings_find_the_expected_document(tmp_path: Path) -> None:
    settings = replace(load_settings(), vector_store_dir=tmp_path / "index")
    assert build_index(settings=settings) > 100

    def real(query: str, role: str = "applicant", **options) -> list:
        return retrieve(query, role, settings=settings, **options)

    for question, expected in LABELLED:
        found = [c["metadata"]["doc_id"] for c in real(question)]
        assert expected in found, f"{question!r} found {found}"
    for question in OFF_TOPIC:
        assert real(question) == [], question

    multi = real(
        "I got 75% in Thanaweya Amma. How much is Engineering?",
        doc_hints=["fee_categories", "tuition_fees"],
    )
    assert {"fee_categories", "tuition_fees"} <= {c["metadata"]["doc_id"] for c in multi}
    for_applicant = real("What cases need staff review?", doc_hints=["escalation"])
    assert "escalation" not in {c["metadata"]["doc_id"] for c in for_applicant}
    assert real("What cases need staff review?", role="reviewer", doc_hints=["escalation"])
