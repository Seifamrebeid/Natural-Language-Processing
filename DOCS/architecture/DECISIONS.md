# Architecture Decision Log

Each entry records a decision, the options considered, and the tradeoffs. To change an accepted decision, add a new entry that replaces it rather than editing the old one.

**D1 to D14 were written by Mohamed and approved by all four members on 2026-12-11.** Any member can reopen one by adding a new entry in a pull request. D15 and D16 were added by Mohamed for Task 12 and accepted by the team on 2026-12-14; D16 replaces the "one `thread_id` per conversation" part of D10. D17 (React interface) and D18 (applicant accounts) are proposed and wait for the team. D19 (Arabic questions) and D20 (voice chat and streamed progress) were added by Abdullah on 2026-12-19 and are proposed.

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
| D19 | Arabic questions: translated inside classification, answered in Arabic | Proposed 2026-12-19 |
| D20 | Voice chat with speech recognised on our server (Whisper), and streamed progress | Proposed 2026-12-19 |
| D21 | Follow-up questions completed before the graph (reopens D14) | Proposed 2026-12-20 |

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

## D19: Arabic questions: translated inside classification, answered in Arabic

**Decision:** The applicant may ask in Arabic. `src/language.py` detects the language in code (at least a third of the letters Arabic). For an Arabic question, the classifier gets an Arabic variant of its prompt that also returns `english_question`, a translation that uses the knowledge base's own words ("Thanaweya Amma", "fee category", English college names). The state keeps the applicant's words in `question` (D2) and the translation in `english_question`; search, query refinement and every code check (score category, tuition column, fee rows, Aswan) read the translation. The answer, the conversational reply and the fixed replies are written in Arabic. Amounts, scores and category letters keep the form the code checks read (`6260 USD`, `75%`, `الفئة A`), digits are written 0-9, and the checks also read Arabic month names, currency words and "other countries". A missing translation is an error (D3). An answer containing Chinese, Japanese, Korean, Cyrillic, Greek, Hebrew, Devanagari or Thai letters fails evaluation, because the local model sometimes switches to Chinese, and once to Russian, in an Arabic answer. Warnings under the answer (a passed deadline, "needs confirmation") are written in the answer's language, and in voice chat a passed deadline is read aloud after the answer. English questions use the English prompts unchanged, except the conversation prompt below.

**Small talk (added 2026-12-20):** `converse` asks the model only which kind of message it is (`greeting`, `thanks`, `capabilities`, `unclear` or `other`) and sends a fixed reply, written in `src/prompts/templates.py`, for the first four, in both languages. Only `other` ("how are you?") gets a reply written by the model. The reason: when the model wrote Arabic small talk itself, it greeted applicants who had typed random keys ("اتن نتا شسي"), answered "شكرا" with "مرحبا", and called the Academy "أكاديمية الأسد". The classifier sends text with no clear meaning to `conversation`, so it gets "I did not understand, please write your question again" in both languages (English nonsense used to get the out-of-scope reply). A reply that is not the expected JSON is sent as it is. Measured with `qwen3:8b` on 2026-12-20: 31 of 31 messages got the right kind (11 nonsense, 7 greetings, 5 thanks, 5 "what can you do", 3 "how are you"; Egyptian and Modern Standard Arabic, and English); 5 of them were written after the prompt was tuned.

**Alamein (added 2026-12-20):** an Arabic answer once turned "all branches except Alamein" into "the Alamein branch" and gave it the price of the other branches. `wrong_column` in `src/nodes/tuition.py` now fails an answer that names Alamein as the place of a price that is only for the other branches, when no price in the answer is Alamein's alone.

**Options:** translate the knowledge base into Arabic and index both; a multilingual embedding model; a separate translation call before classification; translation inside the classifier call; translate the English answer into Arabic afterwards.

**Tradeoffs:** Folding the translation into the classifier costs no extra model call, so Arabic is as fast as English (measured below), but a mistranslation goes unnoticed until retrieval or evaluation fails, and then the question goes to staff like any failed answer. Re-indexing in Arabic or a new embedding model would change the measured retrieval (Task 14) and need a second verified knowledge base. Translating the answer afterwards would add a call and a place for figures to change after the checks ran. Arabic answer quality has **not** been measured: the Task 14 results are for English only. In a manual check with `qwen3:8b` on 2026-12-19, Arabic fee, conversation, out-of-scope and escalation questions were routed correctly and the fee answers were right, but one refund answer was wrong (caught by the evaluator and sent to staff) and the model once switched to Chinese (now caught in code). An Arabic test set is needed before this is accepted.

## D20: Voice chat with speech recognised on our server (Whisper), and streamed progress

**Decision:** The chat can be used by voice. The browser records the microphone as 16 kHz WAV and sends it to `POST /api/voice/transcribe`, where Whisper (`faster-whisper`, `src/speech.py`) turns it into text on our server. While the applicant speaks, the recording so far is sent again every 0.6 s, so their words are typed into the message box as they say them; recording stops after a pause. The microphone button (dictation) leaves the text in the box to check and send; **Voice chat** sends it at the pause, reads the answer aloud, and opens the microphone again. Spoken numbers are written as digits ("خمسة وسبعين في المئة" -> "75%"), because the fee category is worked out in code from a score written with digits, and phrases Whisper invents for silence are dropped. Answers are read with the browser's voice for the language if it has one, otherwise with a Piper voice on our server (`POST /api/voice/speak`). `POST /api/questions/stream` runs the same graph as `POST /api/questions` but sends each step as its node finishes (NDJSON), so the chat shows what the assistant is doing. `POST /api/warmup` loads the Ollama models and Whisper when the chat opens, and `OLLAMA_KEEP_ALIVE` (default 30 minutes) keeps Ollama's loaded. Voice is optional (`requirements-voice.txt`); without it the microphone is disabled and says why.

