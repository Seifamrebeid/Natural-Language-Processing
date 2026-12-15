"""Task 15: the real knowledge base, its citations, and an index that matches it."""

import re
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from src.config import load_settings
from src.ingestion.loader import load_knowledge_base
from src.retrieval.store import RetrievalError, build_index, retrieve
from tests.test_retrieval import FakeEmbeddings

# The name used in a citation, its key in the front matter, and the pages of the PDF in data/.
SOURCES = {
    "Fee brochure": ("fee_brochure_2026_2027", 8),
    "Admission FAQ": ("admission_faq", 10),
    "Additional details": ("additional_details_2026_12", 9),
}


def test_every_citation_names_a_listed_source_and_an_existing_page() -> None:
    problems = []
    for section in load_knowledge_base():
        info = section.metadata
        for citation in filter(None, info["source_pages"].split("; ")):
            name, _, pages = citation.partition(", page")
            key, last = SOURCES.get(name, ("", 0))
            numbers = [int(number) for number in re.findall(r"\d+", pages)]
            if key not in info["sources"].split(", ") or not numbers or not 1 <= min(numbers) <= max(numbers) <= last:
                problems.append(f"{info['section']}: {citation}")
    assert problems == []


def test_only_introductions_and_team_policy_have_no_citation() -> None:
    uncited = [s.metadata for s in load_knowledge_base() if not s.metadata["source_pages"]]
    assert all(info["audience"] == "internal" or info["section"] == info["title"] for info in uncited)


@pytest.fixture
def copy(tmp_path: Path):
    """Settings with their own copy of the knowledge base and an index built from it."""
    folder = tmp_path / "kb"
    shutil.copytree(load_settings().knowledge_base_dir, folder)
    settings = replace(load_settings(), knowledge_base_dir=folder, vector_store_dir=tmp_path / "index",
                       retrieval_min_score=0.0)
    build_index(embeddings=FakeEmbeddings(), settings=settings)
    return settings


def _search(settings):
    return retrieve("application fee", "applicant", embeddings=FakeEmbeddings(), settings=settings)


def test_a_changed_fee_needs_a_new_index(copy) -> None:
    assert _search(copy)
    page = copy.knowledge_base_dir / "tuition_fees.md"
    page.write_text(page.read_text(encoding="utf-8").replace("300 USD", "350 USD"), encoding="utf-8")

    with pytest.raises(RetrievalError, match="changed after the index was built"):
        _search(copy)
    build_index(embeddings=FakeEmbeddings(), settings=copy)
    assert _search(copy)


def test_other_settings_or_a_removed_document_need_a_new_index(copy) -> None:
    with pytest.raises(RetrievalError, match="--build"):
        _search(replace(copy, chunk_size=500))
    with pytest.raises(RetrievalError, match="--build"):
        _search(replace(copy, embedding_model="another"))
    (copy.knowledge_base_dir / "campuses.md").unlink()
    with pytest.raises(RetrievalError, match="--build"):
        _search(copy)


def test_line_endings_and_team_notes_do_not_matter(copy) -> None:
    page = copy.knowledge_base_dir / "tuition_fees.md"
    page.write_bytes(page.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    (copy.knowledge_base_dir / "_NOTES.md").write_text("changed", encoding="utf-8")

    assert _search(copy)
