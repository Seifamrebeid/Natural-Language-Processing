# Architecture Decision Log

Each entry records a decision, the options considered, and the tradeoffs. Status is **Proposed** until all four members approve it; then change it to **Accepted** with the date. To change an accepted decision, add a new entry that replaces it rather than editing the old one.

The design these decisions produce is in [ARCHITECTURE.md](ARCHITECTURE.md).

| ID | Decision | Status |
|---|---|---|
| D1 | One LangGraph state graph with a shared typed state | Proposed |
| D2 | Keep the original question and a separate search query | Proposed |
| D3 | Model-based classification with structured output, plus input validation in code | Proposed |
| D4 | Four routes, with human review as its own route | Proposed |
| D5 | One evaluator after generation, scoring relevance and groundedness | Proposed |
| D6 | Retry limit counts refinements; limit reached goes to human review | Proposed |
| D7 | Escalation cases live in policy, not in retrieval | Proposed |
| D8 | Access control by `audience` metadata and user role | Proposed |
| D9 | Section-based chunking that keeps table headers | Proposed |
| D10 | In-memory checkpointer for development | Proposed |
| D11 | Shared contracts in one standard-library module | Proposed |

---

## D1: One LangGraph state graph with a shared typed state

**Decision:** Build the assistant as one `StateGraph` over `GraphState` (`src/schemas.py`). Nodes return only the fields they change.

**Options:** a LangChain chain with `if` statements; a tool-calling agent that decides its own steps; an explicit state graph.

**Tradeoffs:** The explicit graph is more code than a chain, and less flexible than a free agent. But the course requires conditional edges, a cyclic retry loop and interrupts, all of which LangGraph provides directly. The fixed shape also makes every path testable and visible in the UI, which a free agent does not.

## D2: Keep the original question and a separate search query

**Decision:** `question` is never changed. `refine_query` rewrites only `search_query` and appends the old one to `refined_queries`.

**Tradeoffs:** One extra field. Without it, each refinement drifts further from what the applicant asked, and the evaluator ends up judging the answer against the rewritten query instead of the real question.

## D3: Model-based classification with structured output, plus input validation in code

**Decision:** `classify` asks the model for a structured result (`intent`, `complexity`, `data_source`, `doc_hints`) validated against the enums. Length and empty-input checks run in code first, in `validate_input`. If the model returns an invalid value, the run fails with a readable error rather than guessing a route.

**Options:** keyword rules only; an embedding similarity classifier; the model.

**Tradeoffs:** The model is slower (one extra call per question) and can be wrong, but it handles paraphrases that keyword rules miss, and it can judge complexity. Route accuracy is measured in Task 14, so a weak classifier will show up in the numbers. Keyword rules remain an option for a quick pre-check later.

## D4: Four routes, with human review as its own route

**Decision:** `retrieve`, `converse`, `out_of_scope`, `human_review`.

**Tradeoffs:** The course names three branches (retrieval, conversation, out-of-scope). Complaints and exception requests should not be answered from documents at all, so sending them straight to review is safer than retrieving first and escalating later. The cost is one more branch to test.

## D5: One evaluator after generation, scoring relevance and groundedness

**Decision:** `evaluate` runs once after `generate` and returns a score from 0 to 1, two booleans (`retrieval_relevant`, `grounded`) and a reason. It passes when `score >= QUALITY_THRESHOLD` and `grounded` is true.

**Options:** grade the documents before generating (corrective RAG); grade only the answer; grade both in one call.

**Tradeoffs:** One call keeps latency lower on local hardware. Grading documents first would skip generation for clearly bad retrievals, but it adds a model call to every question. Requiring `grounded` separately means a high score can never pass an answer with an unsupported fee. The reason feeds `refine_query`, so the rewrite knows what was missing. Open question 1 in ARCHITECTURE.md asks the team to confirm this.

## D6: Retry limit counts refinements; limit reached goes to human review

**Decision:** `retry_count` starts at 0 and increases by one in `refine_query`. The edge after `evaluate` refines only while `retry_count < MAX_RETRIES`. At the limit, the question goes to human review with reason `insufficient_evidence`.

**Tradeoffs:** With `MAX_RETRIES = 2` a question can take three retrievals, which costs time on a laptop. A lower limit is faster but recovers less often; Task 14's "with vs. without retry loop" comparison will show whether the retries help. Ending in review instead of a weak answer follows the project rule to escalate when evidence is insufficient.

## D7: Escalation cases live in policy, not in retrieval

**Decision:** The cases in `escalation.md` are written into the classify prompt and the escalation rules. The file stays `audience: internal`, so applicants never retrieve it.

**Tradeoffs:** The list is maintained in two places (the document and the prompt), so a change must update both. The alternative, letting applicants retrieve the internal file, breaks the access rule. Searching it with a separate internal-only retriever adds a call to every question for a short list that rarely changes.

## D8: Access control by `audience` metadata and user role

**Decision:** Every chunk carries `audience`. Retrieval filters with `ALLOWED_AUDIENCES[user_role]`: applicants get `customer` only, reviewers get both. The review node accepts decisions only from the `reviewer` role.

**Tradeoffs:** The filter is enforced in the vector-store query, not after retrieval, so internal text never reaches an applicant's prompt. There is no login yet, so the role is set by the UI; this is a demonstration of role-based access rather than real authentication, and the report must say so.

## D9: Section-based chunking that keeps table headers

**Decision:** Split each document by `##` section. Keep a section whole when it fits `CHUNK_SIZE`; split larger ones between table rows or list items, repeating the heading and table header in each piece. Store the heading path and source pages with each chunk.

**Options:** fixed-size character splitting; one chunk per document; section-based.

**Tradeoffs:** Fixed-size splitting is simplest but can cut a fee row away from its column names, which turns a correct number into a wrong answer. One chunk per document is too large for precise retrieval. Section-based splitting needs custom code but keeps each fee with its program, category and source page. Three sections are over 1000 characters today and need the table-aware split.

## D10: In-memory checkpointer for development

**Decision:** Use LangGraph's in-memory checkpointer, with one `thread_id` per conversation.

**Tradeoffs:** No setup, but paused reviews disappear when the app restarts. That is acceptable for a demo. A SQLite checkpointer can replace it later without changing the nodes, because only the graph builder chooses the checkpointer.

## D11: Shared contracts in one standard-library module

**Decision:** All enums and data shapes live in `src/schemas.py`, using `TypedDict` and `StrEnum` from the standard library.

**Options:** Pydantic models; plain strings documented in Markdown; one module of typed definitions.

**Tradeoffs:** `TypedDict` is what LangGraph expects for state and adds no dependency, but it does not validate values at runtime. Structured model outputs (classify, evaluate) still need validation in their nodes. Plain strings would be easy to mistype across four people's modules; with one shared module, a misspelled name such as `Route.RETRIVE` raises an error instead of silently taking the wrong branch, and editors can autocomplete the names.
