# Architecture and Shared Contracts

> **Status: accepted design (Task 3).** Approved by all four members on 2026-12-11; any member can reopen a decision through a pull request. The design is implemented. The code version of every name below is in [`src/schemas.py`](../../src/schemas.py), and the reasons are in [DECISIONS.md](DECISIONS.md).

## 1. Overview

The assistant is a LangGraph state graph. Each node reads the shared state, does one job, and returns the fields it changed. Conditional edges read the state to choose the next node.

| Layer | Folder | Job |
|---|---|---|
| Ingestion | `src/ingestion/` | Load the Markdown knowledge base with its front matter, split it into chunks |
| Retrieval | `src/retrieval/` | Embed chunks, persist the Chroma index, search with the `audience` filter |
| LLM client | `src/llm/` | One shared Ollama client, used by every node that calls a model |
| Prompts | `src/prompts/` | Classify, generate, evaluate, refine, converse, out-of-scope prompts |
| Nodes | `src/nodes/` | One function per node in section 3 |
| Edges | `src/edges/` | The conditional functions in section 4 |
| Human review | `src/human_loop/` | The pause nodes (`review_decision`, `await_clarification`) and the reviewer-role check |
| Graph | `src/graph/` | Builds and compiles the graph with a checkpointer; `run()`, `resume()`, `answer_clarification()`, `get_result()` |
| Security | `src/security/` | Input validation, prompt-injection checks, log masking |
| API | `src/api/` | FastAPI service that calls the graph functions and returns `GraphResult` as JSON (section 9) |
| UI | `app/` | React app (Vite, TypeScript) that calls the API and shows `GraphResult` |
| Contracts | `src/schemas.py` | All shared names and data shapes |

## 2. Workflow diagram

```mermaid
flowchart TD
    START([Applicant question]) --> V[validate_input]
    V -->|invalid| O[out_of_scope_reply]
    V -->|valid| C[classify]

    C -->|route = retrieve| R[retrieve]
    C -->|route = converse| CV[converse]
    C -->|route = out_of_scope| O
    C -->|route = human_review| H[human_review<br/>mark pending]
    H --> RD{{review_decision<br/>interrupt: wait for reviewer}}

    R -->|documents found| G[generate]
    R -->|no documents, retry_count < MAX_RETRIES| RQ
    R -->|no documents, retry limit reached| H
    G --> E[evaluate]
    E -->|passed| F[finalize]
    E -->|failed, retry_count < MAX_RETRIES| RQ[refine_query]
    RQ -->|retry_count + 1| R
    E -->|failed, retry limit reached| H
    E -->|passed, a cited source needs confirmation| H

    RD -->|approve / edit / reject| F
    RD -->|clarify| AC{{await_clarification<br/>interrupt: wait for applicant}}
    AC -->|reply added to the question| C

    CV --> F
    O --> F
    F --> END([GraphResult to UI])
```

**Loops:** `retrieve → generate → evaluate → refine_query → retrieve`, and the shorter `retrieve → refine_query → retrieve` when nothing is found (both bounded by `MAX_RETRIES`), and `review_decision → await_clarification → classify` after a `clarify` decision (bounded because each pass needs a new reviewer decision and a new applicant reply).

**Interrupt points:** `human_review` only marks the run pending, so that state is saved by the checkpointer. The next node, `review_decision`, calls LangGraph's `interrupt()`; the graph resumes with `Command(resume=ReviewDecision)`. After a `clarify` decision, `await_clarification` calls `interrupt()` again and resumes with the applicant's reply as a string (D15, D16).

## 3. Nodes

