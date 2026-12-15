"""Embed the chunks, keep them in a persistent Chroma index and search it.

`retrieve()` is the interface the graph uses. It filters by the user's role
inside the vector-store query, so internal-only text never leaves the store for
an applicant. See DOCS/retrieval/RETRIEVAL.md. Command line:

    python -m src.retrieval.store --build
    python -m src.retrieval.store "How much is Law?" [--role reviewer] [--docs a,b]
"""

import argparse
import hashlib
import re
from collections.abc import Iterator
from contextlib import contextmanager
from typing import cast

import httpx
import ollama
from chromadb.errors import ChromaError
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_ollama import OllamaEmbeddings

from src.config import Settings, load_settings
from src.ingestion.chunker import chunk_documents
from src.ingestion.loader import load_knowledge_base
from src.schemas import ALLOWED_AUDIENCES, ChunkMetadata, RetrievedChunk, UserRole
from src.table_rows import names_a_row

COLLECTION = "admissions_kb"
FINGERPRINT_FILE = "built_from.txt"
CUSTOM_CHUNKS = "chunks given by the caller"  # in tests: nothing to compare with

FEE_DOCUMENT = "tuition_fees"
_ASKS_FOR_A_FEE = re.compile(r"how much|fee|tuition|cost|price|\bpay", re.IGNORECASE)

CATEGORY_DOCUMENT = "fee_categories"
_HAS_A_SCORE = re.compile(r"\d\s*(?:%|percent)", re.IGNORECASE)


class RetrievalError(RuntimeError):
    """The index or the embedding model cannot be used; the message says what to do."""


def default_embeddings(settings: Settings | None = None) -> Embeddings:
    settings = settings or load_settings()
    return OllamaEmbeddings(model=settings.embedding_model, base_url=settings.ollama_base_url)


def indexed_text(chunk: Document) -> str:
    """The text that is embedded and stored: the chunk with its place and year in front.

    The chunk itself often does not say which year a fee belongs to, so the title
    path and version go in front, for both search and the answer's evidence.
    """
    info = chunk.metadata
    return f"{info['section']} (version {info['version']})\n\n{chunk.page_content}"


