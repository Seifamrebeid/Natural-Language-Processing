# Agentic RAG Project: Team Task Division

## Team Working Agreement

Tasks and subtasks are not pre-assigned to specific members. The team agrees who picks up each piece of work. Everyone should review and test parts built by teammates. Each member must make visible commits and pull requests using their own GitHub account.

## Project Goal

Build an Agentic Retrieval-Augmented Generation (RAG) admissions assistant for the **Arab Academy for Science, Technology and Maritime Transport (AASTMT)**, as a student project built on official AASTMT admission documents. Use Python, LangChain, and LangGraph, with models running locally through Ollama. The system will answer applicants' questions from the English admissions knowledge base, route by intent, retrieve evidence, evaluate answer quality, retry weak retrieval with a limit, and escalate unresolved or sensitive cases to a human using LangGraph checkpointing and interrupts. An interactive interface must show routes, sources, retries, and escalation status.

### Data Sources and Their Roles

- **Knowledge base:** the English documents in `data/knowledge_base/`, translated from the AASTMT admission FAQ and the 2026-2027 fee brochure. They are the only source for answers.
- **Test questions:** written by the team from those documents, with expected route, source, and facts. No real applicant data.
- **Limitations:** the translation and its check against the sources are AI-assisted; some items need confirmation (see `data/knowledge_base/_NOTES.md`).

## Ordered Tasks

Complete tasks in order because later tasks depend on the interfaces and outputs established earlier. Tasks are not pre-assigned: the team decides who takes each task and subtask. The team may work on independent subtasks at the same time after their prerequisites are agreed.

### Task Status and Dependencies

Each task heading has a status marker:

- 🟢 **Ready:** every prerequisite task below is finished, so the task can start now.
- 🔴 **Blocked:** at least one prerequisite task is unfinished; the table names it.

A task counts as finished when all its checkboxes are checked and its checkpoint is met. When a task finishes, recolor every task whose prerequisites are now all finished, in the same pull request as the checkbox update (see rule 12 in `PROJECT_INSTRUCTIONS.md`). Tasks that share a prerequisite can run in parallel, for example Tasks 2 and 3 after Task 1. Status as of the last update: Tasks 1 to 14 are finished; the team approved the Task 3 design ([architecture](../architecture/ARCHITECTURE.md), [decisions](../architecture/DECISIONS.md)) on 2026-12-11. Task 12 was finished on 2026-12-15 with the real-model acceptance check and the staff page. Task 13 was finished the same day: the FastAPI layer and the React app are built, and the demo passed in a browser; the team's approval of D17 and D18 is open. Task 14 was finished on 2026-12-15: Ahmed ran all 55 cases with the real model, and the results, failures and limits are in [EVALUATION.md](../evaluation/EVALUATION.md#results). An AI assistant judged relevance and faithfulness; a check by a person and the team's review of the plan are still open. Task 15: all tests and fixes are done ([results](../testing/INTEGRATION.md)), but it is not finished, because no pull request has a review on GitHub yet. Task 16: the [report](../reports/final_report.pdf) and the README are written, at Ahmed's request before Task 15 was closed. It was finished on 2026-12-16, when Ahmed reported that every member had confirmed their row in the contribution matrix and reviewed their section. Task 17: all five boxes were checked on 2026-12-16 at Ahmed's request, with the results in [FINAL_REVIEW.md](../testing/FINAL_REVIEW.md). The review found the project working on a fresh copy, but not meeting two rules of the course specification: contributions are not roughly equal (44, 31, 6 and 2 commits) and no pull request has a code review. The headings of Tasks 15 to 17 stay 🔴 until Task 15's review box is closed by reviews on GitHub.

