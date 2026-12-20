# AASTMT Admissions Assistant (Agentic RAG)

An Agentic Retrieval-Augmented Generation (RAG) assistant that answers admission questions for the Arab Academy for Science, Technology and Maritime Transport (AASTMT).

> **Student project built on official AASTMT admission documents.** The assistant itself is not an official AASTMT service. Confirm any fee, date, or rule with the Academy (19838, www.aast.edu).

> **Project status:** the system works from end to end, with a local model and a web interface. Results, known weak points and what is still open are in the [technical report](DOCS/reports/final_report.pdf) and the [integration tests](DOCS/testing/INTEGRATION.md).

![A fee question answered in the chat, with its route trace](results/screenshots/ui-03-multistep-trace.jpg)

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

## Workflow

Each question runs through a LangGraph state graph. Conditional edges choose the path, a counter stops the retry loop after two retries, and two interrupts pause the run for a person.

```mermaid
flowchart TD
    A([Applicant question]) --> V[Validate input]
    V -->|empty, too long or an attack| I[Fixed reply]
    V -->|valid| B[Classify intent, complexity and data source]
    B -->|conversation| H[Conversational reply]
    B -->|out of scope| I
    B -->|complaint, exception or one person's case| G[Mark for human review]
    B -->|admissions question| C[Retrieve documents]
    C -->|found| D[Draft answer with sources]
    C -->|nothing found, retries remain| F[Refine the search query]
    C -->|nothing found, no retries left| G
    D --> E{Evaluate}
    E -->|passed| Z([Result])
    E -->|failed, retries remain| F
    F --> C
    E -->|failed with no retries left, or a source needs confirmation| G
    G --> R{{Interrupt: staff decide}}
    R -->|approve, edit or reject| Z
    R -->|ask the applicant| Q{{Interrupt: applicant replies}}
    Q --> B
    H --> Z
    I --> Z
```

The full diagram, the state schema, the data formats and the API are in [Architecture](DOCS/architecture/ARCHITECTURE.md). The reasons and tradeoffs are in the [decision log](DOCS/architecture/DECISIONS.md).

## Sample Queries

One question for each branch, from [`data/sample_queries.json`](data/sample_queries.json), except the retry example. Type them in the chat.

| Branch | Question | What you should see |
|---|---|---|
| Search, one fact | What is the application fee? | 300 USD, with its source |
| Search, several facts | I got 75% in Thanaweya Amma. How much is Engineering per semester? | Category B: 6260 USD (Egypt/Sudan) or 6455 USD (other countries) |
| Conversation | Hi! What can you help me with? | A short reply, no search |
| Out of scope | Can you write my physics homework? | A fixed reply that points to AASTMT |
| Retry | Can I get my money back? | A **Self-correction** tab with the rewritten search |
| **Human review (interrupt)** | I missed the payment deadline. Can you make an exception for me? | "Waiting for staff". The question appears on the staff page, and the run continues after a decision |
| Human review of a draft | How much is Engineering tuition at the Aswan branch in category A? | "Waiting for staff", because the currency is not confirmed. Staff see the draft |

A model does not always answer the same way, so the wording can differ, and sometimes the number of retries.

## Setup

