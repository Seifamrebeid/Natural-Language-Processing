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