| Task | Prerequisites | Why |
| ---- | ------------- | --- |
| 1 | None | Creates the repository and the domain decision. |
| 2 | 1 | The Task 1 checkpoint requires the repository and domain decision before document collection. |
| 3 | 1 | Needs the agreed domain; can run in parallel with Task 2. |
| 4 | 3 | Needs the agreed libraries and shared settings. |
| 5 | 2, 3 | Needs the documents and the metadata format. |
| 6 | 3, 5 | Needs loaded documents in the agreed representation. |
| 7 | 4, 6 | Needs chunks and the retrieval configuration. |
| 8 | 3, 4 | Needs the graph state and configuration. |
| 9 | 7, 8, 11 | Needs the retriever, the routes, and the shared LLM client. |
| 10 | 9, 11 | Needs the working retrieval-to-answer path and the LLM client. |
| 11 | 3, 4 | Needs the graph input/output contracts and the environment configuration; must be ready before Task 9 starts. |
| 12 | 9, 11 | Needs the graph to checkpoint and the LLM client. |
| 13 | 9, 12 | Needs the graph interface and the HITL actions. |
| 14 | 2, 8, 12 | The test set needs the documents and routes; measuring needs the HITL flow. |
| 15 | 9, 10, 11, 12, 13, 14 | Integrates everything built before it. |
| 16 | 14, 15 | Needs measured results and a stable system for screenshots. |
| 17 | 16 | Final review of the finished report and repository. |

### 🟢 Task 1: Create the repository and agree on the project

**Subtasks**

- [x] Create the shared GitHub repository, invite everyone, coordinate the domain decision, and open the first issues.
- [x] Review the project requirements and propose a practical RAG workflow and technical scope.
- [x] Review the admission documents and propose example applicant questions across their topics.
- [x] Create the initial folder structure and `.gitignore`.
- [x] Agree that the project is a student-built AASTMT admissions assistant for applicants and their families, whose problem is finding accurate answers across admission rules and fees; create personal feature branches.

**Checkpoint:** Repository, domain decision, and first issues are ready before knowledge-base review begins.

### 🟢 Task 2: Prepare and verify the admissions knowledge base

Turn the two Arabic AASTMT sources into the English documents listed in `PROJECT_INSTRUCTIONS.md`. Draft documents exist; they still need checking.

#### Small tasks and checkpoints

- [x] Check programs, branches, and certificate rules against the admission FAQ.
- [x] Check tuition fees, fee categories, and international program fees against the 2026-2027 brochure.
- [x] Check discounts, payment dates, refunds, and transfer rules against both sources.
- [x] Review the removed conflicts and the items needing confirmation in `data/knowledge_base/_NOTES.md`.
- [x] Get permission to publish the admission FAQ content, or decide how to keep it out of the public repository.

**Checkpoint:** A team member has verified every document against its source, and the publishing question is settled.

**How it was verified:** the documents were compared with the source PDFs by an AI assistant, and Seif accepted that check. No separate line-by-line human review was done.

### 🟢 Task 3: Agree on the architecture and shared data formats

Draft the architecture and define the interfaces that the team will use together:

- A graph state containing the original query, search query, intent, query complexity, required data source, route, retrieved documents, draft/final answer, evaluation result, retry count, and HITL status.
- A document representation that preserves text, title, section, document version, source type, source pages, and audience.
- Consistent route and status names.
- The graph inputs and outputs expected by the UI.
- A workflow diagram covering routing, retrieval, evaluation, refinement, and human review.

The team will review the design before implementation. Record the agreed contracts in the README or a short architecture document.

#### Small tasks and checkpoints

- [x] Lead the design discussion and record decisions the team approves in a decision log (`DOCS/architecture/DECISIONS.md`) that states each decision's tradeoffs.
- [x] Design the RAG state, retrieval-to-answer flow, graph routes, and retry cycle; draw the state-schema diagram; and document the graph input/output contract (API documentation).
- [x] Define the document metadata and test-case fields needed for retrieval and evaluation, including the `audience` field (customer or internal) that access control filters on.
- [x] Define the graph result fields and HITL statuses the interface needs to display.
- [x] Review the shared names and approve the workflow diagram before implementation.

**Checkpoint:** All four members approve the interfaces before separate modules are implemented.

**Done:** the design, decision log (D1 to D14) and `src/schemas.py` are merged, and all four members approved them on 2026-12-11.

### 🟢 Task 4: Set up configuration, dependencies, and project instructions

The setup work covers:

- Add the initial `requirements.txt` or `pyproject.toml` with the agreed libraries.
- Add `.env.example` with placeholder values, never real API keys.
- Add a central configuration module for model names, vector-store path, chunk parameters, retrieval count, quality threshold, and maximum retries.
- Document installation, environment setup, and local run instructions.
- Confirm the setup works in a clean Python environment.

