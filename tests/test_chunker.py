"""Tests for chunking: short input, missing fields and chunk boundaries."""

import pytest
from langchain_core.documents import Document

from src.config import PROJECT_ROOT
from src.ingestion.chunker import chunk_documents
from src.ingestion.loader import IngestionError, load_knowledge_base
from src.schemas import ChunkMetadata

HEADER = "| Program | Fee |\n|---|---|"
ROWS = [f"| Program number {n} | {1000 + n} |" for n in range(12)]


def section(text: str, doc_id: str = "sample") -> Document:
    return Document(page_content=text, metadata={"doc_id": doc_id, "section": "Sample > Fees"})


def chunk(text: str, size: int = 200, overlap: int = 20) -> list[str]:
    return [c.page_content for c in chunk_documents([section(text)], size, overlap)]


def test_short_section_stays_whole() -> None:
    assert chunk("## Fees\n\nThe fee is 100 USD.") == ["## Fees\n\nThe fee is 100 USD."]


def test_section_of_exactly_the_limit_stays_whole() -> None:
    text = "## Fees\n\n" + "x" * 191
    assert chunk(text) == [text]


def test_ids_count_up_per_document_and_metadata_is_kept() -> None:
    chunks = chunk_documents(
        [section("## A\n\none"), section("## B\n\ntwo"), section("## C\n\nthree", "other")], 200, 20
    )
    assert [c.metadata["chunk_id"] for c in chunks] == ["sample:0", "sample:1", "other:0"]
    assert [c.metadata["chunk_index"] for c in chunks] == [0, 1, 0]
    assert all(c.metadata["section"] == "Sample > Fees" for c in chunks)


def test_long_table_repeats_heading_notes_and_header() -> None:
    note = "Values are in US dollars."
    footnote = "Fees may change."
    table = "\n".join([HEADER, *ROWS])
    pieces = chunk(f"## Fees\n\n{note}\n\n{table}\n\n{footnote}")

    assert len(pieces) > 1
    for piece in pieces:
        assert piece.startswith(f"## Fees\n\n{note}\n\n{HEADER}\n|")
        assert piece.endswith(footnote)
        assert len(piece) <= 200
    # Every row appears exactly once, in order and uncut.
    found = [line for p in pieces for line in p.split("\n") if line.startswith("| Program number")]
    assert found == ROWS


def test_long_list_is_split_between_items() -> None:
    items = [f"- Rule {n}: bring the original certificate.\n  Copies are refused." for n in range(8)]
    pieces = chunk("## Documents\n\nBring these:\n\n" + "\n".join(items))

    assert len(pieces) > 1
    assert all(p.startswith("## Documents\n\nBring these:\n\n- Rule") for p in pieces)
    assert all(sum(item in p for p in pieces) == 1 for item in items)


def test_note_between_two_tables_stays_with_both() -> None:
    first = "\n".join([HEADER, *ROWS[:4]])
    second = "\n".join([HEADER, *ROWS[4:8]])
    pieces = chunk(f"## Fees\n\n{first}\n\nAlamein only:\n\n{second}", size=120)

    assert all("Alamein only:" in p for p in pieces)
    assert all(HEADER in p for p in pieces)


def test_row_longer_than_the_limit_is_not_cut() -> None:
    row = "| " + "Engineering " * 30 + "| 5360 |"
    pieces = chunk(f"## Fees\n\n{HEADER}\n{row}\n| Law | 5005 |")

    assert any(row in p for p in pieces)
    assert all(HEADER in p for p in pieces)


def test_long_plain_text_overlaps_and_repeats_heading() -> None:
    words = [f"word{n}" for n in range(100)]
    pieces = chunk("## Notes\n\n" + " ".join(words), overlap=40)

    assert len(pieces) > 1
    assert all(p.startswith("## Notes\n\n") and len(p) <= 200 for p in pieces)
    first, second = (set(p.split()[2:]) for p in pieces[:2])
    assert first & second
    assert set(words) <= {word for p in pieces for word in p.split()}


def test_no_documents_gives_no_chunks() -> None:
    assert chunk_documents([], 200, 20) == []


@pytest.mark.parametrize(
    "document",
    [Document(page_content="text", metadata={}), section("   ")],
    ids=["no doc_id", "empty text"],
)
def test_unusable_section_is_an_error(document: Document) -> None:
    with pytest.raises(IngestionError):
        chunk_documents([document], 200, 20)


@pytest.mark.parametrize(("size", "overlap"), [(0, 0), (100, 100), (100, -1)])
def test_invalid_sizes_are_rejected(size: int, overlap: int) -> None:
    with pytest.raises(ValueError):
        chunk_documents([], size, overlap)


def test_real_knowledge_base() -> None:
    sections = load_knowledge_base(PROJECT_ROOT / "data" / "knowledge_base")
    chunks = chunk_documents(sections, 1000, 150)

    assert all(len(c.page_content) <= 1000 for c in chunks)
    ids = [c.metadata["chunk_id"] for c in chunks]
    assert len(ids) == len(set(ids))
    assert all(set(c.metadata) == set(ChunkMetadata.__annotations__) for c in chunks)

    # No line of any section is lost, so no fee, deadline or rule disappears.
    for original in sections:
        pieces = [
            c.page_content
            for c in chunks
            if c.metadata["doc_id"] == original.metadata["doc_id"]
            and c.metadata["section"] == original.metadata["section"]
        ]
        joined = "\n".join(pieces)
        assert all(line.strip() in joined for line in original.page_content.split("\n"))

    # Every table row sits under a header row in its own chunk.
    for c in chunks:
        lines = c.page_content.split("\n")
        if any(line.startswith("|") for line in lines):
            assert any(line.startswith("|---") for line in lines), c.metadata["chunk_id"]
