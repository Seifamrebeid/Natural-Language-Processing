# Knowledge-Base Ingestion

`src/ingestion/loader.py` turns the Markdown files in the knowledge base into LangChain `Document`s, one per section. `src/ingestion/chunker.py` then splits long sections into chunks (see [Chunking](#chunking)).

```python
from src.ingestion.loader import load_knowledge_base

documents = load_knowledge_base()  # reads KNOWLEDGE_BASE_DIR
```

To list what gets loaded: `python -m src.ingestion.loader`.

## Accepted format

- UTF-8 Markdown files (`.md`) directly inside the knowledge-base directory. Subfolders and other file types are ignored.
- Files whose names start with `_` are team notes and are skipped.
- Each file starts with YAML front matter between two `---` lines, followed by the text.
- One `#` heading for the document title. `##` and deeper headings start new sections. The loader does not parse fenced code blocks, so a line starting with `#` inside one would be read as a heading.
- Page citations are written as `Source: <document>, page N.` and end with a period.

### Front matter

All fields are required.

| Field | Value |
|---|---|
| `title` | Text |
| `doc_id` | Text, unique across the knowledge base |
| `version` | Text; quote it (`"2026-2027"`) |
| `source_type` | `translation`, `compiled_summary` or `team_policy` |
| `sources` | Non-empty list of source keys (listed in `_NOTES.md`) |
| `audience` | `customer` or `internal` |
| `language` | Text, for example `en` |

## Output

`page_content` is the section's text, starting with its heading. The metadata names match the chunk metadata proposed in Task 3 ([pull request #11](https://github.com/Seifamrebeid/NLP-PROJECT/pull/11)). All values are scalars, so they can be stored in Chroma.

| Field | Value |
|---|---|
| `title`, `doc_id`, `version`, `source_type`, `audience`, `language` | From the front matter |
| `sources` | The list joined with `", "` |
| `file_name` | For example `tuition_fees.md` |
| `section` | Heading path, for example `Tuition Fees 2026-2027 > Other fees` |
| `source_pages` | The section's citations joined with `"; "`. A section with none takes the nearest one above it, and is empty if there is none |
| `needs_confirmation` | `true` if the section says "needs confirmation", asks to confirm something with someone ("confirm ... with" in one sentence), or has a heading starting with "Outdated" |

`chunk_id` and `chunk_index` are added by chunking.

## Chunking

```python
from src.ingestion.chunker import chunk_documents

chunks = chunk_documents(documents)  # uses CHUNK_SIZE and CHUNK_OVERLAP
```

To print every chunk: `python -m src.ingestion.chunker`.

| Section | What happens |
|---|---|
| Fits `CHUNK_SIZE` (1000 characters) | Kept whole, as one chunk |
| Longer, with a table or list | Split between rows or items. Every piece repeats the heading, the notes around the table or list, and the table header |
| Longer, plain text | Split at paragraph, line or word breaks with `CHUNK_OVERLAP` (150) characters of overlap, repeating the heading |

Every chunk keeps its section's metadata and gets `chunk_index` (position in its document, from 0) and `chunk_id` (`<doc_id>:<chunk_index>`). The same files and settings give the same IDs.

With the default settings the knowledge base's 101 sections become 105 chunks. Only two sections are split, both fee tables, into three pieces each: *Bachelor tuition per semester* (`tuition_fees.md`) and *Dual degree programs and fees per semester* (`international_programs.md`).

A single table row or list item is never cut, so one longer than `CHUNK_SIZE` makes a longer chunk. None does today.

## Errors

The loader raises `IngestionError`, naming the file, and loads nothing if any file has: a missing or invalid front matter block, a missing or invalid field, text that is not UTF-8, no text, or a `doc_id` already in use. A missing or empty knowledge-base directory is also an error. A document is never skipped silently, and one with an unknown `audience` is never treated as public.

## Documents in scope

All 13 files below are in scope, as of knowledge-base commit `57d67dd` (11 December 2026). Each has version `2026-2027`. The version names the fee year; some content in the files is older and says so.

| File | Audience | Source type | Sections |
|---|---|---|---|
| `about_aast.md` | customer | compiled_summary | 3 |
| `admission_requirements.md` | customer | translation | 8 |
| `aswan_branch.md` | customer | compiled_summary | 7 |
| `campuses.md` | customer | compiled_summary | 10 |
| `certificates.md` | customer | translation | 7 |
| `discounts.md` | customer | translation | 9 |
| `escalation.md` | internal | team_policy | 3 |
| `fee_categories.md` | customer | translation | 4 |
| `international_programs.md` | customer | translation | 7 |
| `payment_and_refunds.md` | customer | translation | 7 |
| `programs.md` | customer | translation | 22 |
| `transfers.md` | customer | translation | 6 |
| `tuition_fees.md` | customer | translation | 8 |

## Checks and known limits

`tests/test_loader.py` covers representative, empty and malformed input, and loads the real knowledge base. `tests/test_chunker.py` covers short sections, missing fields and chunk boundaries, and checks that no line or table header of the real knowledge base is lost. Run them with `pytest`.

- `escalation.md` has no page citations, and the introductions of `campuses.md`, `programs.md` and `tuition_fees.md` have none. Their `source_pages` is empty.
- `needs_confirmation` matches only the wording above. Other phrasings, such as "check with admissions" or "may be out of date", are not flagged.
- Nothing filters on `audience` yet; retrieval must do that (Task 7).
- The loader does not check whether the content matches the original PDFs (Task 2 covers that).