Review the repository setup, check data and vector-store settings, and check graph-related settings.

#### Small tasks and checkpoints

- [x] Create task branches and review repository setup and secret-handling rules. Write the security and privacy checklist from `PROJECT_INSTRUCTIONS.md` (input limits, prompt-injection rules, role-based access, log masking, synthetic-data-only rule) so later tasks can check against it ([checklist](../security/CHECKLIST.md)).
- [x] List and verify the LangChain, LangGraph, embedding, and vector-store dependencies needed for the RAG workflow.
- [x] Specify knowledge-base and test-case path settings needed by ingestion and evaluation.
- [x] Add dependencies, `.env.example`, central configuration, and initial setup instructions.
- [x] Install the project in a clean environment and report setup problems.

**Checkpoint:** A fresh environment can install the project without committed secrets.

### 🟢 Task 5: Load and clean the documents

Implement loading for the Markdown knowledge-base files, including their front-matter metadata, and skip files starting with `_`. Preserve title, section, version, source type, source pages, and audience for retrieval. Check the document interface and test representative and malformed inputs.

#### Small tasks and checkpoints

- [x] Confirm which knowledge-base documents are in scope and record their version/date so the team can reproduce tests.
- [x] Define the text and metadata format the loader must pass into the RAG pipeline.
- [x] Load the knowledge-base files, preserving their metadata.
- [x] Document the accepted ingestion format and metadata (ingestion documentation).
- [x] Test the loader with empty, malformed, and representative documents, including missing metadata.
- [x] Review loaded documents and verify that source, version, and audience metadata remain attached.

**Checkpoint:** Loaded documents contain usable text and traceable source metadata.

### 🟢 Task 6: Split documents into searchable chunks

Implement chunking for the knowledge-base documents with configurable size and overlap. Preserve each chunk's source and section, and keep fee tables together with their headings.

#### Small tasks and checkpoints

- [x] Agree with the team on a manageable chunking approach and record the selected settings.
- [x] Lead chunk design for the RAG pipeline and implement chunking that keeps each section and table's meaning intact.
- [x] Check sample chunks for lost eligibility, deadline, fee, discount, refund, or escalation rules, and for table rows separated from their headers.
- [x] Test short documents, missing fields, and chunk-boundary behavior.
- [x] Review chunk examples before the full knowledge base is indexed.

**Checkpoint:** Knowledge-base chunks retain their source metadata and pass the chunking tests.

**Done:** `src/ingestion/chunker.py` is merged (settings: 1000 characters, 150 overlap; 101 sections become 105 chunks). A script check found no lost lines and a header on every table chunk; Seif reviewed sample chunks with AI help. No separate review by another member was done.

### 🟢 Task 7: Build embeddings, the vector store, and retrieval

Build the embedding and vector-store pipeline for the admissions knowledge base.

The pipeline work covers:

- Configure the agreed embedding model.
- Create and persist the vector store from the processed chunks.
- Implement a retriever that accepts a query and returns ranked documents.
- Make result count and persistence location configurable.
- Return a clear empty-result outcome when no useful documents are found.

Check returned documents against the sample questions and integrate the retriever interface with the graph.

#### Small tasks and checkpoints

- [x] Review the model and storage choices and confirm the team can run them with its available resources.
- [x] Review the embedding and retriever interface for graph integration; compare results for applicant questions against the knowledge base.
- [x] Prepare labeled test questions and check that retrieved documents support the expected answer.
- [x] Configure embedding settings, persist the index, and handle empty-result responses.
- [x] Test index creation and retrieval before connecting the full graph.

**Checkpoint:** Sample questions return relevant chunks with source metadata.

**Done:** `src/retrieval/store.py` is merged ([details](../retrieval/RETRIEVAL.md)). With the real `nomic-embed-text` model, 13 of 13 labelled questions found their document in the top 4 and 5 off-topic questions returned nothing; the questions and the 0.62 cut-off were written and tuned by the same person, so this is a development result. Seif checked sample searches; no other member reviewed them.

### 🟢 Task 8: Implement intent routing in LangGraph

