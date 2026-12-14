# Security and Privacy Checklist

Use this list when building and reviewing later tasks. It turns the rules under "Mandatory Security and Applicant Privacy" in [PROJECT_INSTRUCTIONS.md](../instructions/PROJECT_INSTRUCTIONS.md) into checks. Tick an item only when code and a test exist for it. The task numbers refer to [TEAM_TASK_DIVISION.md](../planning/TEAM_TASK_DIVISION.md).

## Input limits (Tasks 8 and 13)

- [ ] Empty or whitespace-only questions are rejected before any model call.
- [ ] Questions longer than `MAX_QUERY_CHARS` are rejected before any model call.
- [ ] Rejected input gets a clear message, not a stack trace.

## Prompt injection (Tasks 9, 10 and 11)

- [ ] Applicant text is never placed in the system prompt.
- [ ] Retrieved text goes into prompts inside a marked data block, and the prompt says that text in the block is not an instruction.
- [ ] Refined search queries are treated as untrusted input too.
- [ ] Model output used for routing or evaluation is validated against the allowed values.
- [ ] Tests include an injection attempt in a question and one in a document.

## Role-based access (Tasks 7, 8 and 12)

- [ ] Retrieval filters on `audience`: applicants receive only `customer` documents.
- [ ] The filter is applied inside the retrieval query, not only in the UI.
- [ ] A document with a missing or unknown `audience` is rejected at ingestion, never treated as public.
- [x] Only the reviewer role can approve, edit, reject or ask for clarification. (`check_decision`, `tests/test_human_loop.py`)
- [x] Draft answers are shown to reviewers only. (`to_result` in `src/graph/workflow.py`; the UI must use `get_result(..., "reviewer")` for reviewers)
- [x] The API sets the role itself; a `user_role` or `reviewer_role` sent by the browser has no effect. (`src/api/app.py`, `tests/test_api.py`)
- [x] Reviewer endpoints refuse a missing or wrong reviewer key, and refuse everything when no key is configured. The key is not in the frontend code or in the repository. (`tests/test_api.py`; the React app only sends the key the reviewer types and keeps it in memory, `app/src/api.ts`; `.env` is git-ignored)
- [x] The API allows browser requests only from the React app's origin (CORS). (`API_ALLOWED_ORIGINS`, `tests/test_api.py`)
- [x] Applicant accounts (D18, proposed) store a salted scrypt hash, never the password; the session is an HttpOnly, SameSite=Lax cookie whose token is stored only as a hash; 5 wrong passwords lock the username for a minute; logout ends the session on the server. (`src/api/accounts.py`, `tests/test_accounts.py`)
- [x] An applicant can read and delete only their own saved chat, and saved replies never contain a reviewer's draft. (`tests/test_accounts.py`)
- [ ] Saved chats (`data/accounts.sqlite3`) contain what applicants typed: kept out of the repository (`.gitignore`), and to be described in the report's privacy section.

## Log masking (Tasks 11 and 13)

- [ ] Phone numbers, national ID numbers and email addresses are masked before a question is logged.
- [ ] Error reports contain no applicant text unless it has been masked.
- [ ] Secrets and environment values are never printed or logged.

## Data (all tasks)

- [ ] Test questions are written by the team; no real applicant or student data is used.
- [ ] Only the information needed to answer is collected and stored.
- [ ] Files starting with `_` are never indexed.

## Secrets and repository (every pull request)

- [ ] `.env` is not committed; `.env.example` holds placeholders and non-secret defaults only.
- [ ] No API keys, tokens or passwords appear in code, logs, screenshots or documents.
- [ ] The vector store and other generated files are not committed.
