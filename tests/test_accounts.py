"""Tests for applicant accounts and saved chat history (src/api/accounts.py, D18).

They use the TEST STAND-INS from test_graph.py and a throwaway SQLite file per
test, so they check accounts, sessions and saving, not answer quality.
"""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from src.api import accounts as accounts_module
from src.api.accounts import AccountError, AccountStore, hash_password, verify_password
from src.api.app import SESSION_COOKIE, create_app
from src.graph.workflow import build_graph
from tests.test_api import API_SETTINGS, REVIEWER
from tests.test_graph import ADMISSIONS, ScriptedLLM, chunk, fake_retriever
from tests.test_human_loop import ESCALATION

PASSWORD = "correct horse battery"


@pytest.fixture
def store(tmp_path) -> AccountStore:
    return AccountStore(tmp_path / "accounts.sqlite3")


def make_client(store: AccountStore, llm=None, retriever=None) -> TestClient:
    graph = build_graph(
        llm=llm or ScriptedLLM(ADMISSIONS), retriever=retriever or fake_retriever([chunk()]), settings=API_SETTINGS
    )
    return TestClient(create_app(settings=API_SETTINGS, graph=graph, accounts=store))


def register(client: TestClient, username: str = "amira") -> None:
    response = client.post("/api/auth/register", json={"username": username, "password": PASSWORD})
    assert response.status_code == 200, response.text


# --- Passwords and the store -------------------------------------------------------


def test_password_is_hashed_with_a_salt() -> None:
    first, second = hash_password(PASSWORD), hash_password(PASSWORD)
    assert PASSWORD not in first and first != second and first.startswith("scrypt$")
    assert verify_password(PASSWORD, first) and not verify_password("wrong password", first)
    assert not verify_password(PASSWORD, "not-a-hash")


def test_database_holds_no_plain_password_or_token(store: AccountStore) -> None:
    user_id = store.register("amira", PASSWORD)
    token = store.create_session(user_id)
    with sqlite3.connect(store.path) as db:
        dump = "\n".join(db.iterdump())
    assert PASSWORD not in dump and token not in dump


@pytest.mark.parametrize(
    ("username", "password", "message"),
    [("ab", PASSWORD, "Usernames"), ("has space", PASSWORD, "Usernames"), ("amira", "short", "Passwords")],
)
def test_register_checks_username_and_password(store: AccountStore, username, password, message) -> None:
    with pytest.raises(AccountError, match=message):
        store.register(username, password)


def test_usernames_are_unique_ignoring_case(store: AccountStore) -> None:
    store.register("Amira", PASSWORD)
    with pytest.raises(AccountError) as error:
        store.register("amira", PASSWORD)
    assert error.value.status == 409
    assert store.authenticate("AMIRA", PASSWORD)[1] == "Amira"


def test_repeated_wrong_passwords_lock_the_username(store: AccountStore, monkeypatch) -> None:
    store.register("amira", PASSWORD)
    for _ in range(accounts_module.MAX_FAILURES):
        with pytest.raises(AccountError) as error:
            store.authenticate("amira", "wrong password")
        assert error.value.status == 401
    with pytest.raises(AccountError) as error:
        store.authenticate("amira", PASSWORD)  # even the right password waits
    assert error.value.status == 429

    later = accounts_module.time.monotonic() + accounts_module.LOCK_SECONDS + 1
    monkeypatch.setattr(accounts_module.time, "monotonic", lambda: later)
    assert store.authenticate("amira", PASSWORD)[1] == "amira"


# --- Sessions through the API --------------------------------------------------------


def test_register_signs_in_with_an_httponly_cookie(store: AccountStore) -> None:
    client = make_client(store)
    response = client.post("/api/auth/register", json={"username": "amira", "password": PASSWORD})

    cookie = response.headers["set-cookie"]
    assert SESSION_COOKIE in cookie and "HttpOnly" in cookie and "samesite=lax" in cookie.lower()
    assert client.get("/api/auth/me").json() == {"username": "amira"}