Implement the conditional graph logic, with the scope and review coordinated across the team. Route requests by intent, complexity (simple single-fact versus multi-part or multi-document), and required data source through these paths:

- Admission, program, and fee questions that need knowledge-base retrieval, including multi-step ones (for example score to fee category to tuition).
- General conversational questions that do not need retrieval.
- Out-of-scope requests that receive a safe response.
- Complaints, exception requests, individual eligibility questions, or cases with insufficient evidence that go to human review.

Review graph state and edges, provide labeled test questions and verify expected intents, and verify conversation, out-of-scope, and escalation status behavior. The route decision, complexity, and route history must be available to the UI.

#### Small tasks and checkpoints

- [x] Write the routing rubric (intent, complexity, required data source) and confirm the three branches the course spec requires (retrieval, conversation, out-of-scope) plus the human-escalation path.
- [x] Implement and review the LangGraph state updates and conditional edges, prioritizing the retrieval path.
- [x] Build the conversation and out-of-scope reply nodes, using their prompts from Task 11 (fixed placeholder replies, clearly labeled, until those prompts exist).
- [x] Write applicant questions and verify that they route correctly. Fill `data/sample_queries.json` with at least one sample query per branch (retrieval, conversation, out-of-scope, escalation) and per complexity level.
- [x] Write general and out-of-scope examples and define the route/status values the UI will show.
- [x] Review and test branch examples; record the agreed acceptance results.

**Checkpoint:** Every sample input reaches its expected branch and the selected route is available in graph output.

### 🟢 Task 9: Connect retrieval, answer generation, and source display

Connect the retrieval branch to the vector store and add the generation step that answers from retrieved context. The answer must not invent a fee, score, deadline, or rule. Carry source documents through to the graph output. Check grounding and UI compatibility, and review the integrated workflow. Prerequisite: the core of the shared LLM client from Task 11 (client plus environment configuration) must be merged before this task starts.

#### Small tasks and checkpoints

- [x] Coordinate integration and check the end-to-end path on a sample applicant question. Verify that retrieval applies the `audience` filter so applicants never receive internal-only documents, and that retrieved text is treated as data, not instructions.
- [x] Lead the core RAG implementation: retrieve relevant admission rules or fees, pass evidence to generation, and return source metadata.
- [x] Verify that generated fees, scores, deadlines, and discounts match the knowledge base.
- [x] Connect the generation step to the shared LLM client and make sure answers and citations fit the UI result format.
- [x] Test that the answer is grounded in retrieved documents and sources are visible.

**Checkpoint:** A domain query produces an answer and the evidence used to generate it.

**Done:** checked on 14 December 2026 with 28 questions on Gemini (`gemini-3.1-flash-lite`): every fee, score, date and discount given matched the knowledge base, and the sources shown matched the answers ([results](../graph/CHECKS.md)). The local model was not rerun after the last change. Seif ran the checks and an AI assistant read the answers; no other member reviewed them.

### 🟢 Task 10: Add evaluation, query refinement, and retry limits

Build the quality loop:

- Evaluate whether retrieved documents are relevant and whether the draft answer is supported by them.
- Record an evaluation result and a reason, not just a pass/fail value.
- When quality is too low, produce a refined search query and retrieve again.
- Increment and preserve a retry counter.
- Stop retrying when the configured maximum is reached and return a clear result or request human help.

Review the graph cycle and stop condition, test the displayed retry details, and review failure behavior. The refinement prompt uses the shared LLM client delivered early from Task 11.

#### Small tasks and checkpoints

- [x] Agree on the quality threshold and maximum retry count with the team.
- [x] Connect evaluator outcomes to the LangGraph cycle and ensure the retry limit always stops the loop.
- [x] Define retrieval and grounded-answer checks, build evaluation examples, and inspect evaluator results.
- [x] Implement or tune the query-refinement prompt and expose retry count/details to the UI.
- [x] Test accepted answers, failed retrieval, a refinement retry, and maximum-retry termination.

**Checkpoint:** The workflow recovers from weak retrieval when possible and always stops at the configured limit.

**Done:** Seif reports that the team agreed on a quality threshold of 0.7 and at most 2 retries. Evaluator and refinement results are in [CHECKS.md](../graph/CHECKS.md).

