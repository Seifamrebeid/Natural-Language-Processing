# Evaluation run 20261215T160121Z

Model `qwen3:8b` (ollama), embeddings `nomic-embed-text`, commit `c9ef5818a945adb3ea0fe53fd4cbef3c2210e784`, 28 cases {'dev': 28}, 0 errors.

| Metric | Value | Cases measured |
|---|---|---|
| Route accuracy | 100% | 28 |
| Intent accuracy | 100% | 28 |
| Complexity accuracy | 82% | 28 |
| Escalation decision accuracy | 100% | 28 |
| Escalation reason accuracy | 80% | 5 |
| Retrieval: expected doc retrieved (hit rate) | 100% | 21 |
| Retrieval: expected-doc recall | 100% | 21 |
| Retrieval: context precision | 56% | 21 |
| Citation precision | 92% | 21 |
| Retrieval relevant (manual) | n/a | 0 |
| Expected facts found in answer | 100% | 21 |
| Grounded according to the evaluator node | 100% | 19 |
| Faithful (manual) | n/a | 0 |
| Retry frequency (retrieval cases with 1+ retry) | 0% | 21 |
| HITL completion rate | 100% | 5 |

Mean retries per retrieval case: 0.0; distribution {'0': 21}.

## Latency (seconds)

| Route | Cases | Mean | Median | p95 | Max |
|---|---|---|---|---|---|
| converse | 2 | 1.2 | 1.2 | 1.29 | 1.29 |
| human_review | 3 | 0.68 | 0.61 | 0.84 | 0.84 |
| out_of_scope | 2 | 0.6 | 0.6 | 0.61 | 0.61 |
| retrieve | 21 | 8.79 | 7.96 | 12.72 | 16.16 |
| complete workflow (all cases) | 28 | 6.79 | 6.59 | 12.72 | 16.16 |
| resume after review | 5 | 0.0 | 0.0 | 0.0 | 0.0 |

n/a means no case measured it (for example, manual columns not filled yet). Methods: DOCS/evaluation/EVALUATION.md.
