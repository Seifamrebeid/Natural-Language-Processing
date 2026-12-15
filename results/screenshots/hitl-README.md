# Human-review run, 2026-12-15

Model: local `qwen3:8b` through Ollama. Interface: React app with the FastAPI backend, guest applicant. All questions and replies are made up. One run per question.

| Sample | Question (short) | Expected | Observed | Result |
|---|---|---|---|---|
| route-006 | Missed payment deadline, exception | staff, exception request | staff, exception request | pass |
| route-007 | Complaint about the admissions office | staff, complaint | staff, complaint | pass |
| route-024 | Aswan Engineering tuition | staff, needs confirmation | staff, needs confirmation | pass |
| route-025 | Sibling discount | staff, needs confirmation | answered directly | **fail** |
| route-026 | Combined discounts | staff, staff referral | staff, exception request | pauses, **reason differs** |

## Staff actions

| Sample | Action | Applicant saw |
|---|---|---|
| route-024 | approve | the draft |
| route-026 | edit | the staff text |
| route-007 | reject | the standard referral message |
| route-006 | ask applicant, then edit after the reply | the question, then the staff text |

## Finding: route-025

The answer (30% of credit hours) comes from "Discount percentages from the admission FAQ", which is marked needs-confirmation. The model cited "Two siblings applying together", which is not marked, so the needs-confirmation check did not fire. The check looks only at cited sources. Not fixed in this run.

**Later on 2026-12-15 (Ahmed):** fixed; the sample now goes to staff. See the [Task 12 acceptance check](../../DOCS/graph/CHECKS.md#task-12-acceptance-check-15-december-2026).