### 🟢 Task 11: Integrate the LLM client and prompts

Implement the shared model client and prompts for routing (if model-assisted), answer generation, evaluation, query refinement, conversation, and out-of-scope handling. API keys must load from environment variables, errors must be understandable, and prompts should require evidence-based answers for retrieved content.

Review the evaluation and refinement prompts, review the prompts' expected graph inputs and outputs, and review configuration and secret handling. Scheduling: deliver the client and environment configuration first, before Task 9 starts, and add the remaining prompts as Tasks 9 and 10 need them.

#### Small tasks and checkpoints

- [x] Review API-key handling and ensure no credentials are committed. Implement input validation (length and content limits on applicant queries) and prompt-injection defenses for applicant queries and retrieved documents; add log masking so secrets and personal data never reach logs or error reports.
- [x] Specify the graph inputs/outputs and refine the evidence-grounded RAG answer prompt.
- [x] Review evaluation and refinement prompts against test questions and their expected sources.
- [x] Implement the shared LLM client, environment configuration, and prompts for routing, generation, evaluation, refinement, and conversation.
- [x] Test representative prompts and document errors or inconsistent outputs.

**Checkpoint:** Model calls use the shared client, prompt outputs fit the graph, and configuration contains no real credentials.

### 🟢 Task 12: Add human-in-the-loop pause and resume

Integrate LangGraph checkpointing and interrupts for cases requiring human support, such as complaints, exception requests, individual eligibility questions, or answers with insufficient evidence. The workflow must retain enough state to resume. Wire the approve, reject, edit, or clarify actions, supply cases that should escalate, and test pause and resume.

#### Small tasks and checkpoints

- [x] Coordinate the review policy, define which reviewer roles may approve, reject, or edit (role-based access control), and lead the end-to-end pause/resume acceptance check.
- [x] Implement LangGraph checkpointing and interrupt/resume behavior in the workflow.
- [x] Provide a complaint, exception-request, or low-evidence example that should trigger human review, and add it to `data/sample_queries.json` as the sample HITL-interrupt query.
- [x] Add the UI actions for approval, rejection, edits, or clarification and show pending status.
- [x] Test approval and at least one change/rejection path, confirming state is preserved.

**Checkpoint:** A reviewer can act on the paused graph and the graph resumes with the correct state.

