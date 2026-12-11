"""Split loaded sections into chunks that fit CHUNK_SIZE (decision D9).

A section that fits stays whole. A longer table or list is split between rows or
items, and every piece repeats the heading, the notes around it and the table
header. Longer plain text is split with CHUNK_OVERLAP characters of overlap.
Run `python -m src.ingestion.chunker` to print the chunks.
"""

import re

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from src.config import load_settings
from src.ingestion.loader import IngestionError, load_knowledge_base

_HEADING = re.compile(r"^#{1,6}[ \t]")
_LIST_ITEM = re.compile(r"^(?:[-*+]|\d+\.)[ \t]")
_TABLE_SEPARATOR = re.compile(r"^\|[ \t:|-]+\|?[ \t]*$")

# A block is ("text" | "table" | "list", its paragraph lines, rows or items).
Block = tuple[str, list[str]]


def chunk_documents(
    documents: list[Document],
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[Document]:
    """Return the chunks of all sections, each with `chunk_id` and `chunk_index`.

    Indexes count up through each document in the order the sections are given.
    Sizes default to CHUNK_SIZE and CHUNK_OVERLAP, in characters. A single table
    row or list item is never cut, so its chunk can be longer than the limit.
    """
    if chunk_size is None or chunk_overlap is None:
        settings = load_settings()
        chunk_size = settings.chunk_size if chunk_size is None else chunk_size
        chunk_overlap = settings.chunk_overlap if chunk_overlap is None else chunk_overlap
    if chunk_size <= 0 or not 0 <= chunk_overlap < chunk_size:
        raise ValueError("chunk_overlap must be at least 0 and smaller than chunk_size")

    chunks: list[Document] = []
    next_index: dict[str, int] = {}
    for document in documents:
        doc_id = document.metadata.get("doc_id")
        if not doc_id:
            raise IngestionError("Cannot chunk a document without a 'doc_id'")
        text = document.page_content.strip()
        if not text:
            raise IngestionError(f"{doc_id}: cannot chunk an empty section")

        pieces = [text] if len(text) <= chunk_size else _split(text, chunk_size, chunk_overlap)
        for piece in pieces:
            index = next_index.get(doc_id, 0)
            next_index[doc_id] = index + 1
            chunks.append(
                Document(
                    page_content=piece,
                    metadata={
                        **document.metadata,
                        "chunk_id": f"{doc_id}:{index}",
                        "chunk_index": index,
                    },
                )
            )
    return chunks


def _split(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    """Split one section that is longer than `chunk_size`."""
    lines = text.split("\n")
    body_start = 0
    while body_start < len(lines) and (
        not lines[body_start].strip() or _HEADING.match(lines[body_start])
    ):
        body_start += 1
    heading = "\n".join(lines[:body_start]).strip()
    blocks = _parse_blocks(lines[body_start:])

    groups = [i for i, (kind, _) in enumerate(blocks) if kind != "text"]
    if not groups:
        return _split_prose(heading, "\n".join(lines[body_start:]).strip(), chunk_size, chunk_overlap)

    def paragraphs(start: int, end: int) -> list[str]:
        return ["\n".join(units) for _, units in blocks[start:end]]

    # Notes before the first and after the last table or list apply to all of it.
    lead = paragraphs(0, groups[0])
    tail = paragraphs(groups[-1] + 1, len(blocks))

    pieces: list[str] = []
    for position, index in enumerate(groups):
        kind, units = blocks[index]
        # Notes between two groups are kept with both, so neither loses them.
        before = paragraphs(groups[position - 1] + 1, index) if position > 0 else []
        after = (
            paragraphs(index + 1, groups[position + 1]) if position + 1 < len(groups) else []
        )
        header: list[str] = []
        if kind == "table" and len(units) > 2 and _TABLE_SEPARATOR.match(units[1]):
            header, units = units[:2], units[2:]

        def build(rows: list[str]) -> str:
            body = "\n".join([*header, *rows])
            parts = [heading, *lead, *before, body, *after, *tail]
            return "\n\n".join(part for part in parts if part)

        rows: list[str] = []
        for unit in units:
            if rows and len(build([*rows, unit])) > chunk_size:
                pieces.append(build(rows))
                rows = []
            rows.append(unit)
        pieces.append(build(rows))
    return pieces


def _parse_blocks(lines: list[str]) -> list[Block]:
    """Group lines into paragraphs, tables (one unit per row) and lists (per item)."""
    blocks: list[Block] = []
    after_blank = False
    for line in lines:
        if not line.strip():
            after_blank = True
            continue
        last = blocks[-1][0] if blocks else None
        if line.startswith("|"):
            kind = "table"
        elif _LIST_ITEM.match(line):
            kind = "list"
        elif last == "list" and line[0].isspace():
            blocks[-1][1][-1] += "\n" + line  # continuation of the item above
            after_blank = False
            continue
        else:
            kind = "text"

        # A blank line ends a paragraph or table, but not a list.
        if kind == last and (kind == "list" or not after_blank):
            blocks[-1][1].append(line)
        else:
            blocks.append((kind, [line]))
        after_blank = False
    return blocks


def _split_prose(heading: str, body: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    """Split plain text at paragraph, line or word breaks, repeating the heading."""
    room = max(chunk_size - len(heading) - 2, 1)
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=room, chunk_overlap=min(chunk_overlap, room - 1)
    )
    return ["\n\n".join(part for part in (heading, piece) if part) for piece in splitter.split_text(body)]


if __name__ == "__main__":
    for chunk in chunk_documents(load_knowledge_base()):
        info = chunk.metadata
        print(f"--- {info['chunk_id']} | {len(chunk.page_content)} chars | {info['section']}")
        print(chunk.page_content)
