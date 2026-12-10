# Best Project Target

Ideas to make our AASTMT admissions assistant stand out. **None of these are built yet.**

**Rule:** finish the required tasks in [TEAM_TASK_DIVISION.md](TEAM_TASK_DIVISION.md) first. A complete simple project beats an unfinished fancy one.

Effort: **S** = about a day, **M** = a few days, **L** = a week or more. These are rough guesses.

## Level 1: Do these (biggest effect on the grade)

| # | Idea | What it looks like | Why it helps | Effort | Owner | Done |
|---|---|---|---|---|---|---|
| 1 | Strong evaluation | 40-50 test questions with expected route, source and facts | Shows with numbers that the system works | M | | [ ] |
| 2 | With vs. without retry loop | Run the same questions both ways and compare the results | Tests whether the agentic design really beats basic RAG | S | | [ ] |
| 3 | Fee calculator | Student gives score, certificate, nationality, college and branch; code returns the category and price | Exact numbers, instead of the model reading tables | M | | [ ] |
| 4 | Sources in every answer | Document, section and PDF page; click to see the original text | Anyone can check a fee | S | | [ ] |
| 5 | Ask for missing information | "How much is engineering?" leads to "Which branch, nationality and score?", then continues | Clear human-in-the-loop demo | M | | [ ] |
| 6 | Show the graph path in the UI | Each step lights up: route, retrieve, evaluate, retry, human review | The examiner sees the agent working | M | | [ ] |

## Level 2: Add if Level 1 is finished

| # | Idea | What it looks like | Why it helps | Effort | Owner | Done |
|---|---|---|---|---|---|---|
| 7 | Better search | Combine keyword search with vector search, and measure before and after | Helps find exact program names in fee tables | M | | [ ] |
| 8 | Follow-up questions | "How much is Computer Science?" then "And in Cairo?" | Feels like a real conversation | M | | [ ] |
| 9 | Deadline awareness | Warns when a deadline in the documents has already passed | Prevents misleading answers | S | | [ ] |
| 10 | "Needs confirmation" label | Marks answers built on information we have not confirmed | Honest about conflicting sources | S | | [ ] |
| 11 | Reviewer screen | A list of paused questions that staff can approve, edit or reject | Makes human review look complete | M | | [ ] |
| 12 | Security demo | Try prompt injection and asking for internal documents; show both are blocked | Proves the security rules work | S | | [ ] |

## Level 3: Only with spare time

| # | Idea | What it looks like | Why it helps | Effort | Owner | Done |
|---|---|---|---|---|---|---|
| 13 | Arabic questions | Ask in Arabic, get an Arabic answer | Matches real applicants; needs a multilingual embedding model and separate testing | L | | [ ] |
| 14 | Program comparison | Side-by-side table of two programs: fees, duration, branches | Useful when choosing a college | M | | [ ] |
| 15 | Feedback buttons | Thumbs up or down on each answer, saved without personal data | Gives something to analyse in the report | S | | [ ] |
| 16 | Automatic tests on GitHub | Tests run on every pull request | Looks professional and catches broken code | S | | [ ] |

## Make the report and demo stand out

- [ ] **Failure analysis:** show 3-5 questions the system got wrong, why, and what we changed.
- [ ] **Settings comparison:** try different chunk sizes and numbers of retrieved chunks, and show a table of results.
- [ ] **Speed table:** time taken for each route.
- [ ] **Data story:** how we handled Arabic sources, conflicting figures and outdated information.
- [ ] **Demo script:** one question per branch, one retry, one human review.
- [ ] **Backup video** of the demo, in case the model is slow on the day.

## If time is short

Do **1, 2 and 3**.

## Suggested split (4 people)

The team decides who takes each area.

| Area | Ideas |
|---|---|
| Evaluation | 1, 2 |
| Fees and search | 3, 7 |
| Interface | 4, 6, 11 |
| Human review and security | 5, 12 |

Each person works on their own branch and opens their own pull requests, because grades depend on each member's contributions.

## Not worth it

Training our own model, voice input, user accounts and cloud hosting. They take a lot of time and the assignment does not ask for them.
