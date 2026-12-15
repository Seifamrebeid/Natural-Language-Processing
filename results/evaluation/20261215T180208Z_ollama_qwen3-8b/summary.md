# Evaluation run 20261215T180208Z

Model `qwen3:8b` (ollama), embeddings `nomic-embed-text`, commit `3f2cecfb1f8f8e3edbbc8112b32bcef50e8aa9f4`, 55 cases {'dev': 33, 'held_out': 22}, 0 errors.

| Metric | Value | Cases measured |
|---|---|---|
| Route accuracy | 100% | 55 |
| Intent accuracy | 100% | 55 |
| Complexity accuracy | 89% | 55 |
| Escalation decision accuracy | 100% | 55 |
| Escalation reason accuracy | 100% | 11 |
| Retrieval: expected doc retrieved (hit rate) | 100% | 38 |
| Retrieval: expected-doc recall | 100% | 38 |
| Retrieval: context precision | 55% | 38 |
| Citation precision | 96% | 38 |
| Retrieval relevant (manual) | n/a | 0 |
| Expected facts found in answer | 100% | 38 |
| Grounded according to the evaluator node | 100% | 36 |
| Faithful (manual) | n/a | 0 |
| Retry frequency (retrieval cases with 1+ retry) | 8% | 40 |
| HITL completion rate | 100% | 11 |

Mean retries per retrieval case: 0.15; distribution {'0': 37, '2': 3}.

## Latency (seconds)

| Route | Cases | Mean | Median | p95 | Max |
|---|---|---|---|---|---|
| converse | 4 | 1.22 | 1.2 | 1.45 | 1.45 |
| human_review | 7 | 0.66 | 0.61 | 0.8 | 0.8 |
| out_of_scope | 4 | 0.59 | 0.58 | 0.66 | 0.66 |
| retrieve | 40 | 8.95 | 8.65 | 14.63 | 18.67 |
| complete workflow (all cases) | 55 | 6.72 | 6.85 | 12.39 | 18.67 |
| resume after review | 11 | 0.0 | 0.0 | 0.01 | 0.01 |

n/a means no case measured it (for example, manual columns not filled yet). Methods: DOCS/evaluation/EVALUATION.md.
