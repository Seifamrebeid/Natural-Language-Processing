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

| For | Work still open | Where it is recorded |
|---|---|---|
| Any member | Review merged pull requests on GitHub, starting with #36 to #49 (a review can still be written on a merged pull request) | Task 15, open box |
| Mohamed | Approve or change decisions D17 and D18; write 10 new held-out questions and measure again | [Decisions](../architecture/DECISIONS.md), [Evaluation](../evaluation/EVALUATION.md) |
| Abdullah | Read `ai_review.csv` against the knowledge base for the held-out questions and record a person's verdict | [Evaluation](../evaluation/EVALUATION.md) |
| Seif | Settle publishing permission for the fee brochure and the additional-details PDF, and the El Alamein Management price | [`_NOTES.md`](../../data/knowledge_base/_NOTES.md) |
