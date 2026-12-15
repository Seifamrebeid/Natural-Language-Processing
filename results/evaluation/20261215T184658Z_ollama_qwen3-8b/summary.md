# Evaluation run 20261215T184658Z

Model `qwen3:8b` (ollama), embeddings `nomic-embed-text`, commit `05d1c128874337e853f8324ffb6404615f98d043`, 55 cases {'dev': 33, 'held_out': 22}, 1 errors.

| Metric | Value | Cases measured |
|---|---|---|
| Route accuracy | 100% | 55 |
| Intent accuracy | 100% | 55 |
| Complexity accuracy | 89% | 55 |
| Escalation decision accuracy | 100% | 55 |
| Escalation reason accuracy | 100% | 11 |
| Retrieval: expected doc retrieved (hit rate) | 100% | 38 |
| Retrieval: expected-doc recall | 100% | 38 |
| Retrieval: context precision | 57% | 38 |
| Citation precision | 95% | 38 |
| Retrieval relevant (manual) | n/a | 0 |
| Expected facts found in answer | 100% | 38 |
| Grounded according to the evaluator node | 100% | 35 |
| Faithful (manual) | n/a | 0 |
| Retry frequency (retrieval cases with 1+ retry) | 8% | 40 |
| HITL completion rate | 100% | 11 |

Mean retries per retrieval case: 0.15; distribution {'0': 37, '2': 3}.

## Latency (seconds)

| Route | Cases | Mean | Median | p95 | Max |
|---|---|---|---|---|---|
| converse | 4 | 1.22 | 1.14 | 1.52 | 1.52 |
| human_review | 7 | 0.67 | 0.63 | 0.88 | 0.88 |
| out_of_scope | 4 | 0.59 | 0.59 | 0.6 | 0.6 |
| retrieve | 40 | 8.86 | 8.11 | 14.99 | 19.33 |
| complete workflow (all cases) | 55 | 6.66 | 6.63 | 12.79 | 19.33 |
| resume after review | 11 | 0.0 | 0.0 | 0.0 | 0.0 |

n/a means no case measured it (for example, manual columns not filled yet). Methods: DOCS/evaluation/EVALUATION.md.
