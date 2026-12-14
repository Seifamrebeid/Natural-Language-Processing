# AASTMT Admissions Assistant (Agentic RAG)

An Agentic Retrieval-Augmented Generation (RAG) assistant that answers admission questions for the Arab Academy for Science, Technology and Maritime Transport (AASTMT).

> **Student project built on official AASTMT admission documents.** The assistant itself is not an official AASTMT service. Confirm any fee, date, or rule with the Academy (19838, www.aast.edu).

> **Project status:** Planning and setup. The knowledge base, a dependency file, the configuration module, document ingestion, chunking and the vector store with retrieval exist. The LangGraph workflow (routing, retrieval to answer, evaluation and retries) and the model client exist and are tested with a stand-in model ([details](DOCS/graph/GRAPH.md)). Human review pauses the graph and resumes it after a reviewer's decision (tested with a stand-in model). The FastAPI service in front of the graph exists and is tested; the React interface is not implemented yet.

## Project Scope

The assistant is intended to answer questions about:

- Colleges, programs, and branches.
- Tuition fees and the score-based fee categories.
- Scholarships and discounts.
- Payment, deadlines, and refunds.
- Admission requirements, documents, and tests.
- School certificates (Egyptian secondary, American, IGCSE, IB) and transfers.
- International dual degrees.

It should cite its sources, say when the knowledge base does not contain enough evidence, and pass complaints, exception requests, and individual eligibility questions to a human. It does not make admission decisions or access applicant records.

## Data Sources

The knowledge base is in `data/knowledge_base/`, translated into English from two Arabic AASTMT documents:

- The admission fair FAQ (minimum scores dated 2023-2024).
- The 2026-2027 fee brochure. Where the two disagree, the brochure is used.

It also uses an English summary of additional details (study durations, the Aswan branch, campuses, how to apply), compiled from AASTMT pages and not an official document.

The translation was produced with an AI assistant and **checked against the sources with AI assistance, without a separate line-by-line human review**. The Arabic originals are authoritative. Removed conflicts and items needing confirmation are listed in `data/knowledge_base/_NOTES.md`. The team has permission to publish the FAQ content.

How the files are loaded, and the accepted format, is described in [Knowledge-base ingestion](DOCS/ingestion/INGESTION.md). How they are indexed and searched is in [Retrieval](DOCS/retrieval/RETRIEVAL.md).

The Bitext CSV in `data/raw/` belongs to an earlier project idea and is not used.

## Planned Workflow

```mermaid
flowchart TD
    A[Applicant question] --> V[Validate input]
    V --> B[Classify intent, complexity and data source]
    B -->|Admission or fee question| C[Retrieve documents]
    B -->|General conversation| H[Conversational response]
    B -->|Out of scope| I[Safe scope response]
    B -->|Complaint or exception| G[Pause for human review]
    C --> D[Draft answer]
    D --> E{Evaluate}
    E -->|Supported| J[Answer with sources]
    E -->|Weak, retries remain| F[Refine query]
    F --> C
    E -->|Weak, retry limit reached| G
    G --> K[Reviewer decides, graph resumes]
```

This is the intended design, not a description of implemented behavior. The state, routes, data formats and graph interface are in [Architecture](DOCS/architecture/ARCHITECTURE.md), and their tradeoffs in the [decision log](DOCS/architecture/DECISIONS.md). The team approved them on 2026-12-11.

## Setup

