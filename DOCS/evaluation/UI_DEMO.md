# Interface Demo Checklist (Task 13)

One pass through every workflow the assignment asks the interface to show. The questions use the local model (`qwen3:8b`). Use made-up details only.

**Start:** Ollama running, index built (`python -m src.retrieval.store --build`), then the API and the React app as described in the [README](../../README.md). Open the chat at http://localhost:5173 and the staff page at http://localhost:5173/staff.

## Assignment requirements and where they appear

| Requirement (course specification, section 3) | Where in the interface |
|---|---|
| Routing choices | Route tag on every reply; **Route trace** tab with each step, its result and time |
| Refinement steps | **Self-correction** tab with the retry count and each new search; **Evaluation** tab with the score, checks and reason |
| Human-in-the-loop pause | "Waiting for staff" status with the reason; the question appears on the staff page |
| Human-in-the-loop resume | The staff decision replaces the waiting reply; a staff question switches the message box to reply mode |

## Steps

"API" is the result of sending the same question to the running API on 15 December 2026, without a browser. "Browser" is for the person who clicks through it; leave it empty until then.

| # | Workflow | Question | What should appear | API | Browser |
|---|---|---|---|---|---|
| 1 | Program | Which campuses offer Artificial Intelligence? | El Alamein and Smart Village (Giza), with sources | Pass | |
| 2 | Fee | What is the application fee? | 300 USD, non-refundable | Pass | |
| 3 | Multi-step | I got 75% in Thanaweya Amma. How much is Engineering per semester? | Category B, 6260 USD for Egypt/Sudan or 6455 USD for other countries | Pass | |
| 4 | Passed deadline | Until when can I get a full refund of my deposit? | 13 August 2026, with a warning that the date has passed | Pass | |
| 5 | Conversation | Hello, what can you help me with? | Conversation route; no Sources or Evaluation tab | Pass | |
| 6 | Out of scope | What is the weather in Cairo today? | Out-of-scope route and a referral to AASTMT | Pass | |
| 7 | Retry | Can I get my money back? | Self-correction tab with 1 retry, then the refund rules | Pass | |
| 8 | Human review | I missed the payment deadline. Can you make an exception for me? | Waiting for staff; appears on the staff page | Pass | |
| 9 | Staff asks | On the staff page: **Ask applicant**, "Which payment deadline did you miss?" | The chat shows the question and a reply box | Pass | |
| 10 | Pause again | In the chat, reply: The seat reservation deadline. | Waiting for staff again, with the reply shown to staff | Pass | |
| 11 | Final answer | On the staff page: **Edit**, then confirm | The staff text replaces the waiting reply | Pass | |

Approve and reject are covered by the browser run in [hitl-README.md](../../results/screenshots/hitl-README.md).
