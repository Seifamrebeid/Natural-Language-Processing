# Handoff to Ahmed

Written 14 December 2026. Seif is pausing; Ahmed continues from `main`.

## 1. What the project is

An admissions assistant for AASTMT: you ask a question, it searches our English documents, a model writes an answer with sources, a second step checks the answer, and risky cases go to a human.

```
question -> validate -> classify -> retrieve -> generate -> evaluate -> answer
                           |                       ^            |
                           |                       +-- refine <-+ (at most 2 retries)
                           +-> chat / out of scope / human review
```

## 2. Where things are

| Folder or file | What it holds |
|---|---|
| `data/knowledge_base/` | The only source of answers. Files starting with `_` are notes |
| `src/ingestion/` | `loader.py` reads the files, `chunker.py` splits long tables |
| `src/retrieval/store.py` | Search index (Chroma) and `retrieve()` with the role filter |
| `src/graph/`, `src/edges/`, `src/nodes/` | The LangGraph workflow |
| `src/nodes/fee_check.py`, `score_category.py` | Code checks on fees and fee categories |
| `src/llm/`, `src/prompts/` | Model client (Ollama or Gemini) and prompts |
| `src/schemas.py` | Shared names and data shapes. Read this before coding |
| `scripts/check_graph.py` | Runs 28 questions and safety probes against a real model |

Docs: [architecture](../architecture/ARCHITECTURE.md), [decisions](../architecture/DECISIONS.md), [graph](../graph/GRAPH.md), [check results](../graph/CHECKS.md), [retrieval](../retrieval/RETRIEVAL.md), [task list](TEAM_TASK_DIVISION.md).

## 3. Setup

```bash
git checkout main
git pull
conda activate admissions-rag      # see README if you have not created it
pip install -r requirements.txt
ollama pull qwen3:8b && ollama pull nomic-embed-text
cp .env.example .env               # only if you have no .env yet
python -m src.retrieval.store --build
pytest                             # 117 should pass
python -m src.graph.workflow "How much is Law per semester?"
```

**Gemini (optional, faster and more accurate in our runs):** make your own free key at aistudio.google.com, then set `GOOGLE_API_KEY=...` and `LLM_PROVIDER=gemini` in `.env`. Never commit `.env` or paste the key in a chat. Questions and document text are sent to Google, so use made-up questions only. We saw a limit of 15 requests a minute and 500 a day. If it answers "503 high demand", set `GEMINI_MODEL=gemini-3.1-flash-lite` or use the local model.

## 4. Status

| Task | State |
|---|---|
| 1 to 9, and 11 | Finished |
| 10 evaluation and retries | Code done, 1 box open (team agrees on the numbers) |
| 12 human review | Ready to start. Placeholder only: it cannot pause or resume |
| 13 to 17 | Not started |

## 5. What to do, in order

1. **Task 10:** ask the team to agree on the pass score (now 0.7) and retry limit (now 2).
2. **Task 12:** human review with `interrupt()` and `resume()`. Note a gap in the design: after a reviewer asks to clarify, there is no field or function that carries the applicant's reply back. Settle this with Mohamed first.
3. **Task 13:** Streamlit app. Build the graph once and show each step while it runs.
4. **Task 14:** test set and measured results. Include questions nobody used while fixing.
5. **Tasks 15 to 17:** integration, report, final check.

## 6. Known problems

- The last Gemini run had no wrong facts in 28 answers. The local model was not rerun after the category fix. These questions were used while fixing, so new questions will likely do worse.
- Answers do not say when a deadline has passed, which the project instructions require.
- The evaluator sometimes rejects a correct answer, which sends it to human review.
- The fee check does not check the column (category or country group).
- If the model cites nothing, every retrieved chunk counts as a source, which can send a good answer to review.
- With Gemini, a slow or busy server makes the app wait without any message.

## 7. How we work

- Read `CLAUDE.md` and [the project instructions](../instructions/PROJECT_INSTRUCTIONS.md) first.
- Own branch (`feat/ahmed-...`), own GitHub account, pull request, review, then merge. Never work on `main`.
- Do not claim a result you did not run.
- **Still missing for the grade:** reviews on pull requests, GitHub issues, and balanced commits across the four of us.

Team: Seif (lead), Mohamed (`sherifprojects`), Abdullah (`Nagy2811`), Ahmed (`ahmedelmandouh53-creator`).