def index_fingerprint(settings: Settings) -> str:
    """Identifies what the index is built from: the documents, chunk sizes and embedding model."""
    digest = hashlib.sha256(
        f"{settings.chunk_size}/{settings.chunk_overlap}/{settings.embedding_model}".encode()
    )
    for path in sorted(settings.knowledge_base_dir.glob("[!_]*.md")):
        # The same file can have Windows line endings on one machine only.
        digest.update(path.name.encode() + path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def _check_index_is_current(settings: Settings) -> None:
    """An old index would answer with old fees and look right, so it is an error."""
    saved = settings.vector_store_dir / FINGERPRINT_FILE
    if not saved.is_file() or saved.read_text(encoding="utf-8") not in (CUSTOM_CHUNKS, index_fingerprint(settings)):
        raise RetrievalError(
            "The knowledge base or its settings changed after the index was built. "
            "Build it again with: python -m src.retrieval.store --build"
        )


def build_index(
    chunks: list[Document] | None = None,
    embeddings: Embeddings | None = None,
    settings: Settings | None = None,
) -> int:
    """Embed the chunks and replace the saved index with them; returns the chunk count."""
    settings = settings or load_settings()
    fingerprint = CUSTOM_CHUNKS if chunks is not None else index_fingerprint(settings)
    if chunks is None:
        chunks = chunk_documents(load_knowledge_base(settings.knowledge_base_dir))
    if not chunks:
        raise RetrievalError("No chunks to index")

    with _readable_errors(settings):
        store = _open(embeddings or default_embeddings(settings), settings)
        store.reset_collection()
        store.add_texts(
            texts=[indexed_text(chunk) for chunk in chunks],
            metadatas=[chunk.metadata for chunk in chunks],
            ids=[chunk.metadata["chunk_id"] for chunk in chunks],
        )
    (settings.vector_store_dir / FINGERPRINT_FILE).write_text(fingerprint, encoding="utf-8")
    return len(chunks)


def retrieve(
    query: str,
    user_role: UserRole | str,
    doc_hints: list[str] | None = None,
    top_k: int | None = None,
    min_score: float | None = None,
    embeddings: Embeddings | None = None,
    settings: Settings | None = None,
) -> list[RetrievedChunk]:
    """Return the best chunks for `query`, highest score first; [] if nothing is useful.

    Nothing is useful when no chunk is found or the best score is below `min_score`.

    `user_role` decides which audiences may be searched (unknown roles raise
    ValueError). With `doc_hints`, each hinted document is searched separately so
    one document cannot crowd out the other. `score` is cosine similarity.
    """
    settings = settings or load_settings()
    audiences = [a.value for a in ALLOWED_AUDIENCES[UserRole(user_role)]]
    top_k = settings.top_k if top_k is None else top_k
    min_score = settings.retrieval_min_score if min_score is None else min_score
    if top_k < 1:
        raise ValueError("top_k must be at least 1")
    if not query.strip():
        return []

    with _readable_errors(settings):
        store = _open(embeddings or default_embeddings(settings), settings)
        if store._collection.count() == 0:
            raise RetrievalError(
                "The index is empty or missing. Build it with: python -m src.retrieval.store --build"
            )
        _check_index_is_current(settings)

        allowed: dict = {"audience": {"$in": audiences}}
        # Hints only add to the general search, so a wrong hint cannot hide the answer.
        searches = [(allowed, top_k)]
        for hint in dict.fromkeys(doc_hints or []):
            searches.append(({"$and": [allowed, {"doc_id": hint}]}, max(1, top_k - 1)))

        found: dict[str, RetrievedChunk] = {}
        for where, k in searches:
            for document, distance in store.similarity_search_with_score(query, k=k, filter=where):
                metadata = cast(ChunkMetadata, document.metadata)
                found[metadata["chunk_id"]] = RetrievedChunk(
                    text=document.page_content, metadata=metadata, score=1.0 - distance
                )

        ranked = sorted(found.values(), key=lambda chunk: chunk["score"], reverse=True)
        # Judge the best match only: a needed chunk can score lower than the best one.
        if not ranked or ranked[0]["score"] < min_score:
            return []
        if _ASKS_FOR_A_FEE.search(query):
            ranked += _named_fee_tables(store, allowed, query, found)
        # The classifier's hint survives query refinement, which may drop the score.
        if CATEGORY_DOCUMENT in (doc_hints or []) or _HAS_A_SCORE.search(query):
            ranked += _category_tables(store, allowed, query, found)
        return _whole_sections(store, allowed, ranked)


def _named_fee_tables(
    store: Chroma, allowed: dict, query: str, found: dict[str, RetrievedChunk]
) -> list[RetrievedChunk]:
    """Fee tables that have a row for the program named in the question.

    A table that is mostly numbers matches a short question poorly by meaning, so
    it can rank below text about extra fees. It is found here by its row names.
    """
    where = {"$and": [allowed, {"doc_id": FEE_DOCUMENT}]}
    tables = []
    for document, distance in store.similarity_search_with_score(query, k=100, filter=where):
        metadata = cast(ChunkMetadata, document.metadata)
        if metadata["chunk_id"] not in found and names_a_row(query, document.page_content):
            tables.append(
                RetrievedChunk(text=document.page_content, metadata=metadata, score=1.0 - distance)
            )
    return tables


def _category_tables(
    store: Chroma, allowed: dict, query: str, found: dict[str, RetrievedChunk]
) -> list[RetrievedChunk]:
    """Every score table not already found, so the one for the applicant's
    certificate and branch is never missed. The graph drops the ones that do not apply.
    """
    where = {"$and": [allowed, {"doc_id": CATEGORY_DOCUMENT}]}
    return [
        RetrievedChunk(
            text=document.page_content,
            metadata=cast(ChunkMetadata, document.metadata),
            score=1.0 - distance,
        )
        for document, distance in store.similarity_search_with_score(query, k=100, filter=where)
        if document.metadata["chunk_id"] not in found
    ]


def _whole_sections(
    store: Chroma, allowed: dict, ranked: list[RetrievedChunk]
) -> list[RetrievedChunk]:
    """Add the other pieces of a split section, so a fee table arrives complete.

    The pieces stay together, in document order, with the best piece's score.
    """
    complete: list[RetrievedChunk] = []
    seen: set[tuple[str, str]] = set()
    for chunk in ranked:
        key = (chunk["metadata"]["doc_id"], chunk["metadata"]["section"])
        if key in seen:
            continue
        seen.add(key)
        where = {"$and": [allowed, {"doc_id": key[0]}, {"section": key[1]}]}
        saved = store.get(where=where)
        pieces = sorted(zip(saved["documents"], saved["metadatas"]), key=lambda p: p[1]["chunk_index"])
        complete.extend(
            RetrievedChunk(text=text, metadata=cast(ChunkMetadata, info), score=chunk["score"])
            for text, info in pieces
        )
    return complete


def _open(embeddings: Embeddings, settings: Settings) -> Chroma:
    return Chroma(
        collection_name=COLLECTION,
        embedding_function=embeddings,
        persist_directory=str(settings.vector_store_dir),
        collection_metadata={"hnsw:space": "cosine"},  # score = 1 - cosine distance
    )


@contextmanager
def _readable_errors(settings: Settings) -> Iterator[None]:
    """Turn a failed embedding model or index into a RetrievalError that says what to do."""
    try:
        yield
    except (ConnectionError, httpx.HTTPError, ollama.ResponseError) as error:
        raise RetrievalError(
            f"Cannot use the embedding model '{settings.embedding_model}' at "
            f"{settings.ollama_base_url}. Start Ollama and run: ollama pull "
            f"{settings.embedding_model} ({error})"
        ) from error
    except ChromaError as error:
        # A damaged index, or one built with another embedding model.
        raise RetrievalError(
            f"The index in {settings.vector_store_dir.name}/ cannot be used. Delete that folder and "
            f"build it again with: python -m src.retrieval.store --build ({error})"
        ) from error


def _main() -> None:
    parser = argparse.ArgumentParser(description="Build or search the admissions index.")
    parser.add_argument("query", nargs="?", help="question to search for")
    parser.add_argument("--build", action="store_true", help="(re)build the index")
    parser.add_argument("--role", default="applicant", choices=[r.value for r in UserRole])
    parser.add_argument("--docs", default="", help="comma-separated doc_ids to search")
    parser.add_argument("--min-score", type=float, default=None)
    args = parser.parse_args()

    if args.build:
        print(f"Indexed {build_index()} chunks into {load_settings().vector_store_dir}")
    if args.query:
        hints = [d.strip() for d in args.docs.split(",") if d.strip()]
        results = retrieve(args.query, args.role, hints, min_score=args.min_score)
        if not results:
            print("No useful documents found.")
        for chunk in results:
            info = chunk["metadata"]
            print(f"{chunk['score']:.3f}  {info['chunk_id']}  {info['section']}  [{info['source_pages']}]")
    if not args.build and not args.query:
        parser.print_help()


if __name__ == "__main__":
    _main()