Requirements: [Miniconda](https://docs.conda.io/en/latest/miniconda.html) and [Ollama](https://ollama.com). No API key is needed for the default local model. The optional Gemini model needs one, and sends questions and retrieved text to Google.

```bash
conda create -n admissions-rag python=3.11
conda env config vars set -n admissions-rag PYTHONNOUSERSITE=1
conda activate admissions-rag
pip install -r requirements.txt
ollama pull qwen3:8b
ollama pull nomic-embed-text
cp .env.example .env
```

`PYTHONNOUSERSITE=1` stops the environment from using packages installed in your user folder. Without it, `pip` can skip a requirement that is already there and leave the environment incomplete.

### Environment Variables

| Variable | Default | Meaning |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama server address |
| `LLM_MODEL` | `qwen3:8b` | Language model; use a smaller one on weaker laptops |
| `LLM_PROVIDER` | `ollama` | `ollama` (local) or `gemini` (hosted by Google) |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Model used with `gemini` |
| `GEMINI_REQUESTS_PER_MINUTE` | `14` | Calls wait at this rate instead of failing |
| `GOOGLE_API_KEY` | none | Only for `gemini`; keep it in `.env` |
| `LLM_CONTEXT_TOKENS` | `8192` | Model context window; a smaller one can silently cut long prompts |
| `EMBEDDING_MODEL` | `nomic-embed-text` | Embedding model |
| `KNOWLEDGE_BASE_DIR` | `data/knowledge_base` | Source documents |
| `VECTOR_STORE_DIR` | `vectorstore` | Generated index (not committed) |
| `SAMPLE_QUERIES_PATH` | `data/sample_queries.json` | Labeled test questions |
| `CHUNK_SIZE`, `CHUNK_OVERLAP` | `1000`, `150` | Chunking, in characters |
| `TOP_K` | `4` | Chunks retrieved per search |
| `RETRIEVAL_MIN_SCORE` | `0.62` | If the best chunk scores below this similarity, the search returns nothing |
| `QUALITY_THRESHOLD` | `0.7` | Minimum evaluation score |
| `MAX_RETRIES` | `2` | Query refinement limit |
| `MAX_QUERY_CHARS` | `1000` | Input length limit |
| `REVIEWER_API_KEY` | none | Shared key for the reviewer endpoints; keep it in `.env`. Empty refuses every reviewer request |
| `API_ALLOWED_ORIGINS` | `http://localhost:5173` | Browser origins allowed to call the API, comma-separated; `*` is refused |

## Running the Application

The React interface is not built yet. The HTTP API it will use runs with (Ollama running, index built):

```bash
uvicorn src.api.app:app --port 8000
```

Interactive API documentation is then at http://localhost:8000/docs. The endpoints are listed in [section 9 of the architecture](DOCS/architecture/ARCHITECTURE.md#9-graph-input-and-output-api).

To ask the graph one question from the command line (Ollama running, index built):

```bash
python -m src.graph.workflow "How much is Law per semester?"
```

To build the search index and try a question (Ollama must be running):

```bash
python -m src.retrieval.store --build
python -m src.retrieval.store "What is the refund policy?"
```

## Evaluation Plan

- Route accuracy on team-written test questions.
- Retrieval relevance against expected source documents.
- Answer faithfulness and groundedness.
- Retry and human-escalation behavior.
- Latency per route and end to end.

Only measured results are reported.

## Security and Privacy

- Never hardcode or expose credentials.
- Validate input and treat retrieved documents as data, not instructions.
- Filter internal documents before retrieval.
- Collect only necessary personal information and mask it in logs.
- Use no real applicant data.

## Repository Documentation

- [Project instructions](DOCS/instructions/PROJECT_INSTRUCTIONS.md)
- [Team tasks and checkpoints](DOCS/planning/TEAM_TASK_DIVISION.md)
- [Architecture and shared contracts](DOCS/architecture/ARCHITECTURE.md)
- [Architecture decision log](DOCS/architecture/DECISIONS.md)
- [Knowledge-base ingestion](DOCS/ingestion/INGESTION.md)
- [Embeddings, vector store and retrieval](DOCS/retrieval/RETRIEVAL.md)
- [Security and privacy checklist](DOCS/security/CHECKLIST.md)
- [Course project specification](DOCS/requirements/Agentic%20RAG%20System%20Project.pdf)

## Team

- Seif
- Mohamed
- Abdullah
- Ahmed

All members contribute using their personal GitHub accounts, work through feature branches and pull requests, and review teammates' work. See the [Mandatory GitHub Workflow](DOCS/instructions/PROJECT_INSTRUCTIONS.md#mandatory-github-workflow).