Requirements: [Miniconda](https://docs.conda.io/en/latest/miniconda.html), [Ollama](https://ollama.com) and, for the interface, [Node.js](https://nodejs.org) 20 or newer. No API key is needed for the default local model. The optional Gemini model needs one, and sends questions and retrieved text to Google.

```bash
git clone https://github.com/Seifamrebeid/Natural-Language-Processing.git
cd Natural-Language-Processing
conda create -n admissions-rag python=3.11
conda env config vars set -n admissions-rag PYTHONNOUSERSITE=1
conda activate admissions-rag
pip install -r requirements.txt
ollama pull qwen3:8b
ollama pull nomic-embed-text
cp .env.example .env
python -m src.retrieval.store --build   # the search index; Ollama must be running
```

To check the setup, run `python -m pytest`. It needs no API key.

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
| `WHISPER_MODEL` | `auto` | Speech-to-text model: `large-v3-turbo` on a GPU, `small` on the CPU, or a name such as `medium` |
| `WHISPER_DEVICE` | `auto` | `auto` (GPU if it works, else CPU), `cuda` or `cpu` |
| `VOICES_DIR` | `voices` | Folder with the Piper voice files that read answers aloud (git-ignored) |
| `OLLAMA_KEEP_ALIVE` | `30m` | How long Ollama keeps the models loaded after a call (`1h`, or `-1` for always); reloading takes several seconds |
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
| `ACCOUNTS_DB_PATH` | `data/accounts.sqlite3` | SQLite file for applicant accounts and saved chats (git-ignored) |
| `SESSION_DAYS` | `7` | How long a login lasts |
| `SESSION_COOKIE_SECURE` | `false` | Set `true` when the API is served over HTTPS |

## Running the Application

The interface is a React app (`app/`) that talks to a FastAPI service (`src/api/`). Run both, each in its own terminal (Ollama running, index built):

```bash
# 1. The API. Put a long random REVIEWER_API_KEY in .env first, or the staff review tab stays locked.
uvicorn src.api.app:app --port 8000

# 2. The interface
cd app
npm install        # first time only
npm run dev
```

Open http://localhost:5173 for the **applicant chat**: each reply shows its route and status, and tabs under it show the sources, evaluation, retries and route trace. A question passed to staff is checked again every few seconds, and a staff question switches the message box to reply mode. The **Model** switch above the chat sends new questions to the local model or to Gemini; Gemini is available only when `GOOGLE_API_KEY` is set, and sends questions and retrieved text to Google. The chat shows the "confirm with AASTMT (19838, www.aast.edu)" advice once under the message box rather than at the end of every answer.

**Follow-up questions.** You can ask the way you would in a chat: after "How much is Engineering in category B?", ask "and in Egyptian pounds?". The chat sends the last answers with your question, a follow-up is first written out as a complete question, and that question is answered and checked like any other; the answer shows "Understood as: …" so you can see how it was read (decision [D21](DOCS/architecture/DECISIONS.md#d21-follow-up-questions-completed-before-the-graph), proposed).

**Arabic and voice.** Questions can be asked in Arabic or English, and each is answered in its own language (decision [D19](DOCS/architecture/DECISIONS.md#d19-arabic-questions-translated-inside-classification-answered-in-arabic)). The **English / العربية** switch changes the chat's text and direction. Press the **microphone** and speak: your words are typed into the message box as you say them, and recording stops when you pause; check the text and send it, and the answer is read aloud. **Voice chat** is hands-free: each question is sent when you pause, the answer is read aloud, and the microphone opens again. Speech is turned into text on this server with Whisper, so the audio never leaves it ([D20](DOCS/architecture/DECISIONS.md#d20-voice-chat-with-speech-recognised-on-our-server-whisper-and-streamed-progress)); it needs the optional voice setup below. While an answer is worked out, the chat shows each step as it happens. Arabic answer quality has not been measured yet; the evaluation below is for English questions.

### Voice setup (optional)

```bash
pip install -r requirements-voice.txt   # Whisper and Piper; the nvidia-* lines are only for an NVIDIA GPU
mkdir voices && cd voices
curl -LO https://huggingface.co/rhasspy/piper-voices/resolve/main/ar/ar_JO/kareem/medium/ar_JO-kareem-medium.onnx
curl -LO https://huggingface.co/rhasspy/piper-voices/resolve/main/ar/ar_JO/kareem/medium/ar_JO-kareem-medium.onnx.json
curl -LO https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx
curl -LO https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx.json
```

The Whisper model downloads on the first spoken question (or when the chat opens): `large-v3-turbo` (about 1.6 GB) on a GPU, `small` (about 480 MB) on the CPU. Without this setup the chat works by typing and the microphone says voice is not installed. The browser asks for microphone permission once; it works on `http://localhost` but not on a plain `http://` address of another machine.

Applicants can chat as guests, or **log in** (username and password only) to have their chat saved and shown again on their next visit. The account menu has **Delete my history**. Saved chats live in `data/accounts.sqlite3`, which is git-ignored; see [D18](DOCS/architecture/DECISIONS.md#d18-optional-applicant-accounts-with-saved-chat-history).

Staff use a separate page, http://localhost:5173/staff, which the applicant chat does not link to. It asks for the reviewer key, lists the questions waiting for review with their draft answers, and offers approve, edit, reject or clarify. It checks the queue every 5 seconds; a question that arrives while it is open shows a message, plays a short sound, puts the count in the browser tab title, highlights the card and, if staff allow it, sends a desktop notification while the tab is in the background.

The app expects the API at `http://localhost:8000`; set `VITE_API_BASE_URL` to change that. It must run on port 5173, the origin the API allows by default (`API_ALLOWED_ORIGINS`).

Interactive API documentation is at http://localhost:8000/docs. The endpoints are listed in [section 9 of the architecture](DOCS/architecture/ARCHITECTURE.md#9-graph-input-and-output-api).

To ask the graph one question from the command line (Ollama running, index built):

```bash
python -m src.graph.workflow "How much is Law per semester?"
```

To build the search index and try a question (Ollama must be running). Build it again after pulling changes to `data/knowledge_base/`; the app says so if you forget:

```bash
python -m src.retrieval.store --build
python -m src.retrieval.store "What is the refund policy?"
```

## Evaluation

Final run on 15 December 2026, 55 invented questions, `qwen3:8b` on a laptop:

| Metric | Questions used while building (28) | Held-out questions (27) |
|---|---|---|
| Correct route | 100% | **85%** |
| Expected document found | 100% | **94%** |
| Expected facts in the answer | 100% | **88%** |
| Answer faithful to the documents (judged by an AI assistant, not by a person) | 100% | **89%** |
| Mean time per question | 6.7 s | 7.9 s |

The five failures were fixed afterwards. Quality on new questions has not been measured since.

The test set is `data/sample_queries.json` (used while tuning) plus `data/evaluation/held_out.json` (first run in the final measurement). `python -m scripts.evaluate --split all` runs both against the real model and writes a new folder under `results/evaluation/`. `python -m scripts.report_tables results/evaluation/<folder>` turns a saved run into report tables without running a model. Metric definitions, results, failures and limits are in [EVALUATION.md](DOCS/evaluation/EVALUATION.md). Only measured results are reported.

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
- [Integration tests, fixes and remaining limitations](DOCS/testing/INTEGRATION.md)
- [Final review: submission, contributions, demonstration and setup check](DOCS/testing/FINAL_REVIEW.md)
- [Evaluation: test set, metrics and results](DOCS/evaluation/EVALUATION.md)
- [Technical report (PDF)](DOCS/reports/final_report.pdf) and [how to rebuild it](DOCS/reports/README.md)
- [Interface demo, step by step](DOCS/evaluation/UI_DEMO.md)
- [Course project specification](DOCS/requirements/Agentic%20RAG%20System%20Project.pdf)

## Team

| Member | GitHub |
|---|---|
| Seif Ebeid | [Seifamrebeid](https://github.com/Seifamrebeid) |
| Mohamed Sherif | [sherifprojects](https://github.com/sherifprojects) |
| Abdullah Nagy | [Nagy2811](https://github.com/Nagy2811) |
| Ahmed Elmandouh | [ahmedelmandouh53-creator](https://github.com/ahmedelmandouh53-creator) |

Who built what is in the contribution matrix of the [report](DOCS/reports/final_report.pdf).

All members contribute using their personal GitHub accounts, work through feature branches and pull requests, and review teammates' work. See the [Mandatory GitHub Workflow](DOCS/instructions/PROJECT_INSTRUCTIONS.md#mandatory-github-workflow).
