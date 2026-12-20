# Architecture Decision Log

Each entry records a decision, the options considered, and the tradeoffs. To change an accepted decision, add a new entry that replaces it rather than editing the old one.

**D1 to D14 were written by Mohamed and approved by all four members on 2026-12-11.** Any member can reopen one by adding a new entry in a pull request. D15 and D16 were added by Mohamed for Task 12 and accepted by the team on 2026-12-14; D16 replaces the "one `thread_id` per conversation" part of D10. D17 (React interface) and D18 (applicant accounts) are proposed and wait for the team.

The design these decisions produce is in [ARCHITECTURE.md](ARCHITECTURE.md).

| ID | Decision | Status |
|---|---|---|
| D1 | One LangGraph state graph with a shared typed state | Accepted 2026-12-11 |
| D2 | Keep the original question and a separate search query | Accepted 2026-12-11 |
| D3 | Model-based classification with structured output, plus input validation in code | Accepted 2026-12-11 |
| D4 | Four routes, with human review as its own route | Accepted 2026-12-11 |
| D5 | One evaluator after generation, scoring relevance and groundedness | Accepted 2026-12-11 |
| D6 | Retry limit counts refinements; limit reached goes to human review | Accepted 2026-12-11 |
| D7 | Escalation cases live in policy, not in retrieval | Accepted 2026-12-11 |
| D8 | Access control by `audience` metadata and user role | Accepted 2026-12-11 |
| D9 | Section-based chunking that keeps table headers | Accepted 2026-12-11 |
| D10 | In-memory checkpointer for development | Accepted 2026-12-11 |
| D11 | Shared contracts in one standard-library module | Accepted 2026-12-11 |
| D12 | Skip generation when retrieval returns nothing | Accepted 2026-12-11 |
| D13 | Answers citing a "needs confirmation" source go to human review | Accepted 2026-12-11 |
| D14 | No follow-up questions in the core version | Accepted 2026-12-11 |
| D15 | A clarification reply is added to the question and the run starts again | Accepted 2026-12-14 |
| D16 | Pause in a separate node, one shared graph, one thread per question | Accepted 2026-12-14 |
| D17 | React interface with a FastAPI service in front of the graph | Proposed 2026-12-14 |
| D18 | Optional applicant accounts with saved chat history | Proposed 2026-12-14 |
| D19 | Arabic questions are translated in, answered in English, and translated back | Proposed 2026-12-20 |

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

**Tradeoffs:** One call keeps latency lower on local hardware. Grading documents first would skip generation for clearly bad retrievals, but it adds a model call to every question. Requiring `grounded` separately means a high score can never pass an answer with an unsupported fee. The reason feeds `refine_query`, so the rewrite knows what was missing. D12 adds a free check in code for the case where retrieval finds nothing.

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

**Tradeoffs:** Fixed-size splitting is simplest but can cut a fee row away from its column names, which turns a correct number into a wrong answer. One chunk per document is too large for precise retrieval. Section-based splitting needs custom code but keeps each fee with its program, category and source page. Two sections are over 1000 characters today and need the table-aware split.

## D10: In-memory checkpointer for development

**Decision:** Use LangGraph's in-memory checkpointer, with one `thread_id` per conversation.

**Tradeoffs:** No setup, but paused reviews disappear when the app restarts. That is acceptable for a demo. A SQLite checkpointer can replace it later without changing the nodes, because only the graph builder chooses the checkpointer.

## D11: Shared contracts in one standard-library module

**Decision:** All enums and data shapes live in `src/schemas.py`, using `TypedDict` and `StrEnum` from the standard library.

**Options:** Pydantic models; plain strings documented in Markdown; one module of typed definitions.

**Tradeoffs:** `TypedDict` is what LangGraph expects for state and adds no dependency, but it does not validate values at runtime. Structured model outputs (classify, evaluate) still need validation in their nodes. Plain strings would be easy to mistype across four people's modules; with one shared module, a misspelled name such as `Route.RETRIVE` raises an error instead of silently taking the wrong branch, and editors can autocomplete the names.

## D12: Skip generation when retrieval returns nothing

Resolves open question 1: is one evaluator call enough, or should documents be graded before generation?

**Decision:** Keep the single evaluator from D5. Add one check in code, not a model call: when `retrieve` returns no documents, it records a failed `evaluation` with the reason "No documents found for the search query", and the graph skips `generate` and `evaluate` and follows the same retry rule as a failed evaluation.

**Options:** a model call that grades every chunk before generation (corrective RAG); one evaluator only; one evaluator plus the empty-result check.