**Options:** the browser's speech recognition (Web Speech API); Whisper on our server; a hosted speech API. For speaking: browser voices; Piper on our server; a hosted voice. For speed: stream progress only; skip the evaluator for voice; stream the unchecked draft.

**Tradeoffs:** The browser's speech recognition was built first and failed in testing on 2026-12-19: Chrome and Edge heard speech but returned no text, gave no useful error, send the audio to Google or Microsoft, and Firefox has none. Whisper on our server works in every browser and keeps the audio on our machine, but adds optional dependencies and a model download (about 1.6 GB for `large-v3-turbo`, 480 MB for `small`). Measured on an RTX 5070: about 0.4 to 0.6 s per transcription of a question, so the words keep up with the speaker; on the CPU (`small`) about 2 s, so the words appear in larger steps. Chrome on this machine has no Arabic voice, so Piper's Arabic voice (`ar_JO-kareem`) reads Arabic answers there; it sounds less natural than Edge's online voices, which are used when present. Every check still runs before anything is shown or spoken (D5, D13): streaming only reports progress, so a checked answer takes as long as before (about 7 to 13 s with `qwen3:8b` once loaded, longer with retries). The warm-up matters most: with the model unloaded, the first question waited 153 s in a manual run; loading it at chat open took 7 s in the background. The warm-up must use the same context size as the chat model, or Ollama reloads it. The language is decided before transcribing: Whisper's probabilities for Arabic (counting Persian, Urdu, Pashto and Maltese, which it confuses with Egyptian Arabic) and English are compared, leaning to the chat's language and to Arabic; when Whisper cannot tell (single words such as "شكرا"), the recording is transcribed both ways and the more confident text kept. Letting Whisper choose freely had written short Arabic in Latin letters ("Merhaba") or translated it ("Thank you"). Measured on 2026-12-19 with 120 synthesized Arabic clips (12 questions in Modern Standard and Egyptian Arabic, 5 voices, normal and quiet with noise): recognised as Arabic 99% with the Arabic or the English interface (94% with the English interface before the change), text similarity 0.96; 64 English clips: 98% English. These are synthesized voices, not recordings of real applicants, whose accents, microphones and rooms will do worse.

## D21: Follow-up questions completed before the graph

Reopens D14 (no follow-up questions in the core version). Proposed on 2026-12-20; it needs the team's agreement, as D14 was accepted by all four members.

**Decision:** The chat sends, with each new question, the last answered exchanges it shows (at most 3 are used, each shortened to 600 characters; questions waiting for staff, replies to staff and failures are left out). `src/follow_up.py`, in front of the graph, decides whether the new message needs them: a message that starts like a follow-up ("and …", "what about …", "وفي …", "طيب …", "ولو …") or points back with a word such as "it", "then", "هي", "ده" always does; for any other message one model call answers `standalone` or `follow_up`. A follow-up is rewritten by a second call into one complete question in the applicant's language ("بكم هي بالعملة المصرية؟" after a question about Engineering in category B becomes "بكم هي تكلفة الهندسة في الفئة ب بالعملة المصرية؟"). The graph then answers the complete question like any other, with all its checks, and each question still has its own thread (D16). The chat shows "Understood as: …" under such an answer (`asked` in the API is what the applicant typed, `question` what the graph answered), so a wrong guess is visible. Without history, nothing changes and no model is called. This is the condense step D14 left room for, but outside the graph, so no node, edge or state field changes.

**Options:** keep D14 (ask complete questions); a `chat_history` field and a `condense_question` node inside the graph (D14's plan); one rewrite call for every message after the first; a yes/no decision first, with a check on the words, then a rewrite (chosen).

**Tradeoffs:** Applicants can talk naturally ("and for other countries?"), which they did in testing and which sent such questions to staff for lack of evidence. The cost is up to two short model calls, about 1 to 3 s, and only for messages sent after an answer. The conversation comes from the browser, so it is untrusted like the question: it goes to the model in a `<chat>` data block that its text cannot close, and the complete question goes through the graph's input checks (`tests/test_follow_up.py`). A rewrite can be wrong. With one rewrite call for every message, `qwen3:8b` added "Law" to general questions asked after a question about Law ("What documents do I need?" became "… for the Law application", and the same for housing in Arabic), which is why the decision comes first. Measured with `qwen3:8b` on 2026-12-20: the yes/no decision was right for 24 of 26 messages after a chat, including all 8 that were not used to write its prompt; both misses are covered by the word check or are harmless. In 6 hand-checked conversations (18 messages, English and Arabic), every follow-up was completed correctly and every general question was left unchanged, except "هل في خصم للإخوة؟" after a question about Law, which became "… في مصروفات الحقوق" (it went to staff, as sibling discounts do). These are hand-checked runs, not an evaluation; follow-up cases are not in the Task 14 test set.
