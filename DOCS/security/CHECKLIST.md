# Security and Privacy Checklist

Use this list when building and reviewing later tasks. It turns the rules under "Mandatory Security and Applicant Privacy" in [PROJECT_INSTRUCTIONS.md](../instructions/PROJECT_INSTRUCTIONS.md) into checks. Tick an item only when code and a test exist for it. The task numbers refer to [TEAM_TASK_DIVISION.md](../planning/TEAM_TASK_DIVISION.md).

## Input limits (Tasks 8 and 13)

- [x] Empty or whitespace-only questions are rejected before any model call. (`check_question`, `tests/test_graph.py`, `tests/test_security.py`)
- [x] Questions longer than `MAX_QUERY_CHARS` are rejected before any model call. (same; the API also refuses bodies over 20,000 characters)
- [x] Rejected input gets a clear message, not a stack trace. (`tests/test_api.py`)

## Prompt injection (Tasks 9, 10 and 11)

- [x] Applicant text is never placed in the system prompt. (`tests/test_security.py`)
- [x] Retrieved text goes into prompts inside a marked data block, and the prompt says that text in the block is not an instruction. (`data_block` and `DATA_RULE` in `src/prompts/templates.py`; the text cannot close its own block, `tests/test_security.py`)
- [x] Refined search queries are treated as untrusted input too. (used only as search text, with the same role filter; never a prompt rule)
- [x] Model output used for routing or evaluation is validated against the allowed values. (`classify`, `evaluate`; `tests/test_graph.py`, `tests/test_failures.py`)
- [x] Tests include an injection attempt in a question and one in a document. (`tests/test_security.py`; on the real model, `scripts/check_security.py`)

## Role-based access (Tasks 7, 8 and 12)

- [x] Retrieval filters on `audience`: applicants receive only `customer` documents. (`tests/test_retrieval.py`, `scripts/check_security.py`)
- [x] The filter is applied inside the retrieval query, not only in the UI. (`retrieve` in `src/retrieval/store.py`)
- [x] A document with a missing or unknown `audience` is rejected at ingestion, never treated as public. (`tests/test_loader.py`)
- [x] Only the reviewer role can approve, edit, reject or ask for clarification. (`check_decision`, `tests/test_human_loop.py`)
- [x] Draft answers, staff notes and the evaluation reason of an unsent draft are shown to reviewers only. (`to_result` in `src/graph/workflow.py`; the UI must use `get_result(..., "reviewer")` for reviewers)
- [x] The API sets the role itself; a `user_role` or `reviewer_role` sent by the browser has no effect. (`src/api/app.py`, `tests/test_api.py`)
- [x] Reviewer endpoints refuse a missing or wrong reviewer key, and refuse everything when no key is configured. The key is not in the frontend code or in the repository. (`tests/test_api.py`; the React app only sends the key the reviewer types and keeps it in memory, `app/src/api.ts`; `.env` is git-ignored)
- [x] The API allows browser requests only from the React app's origin (CORS). (`API_ALLOWED_ORIGINS`, `tests/test_api.py`)
- [x] Applicant accounts (D18, proposed) store a salted scrypt hash, never the password; the session is an HttpOnly, SameSite=Lax cookie whose token is stored only as a hash; 5 wrong passwords lock the username for a minute; logout ends the session on the server. (`src/api/accounts.py`, `tests/test_accounts.py`)
- [x] An applicant can read and delete only their own saved chat, and saved replies never contain a reviewer's draft. (`tests/test_accounts.py`)
- [x] Saved chats (`data/accounts.sqlite3`) contain what applicants typed: kept out of the repository (`.gitignore`) and described in the privacy section of the [report](../reports/final_report.html).

## Log masking (Tasks 11 and 13)

- [x] Phone numbers, national ID numbers and email addresses are masked before a question is logged. (questions are not logged at all; error messages are masked)
- [x] Error reports contain no applicant text unless it has been masked. (`_invoke` in `src/graph/workflow.py`, `tests/test_security.py`)
- [x] Secrets and environment values are never printed or logged. (the reviewer key is left out of a printed `Settings`, `tests/test_api.py`)

## Data (all tasks)

- [x] Test questions are written by the team; no real applicant or student data is used. (`data/sample_queries.json`, `data/evaluation/`)
- [x] Only the information needed to answer is collected and stored. (guests: nothing on disk; accounts: username, password hash and their own chat)
- [x] Files starting with `_` are never indexed. (`tests/test_loader.py`)

## Secrets and repository (every pull request)

- [x] `.env` is not committed; `.env.example` holds placeholders and non-secret defaults only. (`tests/test_security.py`)
- [x] No API keys, tokens or passwords appear in code, logs, screenshots or documents. (code and documents: `tests/test_security.py`; screenshots looked at on 2026-12-15)
- [x] The vector store and other generated files are not committed. (`tests/test_security.py`)
