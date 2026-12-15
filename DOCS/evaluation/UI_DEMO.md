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

Both columns are from 15 December 2026. The browser run and its screenshots were repeated the same day on the final code of Task 15, and all steps passed again. "API" is the question sent to the running API. "Browser" is an automated run in Google Chrome: a script typed, clicked and checked the text on both pages, and an AI assistant looked at the screenshots. One run per question; no person has repeated it by hand yet.

| # | Workflow | Question | What should appear | API | Browser |
|---|---|---|---|---|---|
| 1 | Program | Which campuses offer Artificial Intelligence? | El Alamein and Smart Village (Giza), with sources | Pass | Pass ([screen](../../results/screenshots/ui-01-program-sources.jpg)) |
| 2 | Fee | What is the application fee? | 300 USD, non-refundable | Pass | Pass ([screen](../../results/screenshots/ui-02-fee-evaluation.jpg)) |
| 3 | Multi-step | I got 75% in Thanaweya Amma. How much is Engineering per semester? | Category B at all branches except Alamein, 6260 USD for Egypt/Sudan or 6455 USD for other countries | Pass | Pass ([screen](../../results/screenshots/ui-03-multistep-trace.jpg)) |
| 4 | Passed deadline | Until when can I get a full refund of my deposit? | 13 August 2026, with a warning that the date has passed | Pass | Pass ([screen](../../results/screenshots/ui-04-passed-deadline.jpg)) |
| 5 | Conversation | Hello, what can you help me with? | Conversation route; no Sources or Evaluation tab | Pass | Pass |
| 6 | Out of scope | What is the weather in Cairo today? | Out-of-scope route and a referral to AASTMT | Pass | Pass ([screen](../../results/screenshots/ui-06-out-of-scope.jpg)) |
| 7 | Retry | Can I get my money back? | Self-correction tab with 1 retry, then the refund rules | Pass | Pass ([screen](../../results/screenshots/ui-07-self-correction.jpg)) |
| 8 | Human review | I missed the payment deadline. Can you make an exception for me? | Waiting for staff; appears on the staff page | Pass | Pass ([screen](../../results/screenshots/ui-08-staff-queue.jpg)) |
| 9 | Staff asks | On the staff page: **Ask applicant**, "Which payment deadline did you miss?" | The chat shows the question and a reply box | Pass | Pass ([screen](../../results/screenshots/ui-09-applicant-asked.jpg)) |
| 10 | Pause again | In the chat, reply: The seat reservation deadline. | Waiting for staff again, with the reply shown to staff | Pass | Pass ([screen](../../results/screenshots/ui-10-staff-sees-reply.jpg)) |
| 11 | Final answer | On the staff page: **Edit**, then confirm | The staff text replaces the waiting reply | Pass | Pass ([screen](../../results/screenshots/ui-11-resumed.jpg)) |

The same browser run also passed these:

- **Approve:** the sibling discount question waits for staff, the applicant does not see the 30% draft, and gets it once staff approve ([staff](../../results/screenshots/ui-12-staff-draft.jpg), [applicant](../../results/screenshots/ui-12-approved.jpg)).
- **Reject:** a complaint ends as "Referred to admissions" with the standard message.
- **Wrong reviewer key:** refused, and the queue stays closed.
- **Dark theme:** [screen](../../results/screenshots/ui-14-dark.jpg).

An earlier run of the human-review samples, recorded by Seif, is in [hitl-README.md](../../results/screenshots/hitl-README.md).

## Problems the browser run found, all fixed

- A question decided twice by staff (ask, then answer) was listed twice on the staff page with the same React key.
- In the dark theme, "Log in" was almost unreadable and the model switch stayed light.
- "Reply" stayed on a staff question after the applicant had answered it.
- A fee answer said "other branches" without saying other than which. It now says "all branches except Alamein".

## Not covered

Gemini, accounts and saved history, desktop alerts, sound, and phone-sized screens.