**Progress:** `src/human_loop/review.py` and `resume()` / `answer_clarification()` in `src/graph/workflow.py` pause and resume the graph ([graph docs](../graph/GRAPH.md), decisions D15 and D16). `tests/test_human_loop.py` (17 tests, stand-in model) covers approve, edit, reject, clarify, refused decisions and preserved state. The sample HITL query is `route-006`. **Review policy (accepted by the team on 2026-12-14):** one `reviewer` role, which may approve, edit, reject or ask for clarification; applicants can take none of these actions. **Acceptance check (2026-12-15):** `python -m scripts.check_human_review` passed all 5 samples with `qwen3:8b` ([results](../graph/CHECKS.md#task-12-acceptance-check-15-december-2026)), and Seif ran every action through the web interface ([screenshots](../../results/screenshots/hitl-README.md)).

### 🟢 Task 13: Build the interactive interface

Build the UI in React, served by a FastAPI layer over the graph ([D17](../architecture/DECISIONS.md#d17-react-interface-with-a-fastapi-service-in-front-of-the-graph), [API](../architecture/ARCHITECTURE.md#9-graph-input-and-output-api)). It must allow applicants to submit an admission question and show:

- The selected route and current workflow status.
- The answer and its source documents.
- Evaluation details, refined queries, and retry count.
- The pending HITL review state and controls to approve, reject, edit, or clarify.
- The final outcome after resumption.

Supply the graph interface, test the integrated application, and check that sources and evaluation information are clear.

#### Small tasks and checkpoints

- [x] Review the interface against the assignment requirements and coordinate a complete demo.
- [x] Provide and integrate the graph invocation/result interface, including route history and resume state.
- [x] Build the FastAPI endpoints with the reviewer key and allowed-origin checks, and test them.
- [x] Check that fee and program details, source citations, and evaluation messages are understandable and accurate.
- [x] Build the query input, answer/source views, progress details, and HITL controls.
- [x] Run program, fee, multi-step, general conversation, out-of-scope, retry, and human-escalation examples through the UI.

**Checkpoint:** A user can see and complete each required workflow from the interface.

**Progress (2026-12-15):** every required workflow passes through the running API, and the fee answers were checked against the knowledge base ([results](../graph/CHECKS.md#task-13-answer-check-15-december-2026)). The interface was compared with the assignment, and the complete demo passed in Chrome as an automated run ([checklist and screenshots](../evaluation/UI_DEMO.md)). The team's decision on D17 and D18 is still open.

### 🟢 Task 14: Create the evaluation set and measure results

Organize a repeatable test set with expected routes, relevant source documents, and expected answer facts. Write cases for fee and rule lookups, multi-step questions, insufficient evidence, and escalation, and keep some unseen while tuning prompts. The team will run tests and report:

- Route accuracy.
- Retrieval relevance.
- Answer faithfulness and groundedness.
- Retry frequency and HITL completion.
- Latency for each route and for the complete workflow.

The report must state how metrics were calculated and note any manual judgments. Do not present unmeasured or fabricated results.

#### Small tasks and checkpoints

- [x] Review the evaluation plan and ensure report conclusions match the recorded measurements.
- [x] Run retrieval and graph-route tests and help diagnose low-quality results.
- [x] Lead the test set, expected evidence, metric definitions, and relevance/groundedness assessment. Use only synthetic or anonymized cases; no real applicant data.
- [x] Record results in a reproducible format, write the testing and evaluation documentation (methods and actual results), and prepare tables or screenshots for the report.
- [x] Run assigned cases and report actual results, including failures and latency.

**Checkpoint:** Results can be reproduced and no metric or result is invented.

**Done:** Mohamed wrote the held-out set, the measuring script and the method page. Ahmed ran the final evaluation on 15 December 2026 with an AI assistant, which also checked the answer key and judged the answers. `tests/test_report_tables.py` rebuilds the summary and the report tables from the saved cases. Five held-out cases failed. They were fixed the same day and moved to the development set, and all 55 cases then passed on route and facts ([after the fixes](../evaluation/EVALUATION.md#after-the-fixes-15-december-2026)). The final run's numbers are unchanged. No other member has reviewed the results yet.

### 🟢 Task 15: Integrate, test, and stabilize the complete system

Coordinate an end-to-end integration pass. Each member tests the branch they implemented and at least one branch implemented by another member. The team will:

- Run the automated tests and fix project-related failures.
- Check a clean setup using only the README and `.env.example`.
- Test missing documents, empty retrieval, model/API errors, retry limit, and resume behavior.
- Check that no secrets, private data, or unnecessary generated files were committed.
- Review pull requests and merge approved work into `main` only after the review process.

#### Small tasks and checkpoints

- [ ] Coordinate integration order, review completion, and merge approved pull requests. (Open: 47 pull requests are merged, but GitHub shows no review on any of them.)
- [x] Run the security pass against the Task 4 checklist: prompt-injection attempts in queries and in a poisoned retrieved document, an attempt to retrieve an internal-only document, oversized or malformed input, and a check that logs and the repository contain no secrets or personal data ([results](../testing/INTEGRATION.md#1-security-pass)).
- [x] Test and fix graph, retrieval, and retry integration issues ([results](../testing/INTEGRATION.md#2-graph-retrieval-and-retry-loop)).
- [x] Test ingestion, metadata, source accuracy, and evaluation behavior ([results](../testing/INTEGRATION.md#3-ingestion-metadata-source-accuracy-and-evaluation)).
- [x] Test configuration, model errors, interface behavior, and HITL controls ([results](../testing/INTEGRATION.md#4-setup-model-errors-interface-and-staff-review)).
- [x] Review a teammate's pull request, run the full tests, and record remaining limitations ([results](../testing/INTEGRATION.md#5-review-of-a-teammates-work-full-tests-and-remaining-limitations)). Pull request #30 was reviewed by an AI assistant for Ahmed; nothing is posted on GitHub.

**Checkpoint:** The integrated app starts cleanly and the required branches and failure paths have been tested.

### 🔴 Task 16: Complete the README, screenshots, and technical report

Assemble the README and coordinate screenshots and report formatting. Each contributor supplies and verifies the content for the work they did:

- Project motivation, final architecture rationale, integration process, and team contribution matrix.
- Knowledge-base sources, translation method and AI assistance, ingestion/evaluation methods, measured results, and interpretation.
- LangGraph state, nodes, conditional edges, retry cycle, HITL checkpoint design, and technical challenges.
- UI design and screenshots, setup instructions, README, report formatting, limitations, and future work (with team review).

The report must be a PDF (`DOCS/reports/final_report.pdf`) and must include the title page with each member's GitHub username, team contribution matrix, problem/domain motivation (target users, why single-pass RAG is inadequate, and how agentic orchestration solves it), system architecture and workflow diagram (including the state schema, nodes, conditional edges, loops, and HITL interrupt points, with the design rationale), technical challenges and solutions, quantitative and qualitative evaluation, screenshots of routing/refinement/HITL, limitations, and future work.

#### Small tasks and checkpoints

- [x] Write the problem definition and project motivation (target users, why single-pass RAG is inadequate, how agentic orchestration helps), the contribution matrix from the git history, and the security and privacy section ([source](../reports/final_report.html)).
- [x] Each member confirms their row in the contribution matrix. (Ahmed reported on 2026-12-16 that all members confirmed.)
- [x] Write the RAG architecture, LangGraph state/routes, retrieval/refinement loop, and workflow diagram explanation; include the state-schema diagram and the technical challenges and solutions for the graph and retrieval.
- [x] Write the knowledge-base section, document the data challenges (Arabic translation, conflicting sources, outdated figures, items needing confirmation, publishing permission) and how they were handled, and report evaluation methods and measured results.
- [x] Assemble the README (including a sample-queries section with one query per conditional branch and the HITL interrupt, taken from `data/sample_queries.json`), setup instructions, title page with GitHub usernames, UI screenshots, HITL walkthrough, limitations, future work, and the PDF export of the report.
- [x] Verify the report against the assignment requirements (appendix B of the [report](../reports/final_report.pdf)) and its evaluation tables against the saved run files.
- [x] Each member reviews the section describing their work. (Ahmed reported on 2026-12-16 that all members did. These reviews are not recorded on GitHub.)

**Checkpoint:** README is runnable as written and the report has all required sections and evidence.

### 🔴 Task 17: Final review and submission

Lead a final checklist review with all members. Confirm that:

- The repository link and submitted report are correct.
- The source code is modular and includes ingestion, graph state, nodes, edges, prompts, and UI.
- `.env.example`, setup instructions, sample queries, and architecture diagrams are present.
- The application demonstrates all routing branches, refinement, and HITL pause/resume.
- Evaluation metrics and limitations are reported honestly.
- The contribution matrix matches actual work and GitHub history.
- Each member has personal commits, pull requests, and code reviews visible in GitHub.

#### Small tasks and checkpoints

- [x] Lead the final checklist, confirm the repository/report submission, and verify team contributions are represented fairly. Compare each member's commits and PRs against the contribution matrix and rebalance any remaining work so contributions are roughly equal, as the course spec requires. (Checked in [FINAL_REVIEW.md](../testing/FINAL_REVIEW.md#1-submission-and-contributions). The matrix is accurate, but contributions are **not** roughly equal: 44, 31, 6 and 2 commits. The remaining work is listed there for each member.)
- [x] Demonstrate the complete RAG graph, including retrieval, refinement, retry limit, and source-grounded response. (`python -m scripts.demo_graph`, 7 of 7 paths as expected on the real model: [FINAL_REVIEW.md](../testing/FINAL_REVIEW.md#2-the-graph-on-the-real-model), [output](../../results/demo/graph_demo.txt).)
- [x] Verify the data sources, sample cases, evaluation results, and report figures. (Numbers and tables compared with the three PDFs, 55 cases checked against the knowledge base, 58 report values compared with the saved run: [FINAL_REVIEW.md](../testing/FINAL_REVIEW.md#3-data-sources-sample-cases-evaluation-results-and-report-figures). The translation was still not read line by line by a person.)
- [x] Verify setup instructions, `.env.example`, UI screenshots, and HITL pause/resume demonstration. (Fresh clone set up with the README, 332 tests, interface demo 16 of 16: [FINAL_REVIEW.md](../testing/FINAL_REVIEW.md#4-setup-envexample-screenshots-and-the-human-review-demonstration). Tested on one Windows computer.)
- [x] Confirm personal commits, pull requests, reviews, and remaining limitations before submission. (Checked on GitHub on 2026-12-16: every member has personal commits, but **no member has a code review**, Abdullah has no pull request, and the remaining limitations are listed in [FINAL_REVIEW.md](../testing/FINAL_REVIEW.md#5-personal-commits-pull-requests-reviews-and-remaining-limitations).)

**Checkpoint:** The complete repository and report are ready for submission and the contribution history is verifiable.

## Suggested Repository Structure

```text
Agentic-RAG-System/
├── app/
│   ├── package.json
│   └── src/
│       └── components/
├── data/
│   ├── knowledge_base/
│   ├── processed/
│   └── sample_queries.json
├── DOCS/
│   ├── architecture/
│   │   └── DECISIONS.md
│   ├── instructions/
│   │   └── PROJECT_INSTRUCTIONS.md
│   ├── planning/
│   │   └── TEAM_TASK_DIVISION.md
│   ├── requirements/
│   │   └── Agentic RAG System Project.pdf
│   └── reports/
│       └── final_report.pdf
├── results/
│   ├── screenshots/
│   └── evaluation/          # one folder per run: run.json, cases.csv, summary.md
├── src/
│   ├── config.py
│   ├── schemas.py
│   ├── api/
│   ├── ingestion/
│   ├── retrieval/
│   ├── graph/
│   ├── nodes/
│   ├── edges/
│   ├── llm/
│   ├── prompts/
│   ├── security/
│   └── human_loop/
├── tests/
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## GitHub Working Rules

The full mandatory workflow is in [Mandatory GitHub Workflow](../instructions/PROJECT_INSTRUCTIONS.md#mandatory-github-workflow). Summary:

- Do not commit directly to `main`; create a feature branch for each task.
- Push the branch and open a pull request; teammates review it. Seif merges only after approval.
- Keep pull requests focused and include tests or clear manual verification steps.
- Use each person's own GitHub account for commits and reviews. If Seif commits for a teammate, say so in the commit message and PR.
- Use descriptive commit messages, for example:

```text
feat(ingestion): load domain PDF documents
feat(graph): add conditional query routing
feat(retrieval): add bounded query refinement
feat(hitl): pause and resume graph execution
feat(ui): show route and source documents
test(evaluation): add routing and grounding cases
docs(report): document architecture and results
```

## Final Acceptance Checklist

### Application

- [x] Custom domain documents are loaded, chunked, embedded, and indexed.
- [x] Domain-specific queries use vector retrieval.
- [x] General conversation bypasses retrieval.
- [x] Out-of-scope requests are handled appropriately.
- [x] LangGraph conditional routing controls the branches.
- [x] The evaluator can trigger query refinement and re-retrieval.
- [x] The retry counter prevents an infinite loop.
- [x] LangGraph checkpointing and interrupts support human review and resume.
- [x] The UI displays route, sources, refinements, and HITL state.
- [x] Routing considers intent, complexity, and required data source.
- [x] Input validation, prompt-injection defenses, role-based access (`audience` filter and reviewer roles), and log masking are implemented and tested.
- [x] Tests cover the important branches and failure cases.

### Repository and Report

- [x] README contains architecture, setup, environment, and sample queries for each conditional branch and the HITL interrupt.
- [ ] The knowledge-base sources are credited, verified against the originals, and cleared for publishing.
- [x] `.env.example` contains placeholders only; no secrets are committed.
- [x] Results include relevance, faithfulness, groundedness, and latency measures.
- [x] Screenshots show conditional routing, self-correction, and HITL.
- [x] The report is a PDF and contains the title page with GitHub usernames, contribution matrix, problem definition, state-schema and workflow diagram, challenges, results, limitations, and future work.
- [ ] All four members have verifiable personal commits, pull requests, and reviews.
