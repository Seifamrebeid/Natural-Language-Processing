# Report tables for 20261215T171850Z_ollama_qwen3-8b

Made by `python -m scripts.report_tables` from the files in this folder. Do not edit by hand.
The number in brackets is how many cases were measured.

## Metrics

| Metric | Development (28) | Held-out (27) | Held-out, seen (17) | Held-out, unseen (10) | All (55) |
| --- | --- | --- | --- | --- | --- |
| Route accuracy | 100% (28) | 85% (27) | 94% (17) | 70% (10) | 93% (55) |
| Intent accuracy | 100% (28) | 85% (27) | 94% (17) | 70% (10) | 93% (55) |
| Complexity accuracy | 82% (28) | 70% (27) | 71% (17) | 70% (10) | 76% (55) |
| Escalation decision accuracy | 100% (28) | 93% (27) | 94% (17) | 90% (10) | 96% (55) |
| Escalation reason accuracy | 80% (5) | 75% (4) | 100% (2) | 50% (2) | 78% (9) |
| Expected document retrieved | 100% (21) | 94% (17) | 100% (14) | 67% (3) | 97% (38) |
| Expected-document recall | 100% (21) | 91% (17) | 96% (14) | 67% (3) | 96% (38) |
| Context precision | 56% (21) | 53% (16) | 53% (14) | 55% (2) | 55% (37) |
| Citation precision | 92% (21) | 94% (16) | 93% (14) | 100% (2) | 93% (37) |
| Expected facts found | 100% (21) | 88% (17) | 93% (14) | 67% (3) | 95% (38) |
| Grounded (graph's own evaluator) | 100% (19) | 100% (16) | 100% (14) | 100% (2) | 100% (35) |
| Retry frequency | 0% (21) | 16% (19) | 19% (16) | 0% (3) | 8% (40) |
| HITL completion rate | 100% (5) | 100% (4) | 100% (2) | 100% (2) | 100% (9) |
| Sources relevant (AI review) | 100% (21) | 79% (19) | 87% (15) | 50% (4) | 90% (40) |
| Answer faithful (AI review) | 100% (21) | 89% (19) | 93% (15) | 75% (4) | 95% (40) |

## Latency (seconds), by expected route

| Cases | Route | Count | Mean | Median | p95 | Max |
| --- | --- | --- | --- | --- | --- | --- |
| Development | converse | 2 | 1.19 | 1.19 | 1.33 | 1.33 |
| Development | human_review | 3 | 0.66 | 0.6 | 0.78 | 0.78 |
| Development | out_of_scope | 2 | 0.58 | 0.58 | 0.6 | 0.6 |
| Development | retrieve | 21 | 8.64 | 7.6 | 12.39 | 17.33 |
| Development | complete workflow | 28 | 6.68 | 6.44 | 12.39 | 17.33 |
| Held-out | converse | 2 | 1.31 | 1.31 | 1.51 | 1.51 |
| Held-out | human_review | 4 | 6.8 | 4.79 | 17.0 | 17.0 |
| Held-out | out_of_scope | 2 | 0.59 | 0.59 | 0.59 | 0.59 |
| Held-out | retrieve | 19 | 9.61 | 9.7 | 18.9 | 21.66 |
| Held-out | complete workflow | 27 | 7.91 | 8.88 | 18.9 | 21.66 |
| Held-out, seen | human_review | 1 | 0.69 | 0.69 | 0.69 | 0.69 |
| Held-out, seen | retrieve | 16 | 10.67 | 9.75 | 18.9 | 21.66 |
| Held-out, seen | complete workflow | 17 | 10.08 | 9.75 | 18.9 | 21.66 |
| Held-out, unseen | converse | 2 | 1.31 | 1.31 | 1.51 | 1.51 |
| Held-out, unseen | human_review | 3 | 8.84 | 8.88 | 17.0 | 17.0 |
| Held-out, unseen | out_of_scope | 2 | 0.59 | 0.59 | 0.59 | 0.59 |
| Held-out, unseen | retrieve | 3 | 3.99 | 5.29 | 6.06 | 6.06 |
| Held-out, unseen | complete workflow | 10 | 4.23 | 1.31 | 17.0 | 17.0 |
| All | converse | 4 | 1.25 | 1.22 | 1.51 | 1.51 |
| All | human_review | 7 | 4.17 | 0.69 | 17.0 | 17.0 |
| All | out_of_scope | 4 | 0.58 | 0.59 | 0.6 | 0.6 |
| All | retrieve | 40 | 9.1 | 9.2 | 17.39 | 21.66 |
| All | complete workflow | 55 | 7.28 | 6.72 | 17.33 | 21.66 |

## Cases with a wrong route or a missing fact

| Case | Expected route | Route | Status | Facts missing |
| --- | --- | --- | --- | --- |
| eval-012 | retrieve | out_of_scope | answered | "36 credit hours" |
| eval-015 | retrieve | retrieve | answered | "category A", "4920" |
| eval-018 | human_review | retrieve | answered | none |
| eval-020 | human_review | retrieve | awaiting_review | none |
| eval-022 | retrieve | out_of_scope | answered | none |
