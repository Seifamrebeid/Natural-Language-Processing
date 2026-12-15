# Embeddings, Vector Store and Retrieval

`src/retrieval/store.py` embeds the chunks, keeps them in a persistent [Chroma](https://www.trychroma.com) index, and searches it. The graph's `retrieve` node calls `retrieve()`.

```python
from src.retrieval.store import build_index, retrieve

build_index()  # chunk the knowledge base, embed it, replace the saved index
chunks = retrieve("How much is Law per semester?", "applicant")
chunks = retrieve("75% in Thanaweya Amma, how much is Engineering?", "applicant",
                  doc_hints=["fee_categories", "tuition_fees"])
```

Command line (Ollama must be running):

```bash
python -m src.retrieval.store --build                       # (re)build the index
python -m src.retrieval.store "What is the refund policy?"  # search it
python -m src.retrieval.store "staff cases" --role reviewer --docs escalation
```

## How it works

| Setting | Value | Where |
|---|---|---|
| Embedding model | `nomic-embed-text` through Ollama | `EMBEDDING_MODEL` |
| Index location | `vectorstore/` (not committed) | `VECTOR_STORE_DIR` |
| Chunks per search | 4 | `TOP_K` |
| "Nothing found" cut-off | 0.62 | `RETRIEVAL_MIN_SCORE` |

- **Indexed text:** each chunk is stored and embedded with its section path and version in front, for example `Tuition Fees 2026-2027 > Bachelor tuition per semester (version 2026-2027)`. Fee chunks therefore say which year they belong to. This text is what `RetrievedChunk.text` returns.
- **Metadata:** every chunk keeps all `ChunkMetadata` fields. The Chroma ID is the `chunk_id`.
- **Score:** cosine similarity (1 means identical direction); higher is better. Results come back best first.
- **Rebuilding:** `build_index()` replaces the whole index, so there are never duplicates. Rebuild after any knowledge-base change.

## Access control

`retrieve()` takes the user's role and filters on `ALLOWED_AUDIENCES[role]` **inside the Chroma query**. An applicant can never receive an `audience: internal` chunk (such as `escalation.md`), not even by naming it in `doc_hints`. An unknown role raises `ValueError`, so access is denied by default. There is no login: the UI sets the role (see decision D8).

## Multi-step questions

The search always covers all documents the role may see. With `doc_hints`, each hinted document is also searched on its own for `TOP_K - 1` chunks, so one document cannot crowd out another and a wrong hint cannot hide the answer.

When a result is one piece of a split section (a long fee table), the other pieces are added next to it, in order and with the same score, so a table always arrives complete. A search can therefore return more than `TOP_K` chunks.

## Fee tables by program name

A table that is mostly numbers matches a short question poorly: for "How much is Law per semester?" the tuition table ranked 7th, below the text about extra fees. So when a question asks about money and names a program that has its own row in a `tuition_fees` table, that table is always included.

## Empty result

`retrieve()` returns an empty list when nothing is found or when even the best chunk scores below `RETRIEVAL_MIN_SCORE`. The cut-off looks only at the best chunk, because a chunk the answer needs can score lower than the best one (the Engineering fee row for a 75% question scores 0.608 while its best chunk scores 0.637).

The default 0.62 was chosen from measurements with `nomic-embed-text`: the best chunk scored 0.647 or more for all 13 labelled admission questions and 0.601 or less for 5 off-topic questions. The margin is small and the sample is small, so treat 0.62 as a starting value; Task 14 should re-measure it on the full test set. Telling off-topic questions from admission questions is mainly the router's job (Task 8); the cut-off is a second safety net.

## Errors

`RetrievalError` is raised, with the fix in the message, when the index is missing or empty (run `--build`), when the knowledge base, chunk sizes or embedding model changed after the index was built (run `--build` again), when there are no chunks to index, when the index is damaged or was built with another embedding model (delete the folder and build it again), or when Ollama or the embedding model cannot be reached.

## Tests

`tests/test_retrieval.py`:

- **Fast tests** use `FakeEmbeddings`, a labelled word-counting stand-in, and check ranking, metadata, the audience filter, `doc_hints`, empty results, saving, rebuilding and errors. They say nothing about search quality.
- **One test uses the real model** and is skipped when Ollama is not running. It builds an index from the real knowledge base and checks that the expected document appears in the top 4 for 13 labelled questions, that 5 off-topic questions return nothing, that a multi-step question finds both documents, and that the internal escalation document is hidden from applicants and visible to reviewers.

Measured result (11 December 2026, `nomic-embed-text`): 13 of 13 labelled questions found their document in the top 4. The questions are written from the knowledge base by the person who also tuned the cut-off, so this is a development result, not an unbiased one.

## Known limits

- Search is by meaning only; there is no keyword or reranking step. A question that names a program but no document may rank a related chunk first.
- "Top 4" is by chunk, so a topic spread over many chunks (for example the three tuition table pieces) can fill the list with one document.
- The index is rebuilt in full; there is no incremental update.

## Score tables and the Aswan branch

- When the classifier hints `fee_categories`, or the query holds a percentage score, `retrieve()` adds every score table it did not already find. A table of numbers can rank too low to be picked by meaning alone.
- The graph's retrieve node then drops the table for a certificate the question rules out (Egyptian or equivalent), and all `aswan_branch` chunks unless the question names Aswan or South Valley. It reads the applicant's question, not the rewritten query.
