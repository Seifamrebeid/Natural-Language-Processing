"""Tests for the knowledge-base loader: representative, empty and malformed input."""

from pathlib import Path

import pytest

from src.config import PROJECT_ROOT
from src.ingestion.loader import IngestionError, load_document, load_knowledge_base

KNOWLEDGE_BASE = PROJECT_ROOT / "data" / "knowledge_base"

FRONT_MATTER = {
    "title": "Sample Fees",
    "doc_id": "sample",
    "version": '"2026-2027"',
    "source_type": "translation",
    "sources": "[fee_brochure, admission_faq]",
    "audience": "customer",
    "language": "en",
}

BODY = """
# Sample Fees

Intro text. Source: Fee brochure, page 1.

## Fees

### Tuition

| Program | Fee |
|---|---|
| Law | 100 |

### Other

Needs confirmation from admissions. Source: Admission FAQ, page 7; Fee brochure, page 2.
"""


def write(directory: Path, name: str = "sample.md", body: str = BODY, **changes: str | None) -> Path:
    """Write a document; a field set to None is left out of the front matter."""
    fields = {**FRONT_MATTER, **changes}
    header = "\n".join(f"{key}: {value}" for key, value in fields.items() if value is not None)
    path = directory / name
    path.write_text(f"---\n{header}\n---\n{body}", encoding="utf-8")
    return path


def test_sections_keep_metadata(tmp_path: Path) -> None:
    intro, tuition, other = load_document(write(tmp_path))

    assert intro.metadata["section"] == "Sample Fees"
    assert tuition.metadata["section"] == "Sample Fees > Fees > Tuition"
    assert "| Program | Fee |" in tuition.page_content
    for section in (intro, tuition, other):
        assert section.metadata["doc_id"] == "sample"
        assert section.metadata["title"] == "Sample Fees"
        assert section.metadata["version"] == "2026-2027"
        assert section.metadata["audience"] == "customer"
        assert section.metadata["sources"] == "fee_brochure, admission_faq"
        assert section.metadata["file_name"] == "sample.md"


def test_source_pages_are_read_or_inherited(tmp_path: Path) -> None:
    intro, tuition, other = load_document(write(tmp_path))

    assert intro.metadata["source_pages"] == "Fee brochure, page 1"
    assert tuition.metadata["source_pages"] == "Fee brochure, page 1"
    assert other.metadata["source_pages"] == "Admission FAQ, page 7; Fee brochure, page 2"


def test_needs_confirmation_is_flagged_per_section(tmp_path: Path) -> None:
    flags = [doc.metadata["needs_confirmation"] for doc in load_document(write(tmp_path))]

    assert flags == [False, False, True]


@pytest.mark.parametrize(
    ("section", "flagged"),
    [
        ("## Fees\n\nNeeds confirmation from admissions.", True),
        ("## Fees\n\nConfirm with the Academy.", True),
        ("## Fees\n\nConfirm them with the finance office.", True),
        ("## Fees\n\nConfirm that a program is offered at a campus with the Admission Office.", True),
        ("## Outdated 2024-2025 fees\n\nOld figures.", True),
        ("## Fees\n\nThe fee is 100 USD. Pay with a bank card.", False),
        ("## Links\n\n- Fees page (2024-2025, outdated): https://example.com", False),
    ],
)
def test_unconfirmed_wording(tmp_path: Path, section: str, flagged: bool) -> None:
    (document,) = load_document(write(tmp_path, body=section))

    assert document.metadata["needs_confirmation"] is flagged


def test_bom_and_windows_line_endings(tmp_path: Path) -> None:
    path = write(tmp_path)
    path.write_bytes(b"\xef\xbb\xbf" + path.read_text(encoding="utf-8").replace("\n", "\r\n").encode())

    sections = load_document(path)

    assert len(sections) == 3
    assert "\r" not in sections[1].page_content


@pytest.mark.parametrize("field", list(FRONT_MATTER))
def test_missing_field_is_an_error(tmp_path: Path, field: str) -> None:
    with pytest.raises(IngestionError, match=field):
        load_document(write(tmp_path, **{field: None}))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("audience", "public"),
        ("source_type", "blog"),
        ("version", "2026"),
        ("title", '""'),
        ("sources", "[]"),
        ("sources", "fee_brochure"),
    ],
)
def test_invalid_value_is_an_error(tmp_path: Path, field: str, value: str) -> None:
    with pytest.raises(IngestionError, match=field):
        load_document(write(tmp_path, **{field: value}))


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"# No front matter\n\nText.\n",
        b"---\ntitle: Never closed\n",
        b"---\ntitle: [unbalanced\n---\ntext\n",
        b"---\n- a list\n---\ntext\n",
        b"\xff\xfe\x00bad",
    ],
)
def test_malformed_file_is_an_error(tmp_path: Path, content: bytes) -> None:
    path = tmp_path / "broken.md"
    path.write_bytes(content)

    with pytest.raises(IngestionError, match="broken.md"):
        load_document(path)


@pytest.mark.parametrize("body", ["", "\n\n", "# Title only\n\n## Empty section\n"])
def test_document_without_text_is_an_error(tmp_path: Path, body: str) -> None:
    with pytest.raises(IngestionError, match="no text"):
        load_document(write(tmp_path, body=body))


def test_notes_files_are_skipped(tmp_path: Path) -> None:
    write(tmp_path)
    (tmp_path / "_NOTES.md").write_text("no front matter", encoding="utf-8")

    assert {doc.metadata["file_name"] for doc in load_knowledge_base(tmp_path)} == {"sample.md"}


def test_one_bad_file_stops_the_load(tmp_path: Path) -> None:
    write(tmp_path)
    write(tmp_path, name="second.md", doc_id="second", audience=None)

    with pytest.raises(IngestionError, match="second.md"):
        load_knowledge_base(tmp_path)


def test_duplicate_doc_id_is_an_error(tmp_path: Path) -> None:
    write(tmp_path)
    write(tmp_path, name="copy.md")

    with pytest.raises(IngestionError, match="already used"):
        load_knowledge_base(tmp_path)


def test_empty_or_missing_directory_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(IngestionError, match="No knowledge base documents"):
        load_knowledge_base(tmp_path)
    with pytest.raises(IngestionError, match="not found"):
        load_knowledge_base(tmp_path / "absent")


def test_real_knowledge_base() -> None:
    sections = load_knowledge_base(KNOWLEDGE_BASE)
    expected_files = {p.name for p in KNOWLEDGE_BASE.glob("*.md") if not p.name.startswith("_")}

    assert {doc.metadata["file_name"] for doc in sections} == expected_files
    assert {doc.metadata["doc_id"] for doc in sections if doc.metadata["audience"] == "internal"} == {
        "escalation"
    }
    # Introductions may lack a citation and the internal escalation list has none,
    # but every headed section an applicant can retrieve must have one.
    uncited = [
        doc.metadata["section"]
        for doc in sections
        if doc.metadata["audience"] == "customer"
        and " > " in doc.metadata["section"]
        and not doc.metadata["source_pages"]
    ]
    assert uncited == []
