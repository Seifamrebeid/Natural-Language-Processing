"""Load the Markdown knowledge base into one LangChain Document per section.

The accepted file format and the metadata fields are described in
DOCS/ingestion/INGESTION.md. Run `python -m src.ingestion.loader` to list
what gets loaded.
"""

import re
from pathlib import Path

import yaml
from langchain_core.documents import Document

from src.config import load_settings

TEXT_FIELDS = ("title", "doc_id", "version", "source_type", "audience", "language")
ALLOWED_VALUES = {
    "audience": ("customer", "internal"),
    "source_type": ("translation", "compiled_summary", "team_policy"),
}

_FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---[ \t]*(?:\n|\Z)", re.DOTALL)
_HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*$")
# A citation such as "Source: Fee brochure, page 2; Admission FAQ, page 7."
_SOURCE = re.compile(r"Source:\s*(.+?)\.(?=\s|$)", re.MULTILINE)
# Unconfirmed: "needs confirmation", a request to confirm something with someone
# ("Confirm them with the finance office"), or a section headed "Outdated ...".
_NEEDS_CONFIRMATION = re.compile(
    r"needs confirmation|\bconfirm\b[^.\n]*?\bwith\b|^#{2,6}[ \t]+outdated\b",
    re.IGNORECASE | re.MULTILINE,
)


class IngestionError(ValueError):
    """The knowledge base cannot be loaded as it is."""


def load_knowledge_base(directory: Path | None = None) -> list[Document]:
    """Load every indexable file; files starting with `_` are team notes.

    Any invalid file stops the load, so a document is never dropped silently.
    """
    directory = directory or load_settings().knowledge_base_dir
    if not directory.is_dir():
        raise IngestionError(f"Knowledge base directory not found: {directory}")

    paths = sorted(p for p in directory.glob("*.md") if not p.name.startswith("_"))
    if not paths:
        raise IngestionError(f"No knowledge base documents in {directory}")

    documents: list[Document] = []
    seen_ids: dict[str, str] = {}
    for path in paths:
        sections = load_document(path)
        doc_id = sections[0].metadata["doc_id"]
        if doc_id in seen_ids:
            raise IngestionError(
                f"{path.name}: doc_id '{doc_id}' is already used by {seen_ids[doc_id]}"
            )
        seen_ids[doc_id] = path.name
        documents.extend(sections)
    return documents


def load_document(path: Path) -> list[Document]:
    """Load one file as a list of sections with their metadata."""
    try:
        # utf-8-sig drops a byte order mark; read_text also normalizes CRLF.
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as error:
        raise IngestionError(f"{path.name}: file is not valid UTF-8") from error

    match = _FRONT_MATTER.match(text)
    if match is None:
        raise IngestionError(f"{path.name}: missing front matter between '---' lines")

    metadata = _parse_front_matter(match.group(1), path.name)
    sections = _split_sections(text[match.end() :], metadata)
    if not sections:
        raise IngestionError(f"{path.name}: document has no text")
    return sections


def _parse_front_matter(block: str, file_name: str) -> dict[str, str]:
    try:
        data = yaml.safe_load(block)
    except yaml.YAMLError as error:
        raise IngestionError(f"{file_name}: invalid YAML in front matter") from error
    if not isinstance(data, dict):
        raise IngestionError(f"{file_name}: front matter must be 'key: value' lines")

    metadata: dict[str, str] = {}
    for field in TEXT_FIELDS:
        value = data.get(field)
        if not isinstance(value, str) or not value.strip():
            raise IngestionError(
                f"{file_name}: '{field}' is missing or is not text (quote numbers)"
            )
        metadata[field] = value.strip()

    for field, allowed in ALLOWED_VALUES.items():
        if metadata[field] not in allowed:
            raise IngestionError(
                f"{file_name}: '{field}' must be one of {', '.join(allowed)}"
            )

    sources = data.get("sources")
    if (
        not isinstance(sources, list)
        or not sources
        or not all(isinstance(item, str) and item.strip() for item in sources)
    ):
        raise IngestionError(f"{file_name}: 'sources' must be a non-empty list of text")

    # Vector store metadata must be scalar, so the list becomes one string.
    metadata["sources"] = ", ".join(item.strip() for item in sources)
    metadata["file_name"] = file_name
    return metadata


def _split_sections(body: str, metadata: dict[str, str]) -> list[Document]:
    """Cut the body at each `##` or deeper heading, keeping the heading path."""
    blocks: list[tuple[list[str], list[str]]] = [([metadata["title"]], [])]
    parents: list[tuple[int, str]] = []
    for line in body.split("\n"):
        heading = _HEADING.match(line)
        # The single `#` heading is the document title and stays in the first block.
        if heading and len(heading.group(1)) > 1:
            level, name = len(heading.group(1)), heading.group(2)
            parents = [(lvl, text) for lvl, text in parents if lvl < level]
            parents.append((level, name))
            path = [metadata["title"], *(text for _, text in parents)]
            blocks.append((path, [line]))
        else:
            blocks[-1][1].append(line)

    documents: list[Document] = []
    source_pages = ""
    for path, lines in blocks:
        content = "\n".join(lines).strip()
        # A section without its own citation keeps the nearest one above it.
        own = dict.fromkeys(_SOURCE.findall(content))
        if own:
            source_pages = "; ".join(own)
        if not any(line.strip() and not _HEADING.match(line) for line in lines):
            continue  # heading only: its text is in the subsections
        documents.append(
            Document(
                page_content=content,
                metadata={
                    **metadata,
                    "section": " > ".join(path),
                    "source_pages": source_pages,
                    "needs_confirmation": bool(_NEEDS_CONFIRMATION.search(content)),
                },
            )
        )
    return documents


if __name__ == "__main__":
    for document in load_knowledge_base():
        info = document.metadata
        flag = "  [needs confirmation]" if info["needs_confirmation"] else ""
        print(
            f"{info['doc_id']} v{info['version']} ({info['audience']}) | "
            f"{info['section']} | {info['source_pages'] or 'no page citation'}{flag}"
        )
