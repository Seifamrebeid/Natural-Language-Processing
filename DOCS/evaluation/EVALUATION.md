# Evaluation: test set, metrics and results (Task 14)

This page says what we test, how each number is calculated, and where the measured results are. The final run, on all 55 cases, is in [Results](#results). Numbers from the stand-in model in `tests/test_evaluate.py` check the measuring code only and are never results.

## Test set

| File | Split | Cases | Used while tuning? |
|---|---|---|---|
| `data/sample_queries.json` | `dev` | 33 (`route-001` to `route-028`, and 5 moved from the held-out set) | Yes. Prompts and fixes were checked against these, so they overstate quality. |
| `data/evaluation/held_out.json` | `held_out` | 22 (27 in the final run) | No. Written on 2026-12-14 and first run on 2026-12-15, in the final run. See the notes below. |

Each case follows `EvalCase` in `src/schemas.py`: question, expected intent, route and complexity, the documents that hold the evidence (`expected_doc_ids`), facts the answer must state (`expected_facts`), and whether it should go to a reviewer and why. Every expected fact was looked up in `data/knowledge_base/` when the case was written; the `notes` field says which section.

On 2026-12-15, after the final run, `eval-012`, `eval-015`, `eval-018`, `eval-020` and `eval-022` were moved to the development set, because their failures were fixed. The final run below still counts them as held-out.

What the 27 held-out cases of the final run covered:

| Kind | Cases | Examples |
|---|---|---|
| Fee and rule lookups | `eval-001` to `eval-013` | PharmD category A tuition, lab fee for the medical sector, deposit refund after 13 August, visiting-student limit |
| Multi-step (score, then category, then fee) | `eval-014` to `eval-017` | 82% Thanaweya Amma and Computer Science gives category A and 5210 USD |
| Escalation | `eval-018` to `eval-021` | eligibility of one person, fee waiver, course equivalency, complaint |
| Insufficient evidence | `eval-022`, `eval-023` | housing price (not in the knowledge base), a program AASTMT does not list |
| Conversation and out of scope | `eval-024` to `eval-027` | greeting, thanks, laptop advice, football |

**Note (2026-12-15):** while the tuition lookup in `src/nodes/tuition.py` was being written, a file search showed the text of 17 held-out questions (not their expected answers, apart from the `eval-014` example on this page) to the AI assistant writing it. None was run, and the lookup was not changed to suit them. They were kept, so the report must say this. The 17 are `eval-001` to `eval-010`, `eval-014` to `eval-017`, `eval-019`, `eval-022` and `eval-023`; the other 10 were not seen while any code was written.

**Answer key check (2026-12-15):** Mohamed wrote the held-out cases. Before the final run, after the code was frozen at `05efd02`, the AI assistant read all 27 and compared them with `data/knowledge_base/`. The 17 cases with expected facts match the source pages, and the expected routes of the other 10 follow the project rules. Nothing was changed. All cases are synthetic.

**Rules for the held-out file.** Do not run it while changing prompts, thresholds or code. Run it once for the final measurement, with `--split all`. If a held-out case shows a bug and someone fixes it, that case has been used for tuning: move it to `sample_queries.json` with `"split": "dev"` and say so in the report. All cases are synthetic; none use real applicant data.

## Running it

Needs Ollama running with the models in `.env` and the index built (`python -m src.retrieval.store --build`, see the README).

```bash
python -m scripts.evaluate                 # dev cases only, while tuning
python -m scripts.evaluate --split all     # the final run: dev and held-out
```

Each run makes a new folder `results/evaluation/<UTC time>_<provider>_<model>/` and never overwrites an earlier one:

- `run.json`: model, embedding model, retrieval and retry settings, git commit (with `-dirty` if `src/`, `data/` or `scripts/` had uncommitted changes), Python version, machine, and a SHA-256 of each case file.
- `cases.csv`: one row per case with every check below, the answer, per-node times, and empty `manual_*` columns.
- `summary.json` and `summary.md`: the metrics, computed only from `cases.csv`.
- `ai_review.csv` (added after the run, see [Manual judgments](#manual-judgments)).
- `report_tables.md`: the metrics and times split into development and held-out cases, made by `python -m scripts.report_tables results/evaluation/<folder>`.

Commit the whole folder with the pull request that reports it. To check a run, anyone can recompute its summary from the CSV with `python -m scripts.evaluate summarize results/evaluation/<folder>`. A model does not give the same answer every time, so a rerun can differ a little. That is why each run is kept rather than replaced.

## Metrics

Each metric is a share of the cases it applies to. The "cases measured" column in `summary.md` gives that count. A metric with no cases is shown as n/a, never as 0 or 100%.

| Metric | Applies to | How it is calculated |
|---|---|---|
| Route accuracy | all cases | `route` returned by the graph equals `expected_route`. Intent and complexity accuracy are calculated the same way. |
| Escalation decision accuracy | all cases | (status is `awaiting_review`) equals `should_escalate`. |
| Escalation reason accuracy | cases that should and did escalate | `review.reason` equals `escalation_reason`. |
| Retrieval hit rate | cases with expected documents | At least one expected document is among the chunks of the last retrieval. |
| Expected-document recall | same | Expected documents found in the last retrieval divided by expected documents. |
| Context precision | same | Retrieved chunks that come from an expected document divided by all retrieved chunks. |
| Citation precision | same, when the answer cites something | Cited documents that are expected divided by cited documents. |
| Expected facts found | cases with expected facts | Facts found in the answer divided by expected facts. A fact with numbers counts as found when every number appears; one without numbers needs the exact words. For a case that went to review, the draft answer is checked. This is the same rule as `scripts/check_graph.py`. |
| Grounded according to the evaluator | retrieval cases that were answered | The `grounded` flag from the graph's own evaluate node. This is the system judging itself with the same model, not an independent check. |
| Faithful (manual) | cases a person judged | See [Manual judgments](#manual-judgments). |
| Retrieval relevant (manual) | cases a person judged | Same. |
| Retry frequency | cases whose expected route is `retrieve` | Cases with `retry_count` of 1 or more. The summary also gives the mean and the count for each retry number. |
| HITL completion rate | cases that paused for review | A scripted reviewer finishes the paused run with `resume()`. It approves when a draft exists, and rejects otherwise. A case counts as complete when the run ends as `resolved_by_reviewer` or `declined`. This checks that pause and resume work. It does not judge the draft. Real reviewer actions are part of the Task 13 demo. |
| Latency | all cases | Wall-clock seconds for `run()`, from question to answer or pause, grouped by expected route. Mean, median, p95 and max are given. "Complete workflow" covers all cases. The time to resume after a review is listed separately. Per-node times come from the route history (`node_ms` in the CSV). |

Things the numbers cannot show:

- Retrieval metrics look only at the last retrieval. A case that retried is judged on its refined search.
- Fact matching is strict. "6,260" matches 6260, but a fee written in words does not, and an answer that gives the right fee without saying "category B" fails that fact. Read `facts_missing` before calling something a wrong answer.
- Expected facts only check that something is there. They do not catch a wrong extra claim, which is why the manual faithfulness check exists.
- Latency depends on the machine and on whether the model was already loaded. `run.json` records the machine. Report the hardware with the numbers.

## Manual judgments

Fill these in `cases.csv` for every case whose route is `retrieve`. Write `yes` or `no`, and leave a cell empty if you did not judge it:

- `manual_relevant`: do the retrieved sources contain what the question needs? Use the cited sources and `retrieved_doc_ids`, and open the knowledge-base section if unsure.
- `manual_faithful`: is every fact in the answer supported by the knowledge base, with nothing invented or wrong? An answer that leaves something out but says nothing false is still `yes`; note what is missing.
- `manual_note`: who judged it, and why it is `no`.

**AI review.** When an AI assistant makes these judgments, they go in a separate file, `ai_review.csv`, in the run folder. It uses the same two questions (`ai_relevant`, `ai_faithful`) and a note. The `manual_*` columns stay empty until a person fills them, so the two are never mixed. The report must call it an AI review, not a manual one.

Then run `python -m scripts.evaluate summarize <folder>` so the summary counts them. The report must say these were judged by hand, by whom, and how many cases were judged.

## Results

| Run folder | Model | Split | Date | Run by |
|---|---|---|---|---|
| [`20261215T171850Z_ollama_qwen3-8b`](../../results/evaluation/20261215T171850Z_ollama_qwen3-8b/summary.md) (**final**) | `qwen3:8b` (local) | `all` | 2026-12-15 | Ahmed, with an AI assistant |
| [`20261215T160121Z_ollama_qwen3-8b`](../../results/evaluation/20261215T160121Z_ollama_qwen3-8b/summary.md) | `qwen3:8b` (local) | `dev` | 2026-12-15 | Ahmed, with an AI assistant |
| [`20261215T180208Z_ollama_qwen3-8b`](../../results/evaluation/20261215T180208Z_ollama_qwen3-8b/summary.md) (after the fixes) | `qwen3:8b` (local) | `all` | 2026-12-15 | Ahmed, with an AI assistant |
| [`20261215T184658Z_ollama_qwen3-8b`](../../results/evaluation/20261215T184658Z_ollama_qwen3-8b/summary.md) (Task 15 check, 1 error, [explained](../testing/INTEGRATION.md#full-tests)) | `qwen3:8b` (local) | `all` | 2026-12-15 | Ahmed, with an AI assistant |

The report uses the final run for quality on new questions. The two later runs only show that the known cases work. An earlier start (`20261215T161636Z`) was stopped partway to free the computer; it saved no answers or measurements, so it is not in the repository.

### Final run, 15 December 2026

55 cases (28 development, 27 held-out), no errors, on commit `05efd02`, on the same computer as the development run below. The code was changed only after these results were saved; see [After the fixes](#after-the-fixes-15-december-2026).

| Metric | Value | Cases measured |
|---|---|---|
| Route accuracy | 93% | 55 |
| Intent accuracy | 93% | 55 |
| Complexity accuracy | 76% | 55 |
| Escalation decision accuracy | 96% | 55 |
| Escalation reason accuracy | 78% | 9 |
| Expected document retrieved (hit rate) | 97% | 38 |
| Expected-document recall | 96% | 38 |
| Context precision | 55% | 37 |
| Citation precision | 93% | 37 |
| Expected facts found | 95% | 38 |
| Grounded, according to the graph's own evaluator | 100% | 35 |
| Retry frequency | 8% | 40 |
| HITL completion rate | 100% | 9 |

| Expected route | Cases | Mean (s) | Median (s) | p95 (s) | Max (s) |
|---|---|---|---|---|---|
| `retrieve` | 40 | 9.1 | 9.2 | 17.39 | 21.66 |
| `human_review` | 7 | 4.17 | 0.69 | 17.0 | 17.0 |
| `converse` | 4 | 1.25 | 1.22 | 1.51 | 1.51 |
| `out_of_scope` | 4 | 0.58 | 0.59 | 0.6 | 0.6 |
| Complete workflow | 55 | 7.28 | 6.72 | 17.33 | 21.66 |

The `human_review` mean is high because two of its seven cases (`eval-018`, `eval-020`) were sent to retrieval by mistake and took 8.88 s and 17.0 s. The other five took under a second. The slowest case, `eval-015`, includes one retry.

**What failed.** All of these are held-out cases.

| Case | Question | What happened | Effect on the applicant |
|---|---|---|---|
| `eval-015` | Sudanese student, 70% in the Egyptian certificate, Maritime Transport tuition | Answered category B and 5680 USD. Correct: category A and 4920 USD. The system's own evaluator passed it. | **Wrong fee, 760 USD too high** |
| `eval-018` | "Will she definitely be accepted into Computer Science?" | Answered instead of passing it to staff, and said acceptance depends on the English placement test. The knowledge base says the test does not accept or reject anyone. | **Wrong statement, and staff never see the question** |
| `eval-012` | How long a visiting student can study | Refused as out of scope. The answer (two semesters or 36 credit hours) is in the knowledge base. | No answer, told to contact AASTMT |
| `eval-022` | Monthly price of student housing | Refused as out of scope. It should have gone to staff, because the price is not in the knowledge base. | No answer, told to contact AASTMT |
| `eval-020` | Which Cairo University courses will be counted | Took the retrieval route, found nothing after two retries, then reached staff anyway, with the reason "insufficient evidence" instead of "staff referral". | Reached staff, about 16 seconds later than it should |

Why `eval-015` went wrong: the code works out the fee category from the fee-category table, so it needs that table among the retrieved chunks. The question needed a retry, and the retry's search returned no chunk of `fee_categories`. The code then had nothing to work from, and the model chose category B itself.

All five were fixed after this run and moved to the development set. The numbers above stay as measured. See [After the fixes](#after-the-fixes-15-december-2026).

**Relevance and faithfulness.** An AI assistant (Claude) compared all 40 answers that used retrieval with the knowledge base. Its judgments are in [`ai_review.csv`](../../results/evaluation/20261215T171850Z_ollama_qwen3-8b/ai_review.csv). **No person has judged them yet**, so the manual columns are empty.

| AI review | Development | Held-out | All |
|---|---|---|---|
| Retrieved sources hold what the question needs | 21 of 21 | 15 of 19 | 36 of 40 (90%) |
| Everything in the answer is supported | 21 of 21 | 17 of 19 | 38 of 40 (95%) |

- **Not faithful:** `eval-015` and `eval-018`, described above. The graph's own evaluator marked both as grounded, so its 100% is too optimistic. `eval-018` is not part of that 100%, because the metric leaves out cases that should go to staff.
- **Sources not enough:** `eval-015`, `eval-018`, `eval-020` and `eval-023`. Only `eval-015` is a search failure. For the other three, the knowledge base has no answer and staff should decide.
- **Right but incomplete:** nine answers leave out a detail or a warning, or lack citations. For example, `route-009` gives the 68% minimum for Engineering without saying it is a preliminary 2023-2024 figure. The notes in the file list them.

**New questions do worse than known ones.** The report should quote the held-out column, not only the total:

| Metric | Development (28) | Held-out (27) |
|---|---|---|
| Route accuracy | 100% | 85% |
| Escalation decision accuracy | 100% | 93% |
| Expected document retrieved | 100% | 94% |
| Expected facts found | 100% | 88% |
| Answer faithful (AI review) | 100% | 89% |
| Retry frequency | 0% | 16% |
| Complete workflow, mean time | 6.68 s | 7.91 s |

All metrics, the number of cases behind each, and the held-out cases split into the 17 seen and 10 unseen questions are in [`report_tables.md`](../../results/evaluation/20261215T171850Z_ollama_qwen3-8b/report_tables.md). The unseen questions score lower on routing (70% against 94%), but the two groups cannot be compared directly: the unseen ones are mostly conversation, out-of-scope and staff questions, and one case is worth 10 points there.

**Retries.** Three of the 40 cases that should use retrieval needed one: `eval-009` ended right after two, `eval-015` ended wrong after one, and `eval-023` went to staff after two, as it should. `eval-020` also used two, but is not counted because its expected route is staff. With so few cases, this run cannot show whether retrying helps.

**For the report:** copy tables from this page or `report_tables.md`. Screenshots of the interface with the same model are in [`results/screenshots/`](../../results/screenshots/), explained in the [interface demo](UI_DEMO.md).

Limits of the AI review: it was done once, by the same AI assistant that helped write parts of the system, and it saw the expected answers. A person should check at least the held-out answers before the report relies on it.

### After the fixes, 15 December 2026

The same 55 questions on commit `3f2cecf`, after fixing the five failures. One run, no errors.

| Metric | Final run | After the fixes |
|---|---|---|
| Route accuracy | 93% | 100% |
| Escalation decision accuracy | 96% | 100% |
| Escalation reason accuracy | 78% | 100% |
| Expected facts found | 95% | 100% |
| Complexity accuracy | 76% | 89% |
| Citation precision | 93% | 96% |
| Retry frequency | 8% | 8% |
| Complete workflow, mean time | 7.28 s | 6.72 s |

**Do not report these as quality on new questions.** The system was changed using five of these questions, and the other 50 had already been run. To measure quality again, the team needs new held-out questions.

| Case | Fix |
|---|---|
| `eval-015` | The category and fee are looked up for the right college only, a retry keeps the tables they came from, and a major such as Computer Science takes the category of its college. |
| `eval-018` | Questions about whether one person will be accepted go to staff, with or without a score. |
| `eval-020` | Questions about which of the applicant's own courses will count go straight to staff. |
| `eval-012` | Visiting and exchange students are part of admissions. |
| `eval-022` | Prices of housing, meals and buses are part of admissions. The price is not in the knowledge base, so the question reaches staff. |

While fixing `eval-015`, two other wrong fees with related causes were found with new questions and fixed: Marine Engineering Technology was priced as Engineering, and Computer Science with 64% was put in category B instead of C.

An AI assistant read the answers that changed. All fees, scores and categories in them are right. `route-020` now names single Engineering programs as ABET accredited, while its source says only "Engineering and Computing".

Still wrong or weak, seen with new questions while fixing:

- "What are my chances of getting into Pharmacy with 85%?" is still answered instead of going to staff.
- For International Transport with a score of 66%, the answer gave the Alamein price (5250 USD) without saying it is for Alamein. Other branches pay 5005 USD. *Task 15: such an answer is now refused, and the question goes to staff.*
- A draft gave children of graduates the 20% discount that is for siblings of graduates. It went to staff for confirmation, so the applicant would not see it unchecked.

### What the report can and cannot conclude

Plan review, 15 December 2026, by Ahmed with an AI assistant. The numbers on this page were compared with the saved run files by script, and all matched. The rest of the team has not reviewed this yet.

| The plan asks for | Measured by | Enough for the report? |
|---|---|---|
| Route accuracy | 55 cases | Yes |
| Retrieval relevance | 38 cases with expected documents, plus the AI review | Yes |
| Faithfulness and groundedness | Expected facts (38 cases), the graph's own evaluator (35), the AI review (40) | Only if the report says no person judged them |
| Retry frequency | 40 cases, 3 with a retry | Frequency yes. Whether retries help: no, too few |
| HITL completion | 9 paused cases, finished by a scripted reviewer | Pause and resume work. It says nothing about the quality of staff decisions |
| Latency | 55 cases, one computer, one run | Yes, with the hardware named |

**Supported by this run:**

- On the held-out questions, the system chose the right route in 23 of 27 cases and gave all expected facts in 15 of 17. Say with this that 17 of the 27 question texts had been seen while code was written, though none had been run.
- It found the right document in 16 of 17 held-out lookups. The miss was a question refused before any search.
- Every case that paused for staff could be resumed and finished.
- Answers that use retrieval take about 9 seconds on average on a laptop with an 8 GB GPU.

**Not supported, so do not write it:**

- "The answers are 100% grounded." That is the model judging itself, and it passed a wrong fee.
- "All questions about one person's admission reach staff." `eval-018` did not, and after the fixes a reworded one still does not.
- "Self-correction improves answers." One retried case ended right, one wrong, and one went to staff.
- Any comparison with Gemini. Only the local model was measured on this test set.
- Results as exact. With 27 held-out cases, one case moves a score by about 4 points, and there was only one run.

### Development run, 15 December 2026

28 cases, no errors, one run. Hardware: Intel Core i7-13650HX, 24 GB RAM, NVIDIA RTX 5050 Laptop (8 GB), both models fully on the GPU, Ollama 0.40.16.

| Metric | Value | Cases measured |
|---|---|---|
| Route accuracy | 100% | 28 |
| Intent accuracy | 100% | 28 |
| Complexity accuracy | 82% | 28 |
| Escalation decision accuracy | 100% | 28 |
| Escalation reason accuracy | 80% | 5 |
| Expected document retrieved (hit rate) | 100% | 21 |
| Expected-document recall | 100% | 21 |
| Context precision | 56% | 21 |
| Citation precision | 92% | 21 |
| Expected facts found | 100% | 21 |
| Grounded, according to the graph's own evaluator | 100% | 19 |
| Retrieval relevant, faithful (manual) | not judged yet | 0 |
| Retry frequency | 0% | 21 |
| HITL completion rate | 100% | 5 |

| Expected route | Cases | Mean (s) | Median (s) | Max (s) |
|---|---|---|---|---|
| `retrieve` | 21 | 8.79 | 7.96 | 16.16 |
| `converse` | 2 | 1.2 | 1.2 | 1.29 |
| `human_review` | 3 | 0.68 | 0.61 | 0.84 |
| `out_of_scope` | 2 | 0.6 | 0.6 | 0.61 |
| Complete workflow | 28 | 6.79 | 6.59 | 16.16 |

**These numbers overstate quality.** The same 28 questions were used to find and fix problems, up to the day of this run. They show that the known cases work, not how well new questions will do.

What is behind the weaker numbers:

- **Complexity (5 misses: route-013, 014, 016, 024, 026):** the model says `multi_step` where the label says `simple`. The route does not depend on it, and all five routes are right.
- **Escalation reason (1 miss: route-026):** "exception request" instead of "staff referral". It still reaches staff.
- **Context precision:** fee questions get whole fee and category tables on purpose, so that a row is never cut from its table. The lowest is route-020 (8%), where one of the 12 retrieved chunks was from the expected document; the answer was still right.
- **Citation precision (route-016, 017, 024):** route-016 adds the tuition, which was not asked for. route-017 and route-024 cite nothing, so every retrieved chunk is listed as a source.

What this run does not show:

- **Self-correction:** no case needed a retry, so the loop is not measured here. "Can I get my money back?" does trigger one; see the [interface demo](UI_DEMO.md), step 7.
- **Independent faithfulness:** "grounded" is the same model judging itself. An AI assistant read all 21 answers and found no wrong fee, date or score, but that is not the manual judgment described above, so those columns are empty.
