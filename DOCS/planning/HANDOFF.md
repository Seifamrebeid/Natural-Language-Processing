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
| 1 to 11 | Finished |
| 12 human review | Finished on 15 December 2026: pause and resume by Mohamed (`src/human_loop/review.py`, D15, D16), staff page by Ahmed, [acceptance check](../graph/CHECKS.md#task-12-acceptance-check-15-december-2026) |
| 13 interface | Finished on 15 December 2026, [demo results](../evaluation/UI_DEMO.md); D17 and D18 still need the team's approval |
| 14 | In progress |
| 15 to 17 | Not started |

## 5. What to do, in order

1. **Task 12:** done. Repeat the check after any change to routing or review: `python -m scripts.check_human_review`.
2. **Task 13:** React app with a FastAPI layer (D17, architecture section 9). Build the graph once (`get_graph()`), use a new `thread_id` per question, and add the reviewer controls that call `resume()` and the applicant reply that calls `answer_clarification()`.
3. **Task 14:** the held-out set (`data/evaluation/held_out.json`, 27 cases), `scripts/evaluate.py` and [EVALUATION.md](../evaluation/EVALUATION.md) exist (Mohamed). Left: Ahmed runs `python -m scripts.evaluate --split all` with the real model and commits the results folder; the team fills the manual columns; the report uses only those numbers.
4. **Tasks 15 to 17:** integration, report, final check.

## 6. Known problems

- The last Gemini run had no wrong facts in 28 answers. The local model was not rerun after the category fix. These questions were used while fixing, so new questions will likely do worse.
- The evaluator sometimes rejects a correct answer, which sends it to human review.
- The tuition column is checked only when the category is stated or worked out from the score (`src/nodes/tuition.py`).
- If the model cites nothing, every retrieved chunk counts as a source, which can send a good answer to review.
- With Gemini, a slow or busy server makes the app wait without any message.

## 7. How we work

- Read `CLAUDE.md` and [the project instructions](../instructions/PROJECT_INSTRUCTIONS.md) first.
- Own branch (`feat/ahmed-...`), own GitHub account, pull request, review, then merge. Never work on `main`.
- Do not claim a result you did not run.
- **Still missing for the grade:** reviews on pull requests, GitHub issues, and balanced commits across the four of us.

Team: Seif (lead), Mohamed (`sherifprojects`), Abdullah (`Nagy2811`), Ahmed (`ahmedelmandouh53-creator`).