def test_login_logout_and_wrong_password(store: AccountStore) -> None:
    store.register("amira", PASSWORD)
    client = make_client(store)
    assert client.get("/api/auth/me").json() == {"username": None}

    wrong = client.post("/api/auth/login", json={"username": "amira", "password": "nope nope"})
    assert wrong.status_code == 401
    assert client.post("/api/auth/login", json={"username": "amira", "password": PASSWORD}).status_code == 200
    assert client.get("/api/auth/me").json() == {"username": "amira"}

    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").json() == {"username": None}
    assert client.get("/api/history").status_code == 401


def test_a_stolen_cookie_stops_working_after_logout(store: AccountStore) -> None:
    client = make_client(store)
    register(client)
    token = client.cookies.get(SESSION_COOKIE)
    client.post("/api/auth/logout")
    assert store.user_for_token(token) is None


# --- Saved history ---------------------------------------------------------------------


def test_guest_questions_are_not_saved(store: AccountStore) -> None:
    client = make_client(store)
    client.post("/api/questions", json={"question": "How much is Law?"})
    with sqlite3.connect(store.path) as db:
        assert db.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 0


def test_signed_in_question_and_reply_are_saved(store: AccountStore) -> None:
    client = make_client(store)
    register(client)
    asked = client.post("/api/questions", json={"question": "How much is Law?"}).json()

    history = client.get("/api/history").json()
    assert [(item["role"], item["text"]) for item in history] == [("user", "How much is Law?"), ("assistant", None)]
    assert history[1]["result"]["thread_id"] == asked["thread_id"] and "5005" in history[1]["result"]["answer"]


def test_saved_reply_follows_the_staff_decision_without_the_draft(store: AccountStore) -> None:
    client = make_client(store, retriever=fake_retriever([chunk(needs_confirmation=True)]))
    register(client)
    asked = client.post("/api/questions", json={"question": "How much is Law?"}).json()
    assert asked["status"] == "awaiting_review"

    edited = "Law is 5005 USD per semester; staff checked it."
    client.post(f"/api/reviews/{asked['thread_id']}/decision", headers=REVIEWER,
                json={"action": "edit", "edited_answer": edited})

    saved = client.get("/api/history").json()[-1]["result"]
    assert saved["status"] == "resolved_by_reviewer" and saved["answer"] == edited
    assert saved["draft_answer"] == ""  # the reviewer's draft is never saved for the applicant


def test_clarification_reply_is_saved_with_the_staff_question(store: AccountStore) -> None:
    from tests.test_human_loop import ClassifySequenceLLM

    client = make_client(store, llm=ClassifySequenceLLM(ESCALATION, ADMISSIONS))
    register(client)
    thread_id = client.post("/api/questions", json={"question": "Can I still pay?"}).json()["thread_id"]
    client.post(f"/api/reviews/{thread_id}/decision", headers=REVIEWER,
                json={"action": "clarify", "clarification_question": "Which program?"})
    client.post(f"/api/questions/{thread_id}/clarification", json={"reply": "Law"})

    history = client.get("/api/history").json()
    assert [item["role"] for item in history] == ["user", "assistant", "user", "assistant"]
    assert history[1]["result"]["status"] == "awaiting_applicant"
    assert history[2]["text"] == "Law" and history[2]["reply_to"] == "Which program?"
    assert history[3]["result"]["status"] == "answered"


def test_users_see_only_their_own_history_and_can_delete_it(store: AccountStore) -> None:
    amira, omar = make_client(store), make_client(store)
    register(amira, "amira")
    register(omar, "omar")
    amira.post("/api/questions", json={"question": "How much is Law?"})

    assert omar.get("/api/history").json() == []
    assert amira.delete("/api/history").json() == {"deleted": 2}
    assert amira.get("/api/history").json() == []


def test_a_run_lost_in_a_restart_is_marked_expired(store: AccountStore) -> None:
    client = make_client(store, llm=ScriptedLLM(ESCALATION))
    register(client)
    client.post("/api/questions", json={"question": "I missed the deadline. Can you make an exception?"})

    restarted = make_client(store, llm=ScriptedLLM(ESCALATION))  # same database, new in-memory graph
    restarted.cookies.update(client.cookies)
    saved = restarted.get("/api/history").json()[-1]
    assert saved["result"]["status"] == "awaiting_review" and saved["expired"] is True
