# Evaluation run 20261215T171850Z

Model `qwen3:8b` (ollama), embeddings `nomic-embed-text`, commit `05efd026d4bb282472d5ed3ad13ecf6a53b17f4f`, 55 cases {'dev': 28, 'held_out': 27}, 0 errors.

| Metric | Value | Cases measured |
|---|---|---|
| Route accuracy | 93% | 55 |
| Intent accuracy | 93% | 55 |
| Complexity accuracy | 76% | 55 |
| Escalation decision accuracy | 96% | 55 |
| Escalation reason accuracy | 78% | 9 |
| Retrieval: expected doc retrieved (hit rate) | 97% | 38 |
| Retrieval: expected-doc recall | 96% | 38 |
| Retrieval: context precision | 55% | 37 |
| Citation precision | 93% | 37 |
| Retrieval relevant (manual) | n/a | 0 |
| Expected facts found in answer | 95% | 38 |
| Grounded according to the evaluator node | 100% | 35 |
| Faithful (manual) | n/a | 0 |
| Retry frequency (retrieval cases with 1+ retry) | 8% | 40 |
| HITL completion rate | 100% | 9 |

Mean retries per retrieval case: 0.12; distribution {'0': 37, '1': 1, '2': 2}.

## Latency (seconds)

| Route | Cases | Mean | Median | p95 | Max |
|---|---|---|---|---|---|
| converse | 4 | 1.25 | 1.22 | 1.51 | 1.51 |
| human_review | 7 | 4.17 | 0.69 | 17.0 | 17.0 |
| out_of_scope | 4 | 0.58 | 0.59 | 0.6 | 0.6 |
| retrieve | 40 | 9.1 | 9.2 | 17.39 | 21.66 |
| complete workflow (all cases) | 55 | 7.28 | 6.72 | 17.33 | 21.66 |
| resume after review | 9 | 0.0 | 0.0 | 0.0 | 0.0 |

n/a means no case measured it (for example, manual columns not filled yet). Methods: DOCS/evaluation/EVALUATION.md.
