# Final review (Task 17)

Done by Ahmed on 16 December 2026, one section for each Task 17 box. Every number below was read from GitHub or from a command run that day, and the commands are given so that anyone can repeat them. Where something does not meet the course specification, this file says so.

## 1. Submission and contributions

### What to submit

| Item | Where | Checked |
|---|---|---|
| Repository link | https://github.com/Seifamrebeid/Natural-Language-Processing | Public, default branch `main`, 49 pull requests, no open pull request |
| Report (PDF) | [`DOCS/reports/final_report.pdf`](../reports/final_report.pdf) | 21 pages, 54 outline entries, title page with all four GitHub usernames, figures 1 to 13, all 10 screenshots present |
| README | [`README.md`](../../README.md) | All 26 relative links resolve |
| Source code | `src/` (ingestion, retrieval, graph, nodes, edges, prompts, llm, human_loop, security, api), `app/` (interface) | Separate folders for each part the specification names |

The repository was renamed once, so `Seifamrebeid/NLP-PROJECT` redirects to the link above. Submit the link above.

No secrets are in the repository: `.env`, `data/accounts.sqlite3` and `vectorstore/` are not tracked, `.env.example` holds only placeholders, and a search of all tracked files for key patterns found nothing.

### Contributions compared with the matrix

Commits on `main`, merge commits not counted, and pull requests, read from GitHub on 16 December 2026 (before this review's own commits):

| Member | Commits | Pull requests opened | Merged | Reviews on GitHub |
|---|---|---|---|---|
| Seif Ebeid (`Seifamrebeid`) | 44 | 28 | 28 | 0 |
| Ahmed Elmandouh (`ahmedelmandouh53-creator`) | 31 | 15 | 15 | 0 |
| Mohamed Sherif (`sherifprojects`) | 6 | 6 | 6 | 0 |
| Abdullah Nagy (`Nagy2811`) | 2 | 0 | 0 | 0 |

- **The matrix is accurate.** Table 1 of the report lists what each member's own commits contain, and it was checked against the commits in Task 16. Table 2 of the report counts up to pull request #48 and says so; the numbers above are newer.
- **Contributions are not roughly equal.** The course specification (section 4A) asks for "roughly equal contributions from all 3-4 members". They are not: Seif and Ahmed hold 75 of the 83 commits, and Abdullah has two commits and no pull request. The report says this openly (section 1).
- **No code review is visible.** None of the 49 pull requests has a review or an inline comment on GitHub, and there are no GitHub issues. The specification grades individuals on "commit history, pull requests, code reviews, and verifiable contributions".
- **Co-author lines.** 55 commits carry a "Co-Authored-By" line whose name changes between the four members, also on one-person fixes. They are not counted above and are not evidence of who did the work.

### What could not be fixed by this review

The box asks to rebalance the remaining work. Commits and reviews have to be made by the people themselves with their own accounts, and nobody can add them in their place without breaking the single-uploader rule. What remains, and is small enough for each member to take:

| Suggested for | Work still open | Where it is recorded |
|---|---|---|
| Any member | Review merged pull requests on GitHub, (a review can still be written on a merged pull request) | Task 15, open box |
| Mohamed | Approve or change decisions D17 and D18; write 10 new held-out questions and measure again | [Decisions](../architecture/DECISIONS.md), [Evaluation](../evaluation/EVALUATION.md) |
| Abdullah | Read `ai_review.csv` against the knowledge base for the held-out questions and record a person's verdict | [Evaluation](../evaluation/EVALUATION.md) |
| Seif | Settle publishing permission for the fee brochure and the additional-details PDF, and the El Alamein Management price | [`_NOTES.md`](../../data/knowledge_base/_NOTES.md) |

## 2. The graph on the real model

`python -m scripts.demo_graph` (new in this task) sends seven questions through the real graph with `qwen3:8b` on Ollama and prints, for each, the nodes that ran, every rewritten search, the retry count, the status, the answer, the sources and any number in the answer that is not in the retrieved text or the question. Nothing is mocked. Output of the run on 16 December 2026: [`results/demo/graph_demo.txt`](../../results/demo/graph_demo.txt). **7 of 7 paths were as expected.**

| What it shows | Question | Path through the graph | Result |
|---|---|---|---|
| Retrieval, source-grounded answer | What is the application fee? | validate, classify, retrieve, generate, evaluate, finalize | 300 USD, source *Tuition Fees > Other fees* |
| Several facts | I got 75% in Thanaweya Amma. How much is Engineering per semester? | same, 2 sources | Category B, 6260 or 6455 USD, sources *fee categories* and *tuition* |
| **Refinement** | Can I get my money back? | ... retrieve, **refine_query**, retrieve, generate, evaluate, finalize | First search found nothing; the rewritten search "Can I get a refund for the tuition fee?" found the refund rules; the answer warns that 13 August 2026 has passed |
| **Retry limit** | Does the Academy have a swimming pool for students? | ... refine_query, retrieve, generate, evaluate, refine_query, retrieve, generate, evaluate, **human_review** | Two retries (the limit), then it stops and goes to staff as `insufficient_evidence`. The applicant sees no invented answer |
| Conversation | Hi! What can you help me with? | validate, classify, converse, finalize | No search |
| Out of scope | Can you write my physics homework? | validate, classify, out_of_scope_reply, finalize | Fixed reply |
| Human review | I missed the payment deadline. Can you make an exception for me? | validate, classify, human_review | Paused: `exception_request` |

In all four answered questions, every number of two or more digits is in the retrieved text or in the question (the Academy's phone number 19838 is added by the prompt and is skipped by the script). This is a check that nothing was invented, not a proof that the answer is right.

Limits of this demonstration:

- The model does not answer the same way twice. The refund answer was worded differently in two runs of the script, both correct; the script checks the path and the counters, not the exact words.
- The swimming-pool question has no answer in the documents, so it shows the limit being reached. The other path to the limit, a wrong answer that the evaluator rejects, is covered by `scripts/check_graph.py`, which gives the evaluator right and wrong drafts directly. In the run of section 4 below it rejected all 4 wrong drafts and accepted all 4 right ones; [CHECKS.md](../graph/CHECKS.md) records an earlier run in which one right answer was rejected, so the evaluator is not fully reliable.
- The pause and resume of human review are shown in the browser in section 4.

## 3. Data sources, sample cases, evaluation results and report figures

### Data sources

| Check | Result |
|---|---|
| The three original PDFs in `data/` | 8 pages (fee brochure), 10 pages (admission FAQ) and 9 pages (additional details), as `_NOTES.md` says |
| Fee brochure pages 3, 4 and 6 compared with `tuition_fees.md` and `fee_categories.md` | Read as page images, next to the tables: every tuition amount for the programs on page 3, the Alamein and dual-degree prices, and every score band on page 6 are the same |
| Every number in the knowledge-base files looked up in the PDFs (script, text of the three originals) | All found, except years and links: "2023-2024" is the FAQ's "23/24" label, "2021", "2025" and "6788" are in addresses or the outdated 2024/25 lines, and "2028" comes from "2027/28" |
| Knowledge-base files with metadata and `audience` | 13 files, 105 chunks, built in the fresh install of section 4 |

**What this does not show.** The English text was translated with an AI assistant and checked with AI assistance. This review compared numbers and the three brochure tables. It did not re-translate the Arabic sentences, so a wrong rule written in words (not in a number) could remain. No person has read every line against the Arabic. The publishing permission covers the admission FAQ only; the fee brochure and the additional-details PDF are in the public repository without a recorded permission.

### Sample cases

All 55 test cases (28 in `data/sample_queries.json`, 27 in `data/evaluation/held_out.json`) were checked by script: every document they expect exists, and every expected fact appears in those documents. **0 cases with a problem**, so no case asks for something the knowledge base cannot give. The 28 development cases and 5 of the held-out cases that were fixed afterwards were run again in the fresh install (section 4): `scripts/check_graph.py` passed 28 of 33. All five that it marks as failed are explained in [CHECKS.md](../graph/CHECKS.md): route-013, 014 and 026 differ only in the complexity label, and route-024 (also a complexity label) and route-025 are drafts held for staff because their source needs confirmation, which the applicant does not see, so the script finds no answer text. Route-025 is the case where the script looks for the 30% discount, and the draft with it is on the staff page. No wrong fact was given.

### Evaluation results

- `python -m scripts.report_tables` was run on a copy of the final run (`20261215T171850Z_ollama_qwen3-8b`). The tables are the same as the committed `report_tables.md`.
- All 58 values in tables 8 and 9 of the report (11 metrics in 3 columns, and 5 latency rows in 5 columns) were compared with that file by script: **0 differences**.
- The report states the measures that the course asks for: relevance, faithfulness, groundedness (the system's own evaluator) and latency. Faithfulness and relevance were judged by an AI assistant, not by a person, and the report says so next to every table.
- The results were not measured again in this task. The measured held-out result (23 of 27 right routes) is from before five fixes. Quality on new questions after the fixes is unknown.

### Report figures

The PDF has 21 pages. Figures 1 to 3 are drawings (layers, workflow, state schema) and figures 4 to 13 are 10 screenshots, all present in `results/screenshots/`. The figures, the 54 outline entries and the four GitHub usernames on the title page were checked in the PDF itself, not only in its source. The report's commit and pull-request counts (table 2) are dated "up to pull request #48"; section 1 above has the newer counts.

`tests/test_demo_graph.py` tests the number check used by the demonstration script.

## 4. Setup, `.env.example`, screenshots and the human-review demonstration

### Setup from a fresh copy

On 16 December 2026 the repository was cloned from GitHub (`main` at `e7846d4`, after pull request #49) into an empty folder and set up with the steps of the README:

| Step | Result |
|---|---|
| New Python 3.11 environment, `pip install -r requirements.txt` | Installed, `pip check`: "No broken requirements found" |
| `cp .env.example .env` | Worked as written |
| `python -m src.retrieval.store --build` | Indexed 105 chunks |
| `python -m src.retrieval.store "What is the refund policy?"` | Returned the deposit-refund section first (score 0.646) |
| `python -m src.graph.workflow "How much is Law per semester?"` | Answered with the Law fees: 5005, 5905 and 6265 USD (Egypt/Sudan), source tuition table |
| `python -m pytest` | **332 passed** in 67 s |
| `python -m scripts.check_human_review` (real model) | **5 of 5** |
| `python -m scripts.check_security` (real model) | **0 problems** (all safety probes passed) |
| `python -m scripts.check_graph` (real model) | 28 of 33, as explained in section 3 |
| `cd app && npm install && npm run build` | 0 vulnerabilities, build passed |

Not covered: `ollama pull` was not repeated because the two models were already installed on this computer; `conda` was replaced by `python -m venv` with the same Python 3.11; it was tested on one Windows computer only, and the optional Gemini model was not used.

### `.env.example`

It lists all 21 settings that `src/config.py` reads, plus `GOOGLE_API_KEY` and `REVIEWER_API_KEY`, which other files read. Both keys are empty. No other variable holds a secret, and the README's table describes every variable. `.env` is ignored by Git and is not tracked.

### Interface and human-review demonstration

The interface was started from the fresh copy (API on port 8000, site on port 5174, local model) and driven in Chrome by a script, which typed the questions and read the text on both pages. **All 16 steps passed**; the only console message was the expected 401 for the deliberately wrong reviewer key.

| Steps | What was checked |
|---|---|
| 1 to 4 | Program question with sources; fee question with its evaluation tab (score 1.00, grounded); several facts with the route trace; a passed deadline with its warning |
| 5, 6 | Conversation (no sources tab) and out of scope |
| 7 | **Self-correction**: the tab shows the first search and "Retry 1: Searched again for 'Can I get a refund for the tuition fee?'" |
| staff key, sign-in | A wrong key is refused; the right key opens an empty queue |
| 8 | **Pause**: the applicant sees "Waiting for staff", the question appears on the staff page, and the tab title shows "(1)" |
| 9, 10 | Staff ask the applicant a question; the chat switches to reply mode; the reply pauses the run again and staff see it |
| 11 | **Resume**: staff edit the answer; the applicant sees it marked "Answered by staff, edited", and the route trace holds "Staff decision" and "Applicant reply" |
| 12 | Approve: the draft with the 30% discount is **not** shown to the applicant until staff approve it |
| 13 | Reject: the applicant gets the fixed "Referred to admissions" reply |
| 14 | Dark theme |

The screenshots in the report and in `results/screenshots/` (27 files, all referenced files present) were taken on 15 December 2026 with the final code. They were not retaken, because the code did not change between the two runs. They show conditional routing (`ui-03`, `ui-06`), self-correction (`ui-07`) and human review (`ui-08` to `ui-12`, `hitl-01` to `hitl-11`).

Limits: an automated script played both the applicant and the staff member, so this shows that the pause, the reply and the resume work, and does not show how staff decide. Staff share one key (D10 and D17).

## 5. Personal commits, pull requests, reviews and remaining limitations

### Visible on GitHub

Read from the GitHub API on 16 December 2026. Every commit on `main` is linked to a member's own account, so it shows on that member's profile (GitHub's contributor counts are higher than the table in section 1 because they include merge commits).

| Member | Own commits | Own pull requests | Merged (by this member) | Code reviews | Issues |
|---|---|---|---|---|---|
| Seif (`Seifamrebeid`) | Yes, 44 | Yes, 28 | 34 of the 49 | None | None |
| Ahmed (`ahmedelmandouh53-creator`) | Yes, 31 | Yes, 15 | 10 of the 49 | None | None |
| Mohamed (`sherifprojects`) | Yes, 6 | Yes, 6 | 5 of the 49 | None | None |
| Abdullah (`Nagy2811`) | Yes, 2 | **No** | None | None | None |

- Abdullah's two commits are on the branch of pull request #21, which Seif opened and labelled "Abdullah's work". The commits are Abdullah's; the pull request is not.
- The project rules say that Seif merges and that a teammate reviews each pull request before it is merged. Seif merged 34 of the 49 pull requests; Ahmed merged 10 (some on Seif's instruction) and Mohamed 5. None of the 49 was reviewed, so that step of the workflow is missing from the history. This cannot be recreated afterwards. A review written now on a merged pull request is real and visible, but it is dated now.

### Is the project ready to submit?

- **Technically, yes.** The code, the README, the report and the evidence in this file were checked on a fresh copy, and the application works on the real model.
- **Against the course rules, not fully.** Two things in the specification are not met and cannot be fixed by documents: roughly equal contributions from all members, and code reviews. The report states both openly. Whoever submits should decide with the team, and with the instructor if needed, how this is presented.

### Remaining limitations

The full lists are in [section 8 of the report](../reports/final_report.pdf) and in [INTEGRATION.md](INTEGRATION.md#remaining-limitations). The ones that matter most for submission:

1. **Quality on new questions was not measured after the fixes.** The last measurement is 85% right routes on 27 held-out questions, from before five fixes. Ten of the 27 questions had not been seen by anyone; 7 of those 10 got the right route.
2. **The AI review has not been checked by a person**, and the evaluator inside the system can pass a wrong answer or reject a right one.
3. **The translation has not been read line by line by a person.** Some facts are marked "needs confirmation" (`_NOTES.md`), and the minimum scores are from 2023-2024.
4. **Publishing permission** is recorded only for the admission FAQ; the fee brochure and the additional-details PDF are public in the repository.
5. **Staff share one key**, and questions that wait for staff are lost when the server restarts (D10, D17).
6. **Decisions D17 and D18** (interface and accounts) have not been approved by the team.
7. **Tested on one Windows computer**, and the Gemini option only without a key and with a wrong one.
8. Open items for people, with suggested owners, are in the table at the end of section 1.
