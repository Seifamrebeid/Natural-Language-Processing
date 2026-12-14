# LangGraph Workflow (Tasks 8 to 11)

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
| `src/nodes/routing.py` | 8 | `validate_input`, `classify`, `converse`, `out_of_scope_reply`, `human_review` (placeholder), `finalize` |
| `src/nodes/answering.py` | 9, 10 | `retrieve_documents`, `generate`, `evaluate`, `refine_query` |
| `src/edges/conditions.py` | 8, 10 | `after_validation`, `route_question`, `after_retrieval`, `after_evaluation` |
| `src/graph/workflow.py` | 8 | `build_graph()`, `run()` |

## How it works

- `classify` asks the model for `intent`, `complexity`, `doc_hints` and, for escalations, a reason. The route and data source follow from the intent in code. An unknown value is an error (D3).
- `generate` numbers the retrieved chunks; the answer cites them as `[1]`, `[2]`. `sources` are the cited chunks (all chunks if none is cited). Each cited "needs confirmation" source adds a warning.
- `evaluate` passes when `score >= QUALITY_THRESHOLD` and `grounded` is true (D5).
- `evaluate` also fails an answer when `src/nodes/fee_check.py` finds a fee from another program's table row, or an Aswan fee that is not in the Aswan document. It does not check the column.
- When a question gives a score and names a program, `src/nodes/score_category.py` works out the fee category from the retrieved tables, gives it to `generate`, and fails an answer that states only other categories.
- `refine_query` rewrites `search_query` and adds the **new** query to `refined_queries`, so the UI can list every query that was tried after the first.
- Errors from the model or the index end the run with `status = error` and a readable message.

## Not done yet

- `human_review` is a **placeholder**: it marks the run `awaiting_review` and ends. Task 12 adds `interrupt()`, `resume()` and the reviewer-role check.
- Tests (`tests/test_graph.py`) use a scripted stand-in model and retriever. They check routes, edges and the retry limit, **not** answer quality. Results with the real `qwen3:8b` model, including wrong fee answers, are in [CHECKS.md](CHECKS.md).