**Tradeoffs:** Grading each chunk with the model would cost an extra call on every question, which is slow on a laptop running `qwen3:8b`. The empty-result check costs nothing, removes the clearest waste (generating an answer from no evidence), and uses the empty-result outcome Task 7 must build anyway. Retrieved chunks that are present but off-topic are still caught by the evaluator. If Task 14 shows many wrong answers from weak chunks, a grading step can be added later between `retrieve` and `generate` without changing the state.

## D13: Answers citing a "needs confirmation" source go to human review

Resolves open question 2: should such answers go to review, or be delivered with a warning only?

**Decision:** Go to review, with reason `needs_confirmation`. The trigger is a **cited** source (one in `sources`) with `needs_confirmation = true`, not any retrieved chunk. The reviewer usually approves the draft, and the applicant receives it with the warning shown.

**Options:** warning only; review for any retrieved chunk marked "needs confirmation"; review only for cited sources.

**Tradeoffs:** A warning alone is faster for the applicant, but it contradicts the team's own escalation policy (`escalation.md` sends "needs confirmation" questions to a human) and the rule to escalate when evidence is uncertain. Checking every retrieved chunk would send too many questions to review, because several documents contain such notes in sections the answer does not use. Limiting it to cited sources keeps review for answers that really depend on unconfirmed facts, such as the Aswan fee currency or the Engineering study length. It also gives the demo a natural human-review example.

**Addition (2026-12-15, Ahmed, not yet reviewed by the team):** the model sometimes takes a figure from a marked section and cites another one (`route-025`: the 30% sibling discount), and the answer then skipped review. `generate` now adds a marked chunk to `sources` when the answer holds a percentage or fee that is in that chunk and in no cited chunk. It stays narrow on purpose: years, dates and figures repeated from the question are ignored, and wrongly cited facts without such a figure are still missed.

## D14: No follow-up questions in the core version

Resolves open question 3: should follow-ups such as "and in Cairo?" be supported now?

**Decision:** Not in the core version. Each question is answered on its own. Follow-ups stay a Level 2 idea (number 8 in `BEST_PROJECT_TARGET.md`).

**Options:** support them now by adding chat history and a step that rewrites the follow-up into a full question; leave them for later.

**Tradeoffs:** Follow-ups make the assistant feel more natural, but they add a state field, a model call and a new class of test cases before the required features exist. The course does not require them. The design leaves room: a later change can add a `chat_history` field and a `condense_question` node before `classify` on the same `thread_id`, without changing the other nodes. Until then, the UI should tell applicants to ask complete questions.

## D15: A clarification reply is added to the question and the run starts again

Closes the gap noted in `DOCS/planning/HANDOFF.md`: nothing carried the applicant's reply back after a reviewer chose `clarify`.

**Decision:** After `clarify`, the graph pauses in `await_clarification`. `answer_clarification(thread_id, reply)` checks the reply like a new question (empty, too long, injection), then resumes the graph with it. The node appends the reviewer's question and the reply to `question`, resets every field of the previous attempt (answer, documents, sources, evaluation, `retry_count`, review), and sends the run back to `classify`. It does not go through `validate_input` again: each part was already checked on its own, and checking the combined text refused valid replies (too long, or an injection match on the reviewer's own words).

**Options:** add a `chat_history` field and change the classify and generate prompts to read it; start a new thread with a new question; append the reply to `question` on the same thread.

**Tradeoffs:** A chat history is the cleaner model of a conversation, but it changes prompts that were tuned and checked in Tasks 8 to 11, and D14 left follow-ups out of the core version. A new thread loses the link between the review and its outcome. Appending keeps one thread per case and needs no prompt changes; the reply is still the applicant's own words, so D2 (never replace `question` with a model rewrite) holds. The cost is a longer question: a long reply can exceed `MAX_QUERY_CHARS` and end as `invalid_input`. Resetting `retry_count` gives the clarified question a fresh retry budget; the loop is still bounded because each pass needs a new reviewer decision and a new reply.

## D16: Pause in a separate node, one shared graph, one thread per question

**Decision:**

- `human_review` marks the run pending and returns; the next node, `review_decision`, calls `interrupt()`. LangGraph saves a node's changes only when the node finishes, so if `human_review` itself called `interrupt()`, the saved state would not yet say "pending" and the UI could not show why the run stopped.
- `run()`, `resume()`, `answer_clarification()` and `get_result()` share one compiled graph (`get_graph()`), because the in-memory checkpointer (D10) lives inside the compiled graph.
- Every question gets a new `thread_id`; `run()` refuses a used one.
- Decisions are checked in `resume()` before the graph continues, so a refused decision leaves the run paused instead of failing inside the node.

**Tradeoffs:** One more node in the graph and in the step history. A thread per question means a reviewer's list must be built from thread ids the UI keeps; in return, two questions' history and retry lists never mix, and a new question can never silently replace a pending review. Paused runs are still lost when the app restarts (D10); a SQLite checkpointer would fix that without changing the nodes.

