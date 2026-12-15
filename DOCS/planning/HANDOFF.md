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
python -m pytest                   # all should pass
python -m src.graph.workflow "How much is Law per semester?"
```

**Gemini (optional, faster and more accurate in our runs):** make your own free key at aistudio.google.com, then set `GOOGLE_API_KEY=...` and `LLM_PROVIDER=gemini` in `.env`. Never commit `.env` or paste the key in a chat. Questions and document text are sent to Google, so use made-up questions only. We saw a limit of 15 requests a minute and 500 a day. If it answers "503 high demand", set `GEMINI_MODEL=gemini-3.1-flash-lite` or use the local model.

## 4. Status

| Task | State |
|---|---|
| 1 to 11 | Finished |
| 12 human review | Finished on 15 December 2026: pause and resume by Mohamed (`src/human_loop/review.py`, D15, D16), staff page by Ahmed, [acceptance check](../graph/CHECKS.md#task-12-acceptance-check-15-december-2026) |
| 13 interface | Finished on 15 December 2026, [demo results](../evaluation/UI_DEMO.md); D17 and D18 still need the team's approval |
| 14 evaluation | Finished on 15 December 2026, [results, failures and limits](../evaluation/EVALUATION.md#results); no person has checked the AI review yet |
| 15 integration | Tested and fixed on 15 December 2026, [results and limitations](../testing/INTEGRATION.md). Still open: reviews on GitHub |
| 16 report | Finished on 16 December 2026: [report](../reports/final_report.pdf) and README. Ahmed reported that each member checked their row in the contribution matrix and the section about their work |
| 17 final review | Checked on 16 December 2026, [results](../testing/FINAL_REVIEW.md). The project works on a fresh copy. Still open: reviews on GitHub, balanced commits, publishing permission for two PDFs |

## 5. What to do, in order

1. **Task 12:** done. Repeat the check after any change to routing or review: `python -m scripts.check_human_review`.
2. **Task 13:** React app with a FastAPI layer (D17, architecture section 9). Build the graph once (`get_graph()`), use a new `thread_id` per question, and add the reviewer controls that call `resume()` and the applicant reply that calls `answer_clarification()`.
3. **Task 14:** the held-out set (`data/evaluation/held_out.json`, 27 cases, now 22), `scripts/evaluate.py` and [EVALUATION.md](../evaluation/EVALUATION.md) exist (Mohamed). The final run is done (Ahmed, 15 December 2026). Left for a person: check the AI review (`ai_review.csv`), at least for the held-out cases, and fill the manual columns. The report uses only the final run's numbers.
4. **Task 15:** after you pull it, rebuild the search index (`python -m src.retrieval.store --build`); an older index is refused. Left: each member reviews a teammate's pull request on GitHub. Write new held-out questions before measuring quality again.
5. **Task 16:** every member reads the [report](../reports/final_report.pdf). To change it, edit `DOCS/reports/final_report.html` and [rebuild the PDF](../reports/README.md). If reviews are added on GitHub or more work is done, update tables 1 and 2.
6. **Task 17:** final check and submission.

## 6. Known problems

- On 27 new questions, the local model chose the right route in 23 and gave one wrong fee and one wrong statement. Those failures are fixed, but quality on new questions has not been measured again. Gemini was not run on them.
- "What are my chances of getting in?" can still be answered instead of going to staff.
- International Transport fee questions with a score can go to staff after two retries, although the documents cover them.
- The evaluator sometimes rejects a correct answer, which sends it to human review, and sometimes passes a wrong one.
- The tuition column is checked only when the category is stated or worked out from the score (`src/nodes/tuition.py`).
- If the model cites nothing, every retrieved chunk counts as a source, which can send a good answer to review.
- With Gemini, a slow or busy server makes the app wait without any message.

## 7. How we work

- Read `CLAUDE.md` and [the project instructions](../instructions/PROJECT_INSTRUCTIONS.md) first.
- Own branch (`feat/ahmed-...`), own GitHub account, pull request, review, then merge. Never work on `main`.
- Do not claim a result you did not run.
- **Still missing for the grade:** reviews on pull requests, GitHub issues, and balanced commits across the four of us.

Team: Seif (lead), Mohamed (`sherifprojects`), Abdullah (`Nagy2811`), Ahmed (`ahmedelmandouh53-creator`).