| Node | Reads | Writes | Calls the model? |
|---|---|---|---|
| `validate_input` | `question` | `status = invalid_input` on failure | No |
| `classify` | `question` | `intent`, `complexity`, `data_source`, `route`, `doc_hints`, `search_query` | Yes (structured output) |
| `retrieve` | `question`, `search_query`, `user_role`, `doc_hints` | `documents` (without Aswan branch chunks unless the question names Aswan, and without the score table for a certificate the question rules out); when empty, also a failed `evaluation` with reason "No documents found for the search query" | Embeddings only |
| `generate` | `question`, `documents` | `draft_answer`, `sources`, `warnings` | Yes |
| `evaluate` | `question`, `documents`, `draft_answer` | `evaluation` | Yes (structured output) |
| `refine_query` | `question`, `search_query`, `evaluation.reason` | `search_query`, `retry_count + 1`, `refined_queries` | Yes |
| `human_review` | `review`, `draft_answer`, `evaluation` | `review` (pending, reason, allowed actions), `status = awaiting_review` | No |
| `review_decision` | `review`, `draft_answer`, the reviewer's `ReviewDecision` | `review` (status, decision), `status`, `final_answer` | No (pauses) |
| `await_clarification` | `question`, `final_answer` (the reviewer's question), the applicant's reply | `question` (reply appended); resets the answer, retrieval, evaluation, retry and review fields | No (pauses) |
| `converse` | `question` | `final_answer` | Yes |
| `out_of_scope_reply` | `question` or the validation result | `final_answer` | No (fixed text) |
| `finalize` | everything | `final_answer`, `status` | No |

Every node also appends one `Step` (node name, short summary, duration) to `history`. The UI shows it as the route trace, and Task 14 reads latency from it.

## 4. Conditional edges

| After | Function | Rule |
|---|---|---|
| `validate_input` | `after_validation` | `status == invalid_input` → `out_of_scope_reply`; else `classify` |
| `classify` | `route_question` | Follows `route`: `retrieve`, `converse`, `out_of_scope`, `human_review` |
| `retrieve` | `after_retrieval` | Documents found → `generate`. None found → the same retry rule as a failed evaluation: `refine_query` while `retry_count < MAX_RETRIES`, otherwise `human_review` (reason `insufficient_evidence`) |
| `evaluate` | `after_evaluation` | Passed and no "needs confirmation" source → `finalize`. Passed but a **cited** source (in `sources`) has `needs_confirmation` → `human_review` (reason `needs_confirmation`). Failed and `retry_count < MAX_RETRIES` → `refine_query`. Failed at the limit → `human_review` (reason `insufficient_evidence`) |
| `review_decision` | `after_review` | `clarify` → `await_clarification` → `classify`; any other action → `finalize` |

With the default `MAX_RETRIES = 2`, a question gets at most **3 retrievals** (the first try and two refinements).

## 5. Routing rubric

The classifier decides three things, as the course spec asks (intent, complexity, required data source), and the route follows from them.

| Intent | Example | Data source | Route |
|---|---|---|---|
| `admissions` | "How much is Computer Science per semester?" | `knowledge_base` | `retrieve` |
| `conversation` | "Hi, what can you help me with?" | `none` | `converse` |
| `out_of_scope` | "Write my physics homework." | `none` | `out_of_scope` |
| `escalation` | "I missed the deadline, can you make an exception?" | `human` | `human_review` |

| Complexity | Meaning | Example |
|---|---|---|
| `simple` | One fact from one section | "What is the application fee?" → `tuition_fees` |
| `multi_step` | Several facts or documents | "I got 75% in Thanaweya Amma. How much is Engineering?" → `fee_categories` (75% is category B) then `tuition_fees` (6260 USD for Egypt/Sudan) |

For `multi_step` questions the classifier fills `doc_hints` with the documents it expects, and retrieval searches each of them so one document cannot crowd out the other in the top-k results.

**Escalation cases come from policy, not retrieval.** `escalation.md` is `audience: internal`, so applicants can never retrieve it. Its list of cases is written into the classify prompt and the escalation rules instead (see D7 in the decision log).

## 6. Graph state

```mermaid
classDiagram
    class GraphState {
        question: str
        user_role: UserRole
        intent: Intent
        complexity: Complexity
        data_source: DataSource
        route: Route
        doc_hints: list~str~
        search_query: str
        documents: list~RetrievedChunk~
        draft_answer: str
        final_answer: str
        sources: list~SourceRef~
        warnings: list~str~
        evaluation: Evaluation
        retry_count: int
        refined_queries: list~str~ (append)
        review: ReviewState
        status: WorkflowStatus
        error: str
        history: list~Step~ (append)
    }
    class RetrievedChunk {
        text: str
        metadata: ChunkMetadata
        score: float
    }
    class Evaluation {
        score: float
        retrieval_relevant: bool
        grounded: bool
        passed: bool
        reason: str
    }
    class ReviewState {
        status: ReviewStatus
        reason: EscalationReason
        allowed_actions: list~ReviewAction~
        decision: ReviewDecision
    }
    class Step {
        node: Node
        summary: str
        duration_ms: float
    }
    GraphState --> RetrievedChunk
    GraphState --> Evaluation
    GraphState --> ReviewState
    GraphState --> Step
```

Rules:

- `question` is never overwritten. `refine_query` changes only `search_query`, so the answer and the evaluation always judge against what the applicant actually asked.
- `documents` holds only the latest retrieval. Earlier queries are kept in `refined_queries`.
- `refined_queries` and `history` are append-only (LangGraph `operator.add` reducer).
- `retry_count` counts refinements, starts at 0, and is the only thing the retry edge reads to stop the loop.

## 7. Shared names

All values are in `src/schemas.py`.

| Enum | Values |
|---|---|
| `Intent` | `admissions`, `conversation`, `out_of_scope`, `escalation` |
| `Complexity` | `simple`, `multi_step` |
| `DataSource` | `knowledge_base`, `none`, `human` |
| `Route` | `retrieve`, `converse`, `out_of_scope`, `human_review` |
| `WorkflowStatus` | `running`, `answered`, `awaiting_review`, `awaiting_applicant`, `resolved_by_reviewer`, `declined`, `invalid_input`, `error` |
| `ReviewStatus` | `not_required`, `pending`, `approved`, `edited`, `rejected`, `clarification_requested` |
| `ReviewAction` | `approve`, `edit`, `reject`, `clarify` |
| `EscalationReason` | `complaint`, `exception_request`, `individual_eligibility`, `staff_referral`, `insufficient_evidence`, `needs_confirmation` |
| `UserRole` | `applicant`, `reviewer` |

## 8. Document and chunk format

Ingestion (Task 5) turns each knowledge-base file into LangChain `Document`s; chunking (Task 6) splits them. Every chunk carries `ChunkMetadata`:

| Field | Comes from | Example |
|---|---|---|
| `chunk_id` | `doc_id` + index | `tuition_fees:3` |
| `chunk_index` | position in the document | `3` |
| `doc_id`, `title`, `version`, `source_type`, `audience`, `language` | front matter | `tuition_fees`, `2026-2027`, `translation`, `customer`, `en` |
| `sources` | front matter list, joined with ", " | `fee_brochure_2026_2027` |
| `section` | Markdown heading path | `Tuition Fees 2026-2027 > Other fees` |
| `source_pages` | the section's `Source:` line; if it has none, the nearest one above it | `Fee brochure, pages 4 and 5` |
| `file_name` | file | `tuition_fees.md` |
| `needs_confirmation` | the section says "needs confirmation" or "confirm ... with", or is headed "Outdated ..." | `true` |

Rules for ingestion and chunking:

- Skip files whose names start with `_` (team notes).
- A file with missing or invalid front matter is an error, not a silent skip.
- Chroma metadata must be scalar (string, number, boolean), so lists are joined into one string.
- Split by `##` section first. Keep a section whole when it fits `CHUNK_SIZE`. Two sections are longer than 1000 characters today: *Bachelor tuition per semester* (`tuition_fees.md`) and *Dual degree programs and fees per semester* (`international_programs.md`). Split them between table rows or list items, and repeat the heading and the table header in every piece so no fee row loses its column names.
- Some sections have no `Source:` line of their own (the three tables in `fee_categories.md` and both sections of `escalation.md`); they inherit the nearest one above, as the table says.

## 9. Graph input and output (API)

`src/graph/workflow.py` exposes these functions to the API layer:

```python
run(GraphInput) -> GraphResult                                         # applicant asks
run_stream(GraphInput) -> Iterator[dict]                               # the same, yielding each Step, then the result (D20)
resume(thread_id: str, decision: ReviewDecision) -> GraphResult        # reviewer acts
answer_clarification(thread_id: str, reply: str) -> GraphResult        # applicant replies to "clarify"
get_result(thread_id: str, viewer_role: UserRole) -> GraphResult      # read a thread, e.g. for a review list
```

All four must use the same compiled graph, because the in-memory checkpointer lives inside it; by default they share `get_graph()`. They raise `ReviewError` (and leave a paused run paused) when the thread is not waiting for that step, the decision is refused, or a `thread_id` is reused. Only a reviewer gets `draft_answer`, the reviewer's `note`, and the evaluation reason of a draft that was not sent.

**`GraphInput`:** `question`, `thread_id` (a new one for every question, D16), `user_role`.

**`GraphResult`:**

| Field | UI uses it for |
|---|---|
| `question` | The question as asked, including any clarification reply; the reviewer panel shows it |
| `language` | `en` or `ar`: the language of the question and its answer; the chat labels and reads the reply in it (D19) |
| `status` | The status badge, and whether to show the review panel |
| `intent`, `complexity`, `route` | "Routing decision" panel |
| `answer` | The answer shown to the applicant (empty while waiting for review) |
| `draft_answer` | Shown to reviewers only |
| `sources` | Citation list: document title, section, source pages, version, needs-confirmation flag |
| `warnings` | Notices such as "This deadline has passed" or "Needs confirmation" |
| `evaluation` | Score, grounded/relevant flags and the reason |
| `retry_count`, `refined_queries` | "Self-correction" panel |
| `review` | Review status, reason, and the buttons in `allowed_actions` |
| `history` | Step-by-step route trace with timings |
| `error` | A readable error message; never hidden |

**`ReviewDecision`** (sent to `resume`): `action`, `reviewer_role`, and `edited_answer` (for `edit`) or `clarification_question` (for `clarify`). The review node refuses a decision whose `reviewer_role` is not `reviewer`.

### HTTP API (Task 13)

The React app cannot call Python, so `src/api/app.py` wraps the four functions (D17). Run it with `uvicorn src.api.app:app --port 8000`; FastAPI serves interactive documentation at `/docs`. Tests: `tests/test_api.py`.

| Endpoint | Calls | Access |
|---|---|---|
| `GET /api/providers` | The models this server offers: `default`, `available`, `models` | Applicant |
| `POST /api/questions` with `question` and an optional `provider` (`ollama` or `gemini`) | `run()` | Applicant |
| `POST /api/questions/stream`, same body | `run_stream()`: one JSON object per line, `{"type": "step", "step": ...}` as each node finishes, then `{"type": "result", "result": ...}` (or `{"type": "error", "message": ...}` if the server fails part-way) (D20) | Applicant |
| `POST /api/warmup` | Loads the Ollama models and Whisper in the background; returns `{"started": bool}` (D20) | Applicant |
| `GET /api/voice` | What voice the server offers: `{"transcribe": bool, "voices": ["ar", "en"]}` | Applicant |
| `POST /api/voice/transcribe?hint=ar&partial=false`, body a 16 kHz mono WAV (at most 4 MB) | Whisper: `{"text", "language"}`; `413` too long, `503` not installed. Not stored or logged | Applicant |
| `POST /api/voice/speak` with `text` and `language` (`ar` or `en`) | Piper: a WAV of the text read aloud; `503` when that voice is not installed | Applicant |
| `GET /api/questions/{thread_id}` | `get_result(..., "applicant")` | Applicant |
| `POST /api/questions/{thread_id}/clarification` with `reply` | `answer_clarification()` | Applicant |
| `GET /api/reviews` | `get_result(..., "reviewer")` for each waiting thread | Reviewer |
| `POST /api/reviews/{thread_id}/decision` with `action`, an optional `note`, and, if needed, `edited_answer` or `clarification_question` | `resume()` | Reviewer |
| `POST /api/auth/register`, `POST /api/auth/login` with `username` and `password`; `POST /api/auth/logout` | Account store (D18) | Applicant |
| `GET /api/auth/me` | Who is signed in (`username`, or `null` for a guest) | Applicant |
| `GET /api/history`, `DELETE /api/history` | The signed-in applicant's saved chat | Signed-in applicant |

Every successful call returns a `GraphResult` (a list of them for `GET /api/reviews`) plus a `provider` field naming the model that answered. A run that ends in `invalid_input` or `error` is still a `200` response; its `status` and `error` say what happened.

**Model choice.** The chat can send each new question to the local model (`ollama`) or to Gemini. The server keeps one compiled graph per provider and remembers which one each thread used, because a paused run lives in its graph's checkpointer: a review decision or clarification reply always continues on the provider that started the thread. Gemini is offered only when `GOOGLE_API_KEY` is set (otherwise `400`). It sends the question and retrieved text to Google; the UI does not warn the applicant about this. Without a `provider`, the server's `LLM_PROVIDER` is used.

| HTTP status | When |
|---|---|
| `400` | `provider` is `gemini` but the server has no `GOOGLE_API_KEY` |
| `401` | Reviewer endpoint with a missing or wrong `X-Reviewer-Key` |
| `403` | Reviewer endpoint while `REVIEWER_API_KEY` is empty |
| `401` | `/api/history` without a login, or a wrong username or password |
| `409` | Registering a username that is taken |
| `429` | Logging in after 5 wrong passwords in a row (locked for a minute) |
| `404` | Reading or replying to an unknown thread, for example after a restart |
| `409` | A `ReviewError`: the thread is not waiting for this step, the decision is not allowed, or the reply is refused. `detail` holds the readable reason; the run stays paused |
| `422` | The body does not fit the endpoint, for example an unknown `action` |

Rules:

- The server creates each `thread_id` as a random UUID and sets the role itself. It never accepts `user_role` or `reviewer_role` from the browser; such fields in a request body are ignored.
- Browsers may call the API only from the origins in `API_ALLOWED_ORIGINS` (CORS); `*` is refused at startup. CORS does not stop programs other than browsers, which is why reviewer endpoints also need the key.
- An applicant reads a result by its `thread_id`. The id is a random UUID that only the asker receives, so it works as a hard-to-guess link, not as a login.
- Reviewer endpoints require the key in `REVIEWER_API_KEY` (server `.env`), sent in the `X-Reviewer-Key` header. If the variable is empty, they refuse every request. The reviewer types the key into the UI; it is never built into the frontend.
- A `ReviewError` returns a readable error and leaves a paused run paused.
- The list of waiting threads is kept in server memory, so it is lost on restart, like the paused runs (D10).

### Example: multi-step question that passes

```json
{
  "status": "answered",
  "intent": "admissions",
  "complexity": "multi_step",
  "route": "retrieve",
  "answer": "With 75% you are in category B for Engineering. The 2026-2027 tuition for Egyptian and Sudanese students in category B is 6260 USD per semester ...",
  "sources": [
    {"doc_id": "fee_categories", "section": "Egyptian secondary, Nile, STEM and Azhar certificates (all branches except Alamein)", "source_pages": "Fee brochure, page 6", "version": "2026-2027", "needs_confirmation": false},
    {"doc_id": "tuition_fees", "section": "Bachelor tuition per semester", "source_pages": "Fee brochure, page 3", "version": "2026-2027", "needs_confirmation": false}
  ],
  "retry_count": 0,
  "review": {"status": "not_required", "reason": null, "allowed_actions": [], "decision": null}
}
```

This shows the expected shape only; it is not a real system output.

## 10. Human review

| Trigger | Reason | Where it happens |
|---|---|---|
| Complaint, exception request, one person's eligibility | `complaint`, `exception_request`, `individual_eligibility` | `classify` |
| A case listed in `escalation.md` (for example discount calculation, transfer equivalency) | `staff_referral` | `classify` |
| Retry limit reached without a passing answer, or with no documents found | `insufficient_evidence` | `retrieve` or `evaluate` edge |
| Passing answer that cites a "needs confirmation" source, or takes a percentage or fee from one without citing it (D13) | `needs_confirmation` | `evaluate` edge |

Reviewer actions:

| Action | Needs a draft? | Result |
|---|---|---|
| `approve` | Yes | The draft is delivered; status `resolved_by_reviewer` |
| `edit` | No | The reviewer's text is delivered; status `resolved_by_reviewer` |
| `reject` | No | A fixed message pointing to 19838 and www.aast.edu; status `declined` |
| `clarify` | No | The reviewer's question goes to the applicant; status `awaiting_applicant`. Their reply is checked like a new question, added to `question`, and the run starts again from `classify` on the same thread |

For escalations decided in `classify` there is no draft, so `allowed_actions` excludes `approve`.

Every decision is checked before the graph resumes: the role must be `reviewer`, the action must be in `allowed_actions`, `edit` needs `edited_answer` and `clarify` needs `clarification_question`. A refused decision raises `ReviewError` and the run stays paused. There is one reviewer role; any reviewer may take any action.

Development uses LangGraph's in-memory checkpointer. A paused review is lost when the app restarts; a SQLite checkpointer can replace it later without changing the nodes.

## 11. Security and access control

- **Input validation** (`validate_input`): reject empty input and input longer than `MAX_QUERY_CHARS`.
- **Prompt injection:** retrieved text goes into prompts inside clearly marked data blocks, and the prompts say that text inside them is not an instruction. Applicant text is never placed in the system prompt.
- **Access control:** `retrieve` filters on `ALLOWED_AUDIENCES[user_role]`, so an applicant can never receive `audience: internal` chunks. The review node accepts decisions only from the `reviewer` role.
- **API:** the server sets the role, reviewer endpoints require the reviewer key, and only the React app's own origin is allowed to call the API from a browser (CORS).
- **Logs:** log node names, routes and timings; mask personal data (phone numbers, national ID numbers, emails) before writing a question to a log.

## 12. Evaluation test cases

`data/sample_queries.json` (Task 8) and the Task 14 test set use `EvalCase`:

| Field | Meaning |
|---|---|
| `id` | e.g. `fee-007` |
| `question` | Synthetic question; no real applicant data |
| `expected_intent`, `expected_route`, `expected_complexity` | For route accuracy |
| `expected_doc_ids` | For retrieval relevance; `[]` when no retrieval is expected |
| `expected_facts` | Facts the answer must contain, for faithfulness checks |
| `should_escalate`, `escalation_reason` | For HITL behaviour |
| `split` | `dev` (used while tuning) or `held_out` (kept unseen until the final run) |
| `notes` | Anything a reviewer should know |

## 13. Resolved questions

| Question | Decision |
|---|---|
| One evaluator call, or grade documents before generating? | One evaluator, plus a free code check that skips generation when retrieval finds nothing ([D12](DECISIONS.md#d12-skip-generation-when-retrieval-returns-nothing)) |
| Answers built on a "needs confirmation" source: review or warning only? | Review, but only when a **cited** source needs confirmation ([D13](DECISIONS.md#d13-answers-citing-a-needs-confirmation-source-go-to-human-review)) |
| Follow-up questions ("and in Cairo?") now or later? | Later, as a Level 2 idea; each question is answered on its own ([D14](DECISIONS.md#d14-no-follow-up-questions-in-the-core-version)) |
