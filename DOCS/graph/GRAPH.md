# LangGraph Workflow (Tasks 8 to 12)

The graph follows [ARCHITECTURE.md](../architecture/ARCHITECTURE.md). This page says where each piece lives and what is still missing.

```python
from src.graph.workflow import run
result = run({"question": "How much is Law per semester?", "thread_id": "t1", "user_role": "applicant"})
```

```bash
python -m src.graph.workflow "How much is Law per semester?"   # Ollama running, index built
```

| File | Task | What it holds |
|---|---|---|
| `src/llm/client.py` | 11 | `get_llm()`, `ask()`, `ask_json()`, `LLMError` |
| `src/prompts/templates.py` | 11 | Classify, generate, evaluate, refine and converse prompts; fixed out-of-scope, invalid-input and review replies |
| `src/security/validation.py` | 11 | `check_question()` (empty, too long, obvious prompt injection), `mask_personal_data()` |
| `src/nodes/routing.py` | 8 | `validate_input`, `classify`, `converse`, `out_of_scope_reply`, `human_review` (marks the run pending), `finalize` |
| `src/human_loop/review.py` | 12 | `review_decision` and `await_clarification` (the two `interrupt()` points), `check_decision()`, `ReviewError` |
| `src/nodes/answering.py` | 9, 10 | `retrieve_documents`, `generate`, `evaluate`, `refine_query` |
| `src/edges/conditions.py` | 8, 10, 12 | `after_validation`, `route_question`, `after_retrieval`, `after_evaluation`, `after_review` |
| `src/graph/workflow.py` | 8, 12 | `build_graph()`, `get_graph()`, `run()`, `resume()`, `answer_clarification()`, `get_result()` |

## How it works

- `classify` asks the model for `intent`, `complexity`, `doc_hints` and, for escalations, a reason. The route and data source follow from the intent in code. An unknown value is an error (D3).
- `validate_input` and `classify` set `language` (`en` or `ar`, D19). For an Arabic question, `classify` also returns `english_question`, its English translation; search, refinement and the code checks read it, and the answer is written in Arabic.
- `converse` gets the kind of small talk from the model (`greeting`, `thanks`, `capabilities`, `unclear`, `other`) and sends a fixed reply for the first four in the question's language; only `other` uses the model's own words. Its step summary names the kind, for example `replied (unclear)`.
- `generate` numbers the retrieved chunks; the answer cites them as `[1]`, `[2]`. `sources` are the cited chunks (all chunks if none is cited). Each cited "needs confirmation" source adds a warning. If the answer holds a percentage or fee that no cited chunk holds but a retrieved "needs confirmation" chunk does, that chunk is added to `sources` too (`uncited_marked()`, D13).
- `evaluate` passes when `score >= QUALITY_THRESHOLD` and `grounded` is true (D5).
- `evaluate` also fails an answer when `src/nodes/fee_check.py` finds a fee from another program's table row, or an Aswan fee that is not in the Aswan document.
- When a question gives a score and names a program, `src/nodes/score_category.py` works out the fee category from the retrieved tables, gives it to `generate`, and fails an answer that states only other categories. A major such as Computer Science takes the category of its college, read from the tuition table. A row that shares fewer words with the question than another row is ignored, so Maritime Transport is not mixed with International Transport.
- A retry keeps the fee and category tables the category was worked out from, because the new search can lose them. If an answer cites nothing, those tables are its sources instead of every retrieved chunk.
- When the category is known (stated, or from the score), `src/nodes/tuition.py` looks up the tuition for it and gives it to `generate`. It fails an answer that uses another category's column, or the price for other countries or for El Alamein without saying so.
- `warnings` also lists dates in the answer that have passed (`src/nodes/deadlines.py`) and cited sections with preliminary figures, in the answer's language. It also fails an answer that gives the price of all branches except El Alamein as the El Alamein price.
- `refine_query` rewrites `search_query` and adds the **new** query to `refined_queries`, so the UI can list every query that was tried after the first.
- Errors from the model or the index end the run with `status = error` and a readable message, saved so that a later read shows it too. An empty model reply or an evaluator score outside 0 to 1 is such an error.
- One caller at a time can continue a paused run; a second decision made at the same moment is refused.

## Human review (Task 12)

```python
from src.graph.workflow import answer_clarification, get_result, resume, run

result = run({"question": "I missed the payment deadline. Can you make an exception for me?",
              "thread_id": "q1", "user_role": "applicant"})
# status "awaiting_review"; the applicant sees no draft

get_result("q1", "reviewer")                      # the reviewer sees the draft and allowed actions
resume("q1", {"action": "reject", "reviewer_role": "reviewer"})                       # -> declined
# or {"action": "edit", "reviewer_role": "reviewer", "edited_answer": "..."}          # -> resolved_by_reviewer
# or {"action": "approve", ...} when there is a draft                                 # -> resolved_by_reviewer
# or {"action": "clarify", ..., "clarification_question": "Which year?"}              # -> awaiting_applicant
answer_clarification("q1", "2026-2027")           # the run starts again with the reply added
```

- Use a new `thread_id` per question, and the same graph for every call (`get_graph()` by default). See D15 and D16.
- Refused decisions (wrong role, action not allowed, missing text) raise `ReviewError` and leave the run paused.
- Paused runs live in memory and are lost when the process stops (D10).

## Not done yet

- Tests (`tests/test_graph.py`) use a scripted stand-in model and retriever. They check routes, edges and the retry limit, **not** answer quality. `tests/test_human_loop.py` covers pause, every reviewer action, refused decisions and clarification the same way. `scripts/check_human_review.py` checks human review with the real model. Results with the real `qwen3:8b` model, including wrong fee answers, are in [CHECKS.md](CHECKS.md).