## D17: React interface with a FastAPI service in front of the graph

**Decision:** Build the interface in React (Vite, TypeScript) in `app/`, and serve the graph to it through a FastAPI service in `src/api/`. This replaces the Streamlit page in the earlier design. The endpoints are in section 9 of the architecture. Reviewer endpoints require a shared key from `REVIEWER_API_KEY`, and the server, not the browser, sets the role.

**Options:** Streamlit; Gradio; React with a FastAPI service.

**Tradeoffs:** React gives full control over how routes, retries and the review panel look. The cost is a second toolchain (Node.js), an HTTP API with its own tests, and new dependencies (FastAPI, Uvicorn, React, Vite), all of which Streamlit would have avoided because it calls the graph directly. A browser can send any request, so D8's "the UI sets the role" no longer holds: the key stops applicants from reading drafts or deciding reviews, but it is one shared secret, not a login, and the report must say so. The project stays Python with LangChain and LangGraph, as the course requires; only the interface is TypeScript.

## D18: Optional applicant accounts with saved chat history

**Decision:** Applicants may create an account with only a username and a password, and log in to have their chat saved; guests chat as before. `src/api/accounts.py` keeps accounts, sessions and saved messages in one SQLite file (`ACCOUNTS_DB_PATH`, git-ignored). Passwords are hashed with scrypt and a random salt; the session is a random token in an HttpOnly, SameSite=Lax cookie, and only its SHA-256 hash is stored. Five wrong passwords lock a username for a minute. For a signed-in applicant the API saves each question and the applicant's view of its reply (never a reviewer's draft), updates the saved reply when staff decide, and offers "Delete my history". A saved run that was waiting for staff when the server restarted is shown as expired (D10).

**Options:** no accounts (each visit starts empty); keep the chat only in the browser (`localStorage`); username and password accounts on the server; email or Google sign-in.

**Tradeoffs:** Saving chats means storing what applicants type, which can include personal details, so it is opt-in, collects no email or name, lets the applicant delete it, and stays out of the repository and the logs. Browser-only storage would keep nothing on the server but would not follow the applicant to another device and could not show staff decisions made after the tab closed. Email or Google sign-in would allow password reset but collects more personal data and needs an email service or OAuth setup; without it, a forgotten password means a new account. The store uses only Python's standard library (sqlite3, hashlib), so it adds no dependency. Saved history does not change D14: each question is still answered on its own. Paused runs are still lost on restart (D10); a SQLite checkpointer would fix that and could share the same file later.

## D19: Arabic questions are translated in, answered in English, and translated back

**Decision:** An applicant can choose Arabic in the interface (`language: "ar"` in the request). The graph, the knowledge base and the code checks (fee tables, score categories, deadlines) stay in English. A new node, `translate_input`, runs after `validate_input` for an Arabic question and writes the English translation to `question` and what the applicant typed to `original_question`. The graph then runs unchanged. `finalize` translates the answer and the warnings into Modern Standard Arabic (`review_decision` and `await_clarification` do the same for staff replies). Replies that are fixed text (out of scope, invalid input, staff rejection) exist as Arabic constants and need no model call.

**Every translation is checked in code**, because a wrong number is worse than an English answer:

- it must contain exactly the same numbers as the text it came from (digit style and thousands separators are ignored);
- it must name the same campuses (the model once turned "Alamein" into "10th of October");
- it must be in the target language;
- one retry is allowed. If an Arabic question still cannot be translated reliably, it is refused politely and nothing is guessed. If an answer cannot be translated, it stays in English with a warning in both languages.

The translated question is checked again with `looks_like_injection`, so a question cannot hide an instruction in Arabic that the filter would catch in English. Staff see the English question and the draft in English, with the applicant's Arabic words under the question. If staff write in English, the applicant gets an Arabic version; if they write in Arabic, it is sent as written. A staff question to the applicant and the applicant's reply are translated the same way.

**Options:** English only; a multilingual embedding model and a bilingual knowledge base (the Arabic documents, re-indexed); translate at the edges and keep the English pipeline (chosen).

**Tradeoffs:** Re-indexing the Arabic documents would avoid translating answers, but it means a second knowledge base to keep in step, new embeddings and a new evaluation of retrieval, prompts and the code checks (they read English text). Translating at the edges reuses everything that was measured, and the number and campus checks protect the facts that matter. The cost is two or three more model calls per Arabic question (about 2 to 4 seconds), and a translation can still be awkward: the checks protect numbers and campuses, not wording. D2 is kept in spirit: `question` is no longer what the applicant typed, but `original_question` is, and only a verified translation replaces it. The sources, tab names and technical labels stay in English. Arabic quality was checked on 16 questions by rules, not by a native speaker ([results](../evaluation/ARABIC.md)).
