"""Tests for the HTTP API in src/api/app.py (Task 13).

They use the TEST STAND-INS from test_graph.py (a scripted model and retriever),
so they check the endpoints, roles, reviewer key and CORS, not answer quality.
"""

import tempfile
import uuid
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api.accounts import AccountStore
from src.api.app import create_app
from src.config import Settings
from src.graph.workflow import build_graph
from tests.test_graph import ADMISSIONS, SETTINGS, ScriptedLLM, chunk, fake_retriever
from tests.test_human_loop import ESCALATION, ClassifySequenceLLM

KEY = "test-reviewer-key"
REVIEWER = {"X-Reviewer-Key": KEY}
ORIGIN = "http://localhost:5173"
API_SETTINGS = replace(SETTINGS, reviewer_api_key=KEY, api_allowed_origins=(ORIGIN,))


TEMP_DIR = Path(tempfile.mkdtemp(prefix="api-tests-"))


def temp_accounts() -> AccountStore:
    """A throwaway account database, so tests never touch data/accounts.sqlite3."""
    return AccountStore(TEMP_DIR / f"{uuid.uuid4()}.sqlite3")


def client_for(llm, retriever=None, settings: Settings = API_SETTINGS) -> TestClient:
    graph = build_graph(llm=llm, retriever=retriever or fake_retriever([chunk()]), settings=settings)
    return TestClient(create_app(settings=settings, graph=graph, accounts=temp_accounts()))


def ask(client: TestClient, question: str, **extra) -> dict:
    response = client.post("/api/questions", json={"question": question, **extra})
    assert response.status_code == 200, response.text
    return response.json()


# --- Applicant endpoints ---------------------------------------------------------


def test_question_gets_a_new_server_made_thread_and_an_answer() -> None:
    client = client_for(ScriptedLLM(ADMISSIONS))
    first = ask(client, "How much is Law per semester?")
    second = ask(client, "How much is Law per semester?")

    assert first["status"] == "answered" and first["route"] == "retrieve"
    assert "5005" in first["answer"] and first["sources"][0]["doc_id"] == "tuition_fees"
    assert uuid.UUID(first["thread_id"]) and first["thread_id"] != second["thread_id"]


def test_role_sent_by_the_browser_has_no_effect() -> None:
    retriever = fake_retriever([chunk(needs_confirmation=True)])
    client = client_for(ScriptedLLM(ADMISSIONS), retriever)
    result = ask(client, "How much is Law?", user_role="reviewer", reviewer_role="reviewer")

    assert [role for _, role, _ in retriever.calls] == ["applicant"]  # audience filter stays applicant
    assert result["status"] == "awaiting_review" and result["draft_answer"] == ""


def test_applicant_can_read_a_result_but_not_the_draft() -> None:
    client = client_for(ScriptedLLM(ADMISSIONS), fake_retriever([chunk(needs_confirmation=True)]))
    thread_id = ask(client, "How much is Law?")["thread_id"]

    response = client.get(f"/api/questions/{thread_id}")
    assert response.status_code == 200
    assert response.json()["status"] == "awaiting_review" and response.json()["draft_answer"] == ""


def test_unknown_thread_is_404() -> None:
    response = client_for(ScriptedLLM(ADMISSIONS)).get(f"/api/questions/{uuid.uuid4()}")
    assert response.status_code == 404


def test_reply_to_a_run_lost_in_a_restart_is_404() -> None:
    # 404, not 409: the chat then stops waiting and leaves reply mode.
    response = client_for(ScriptedLLM(ADMISSIONS)).post("/api/questions/lost/clarification", json={"reply": "Law"})
    assert response.status_code == 404
    assert "ask it again" in response.json()["detail"]


def test_invalid_question_returns_the_graph_status() -> None:
    client = client_for(ScriptedLLM(ADMISSIONS))
    result = ask(client, "   ")
    assert result["status"] == "invalid_input" and result["route"] is None


# --- Reviewer key ----------------------------------------------------------------


@pytest.mark.parametrize("headers", [{}, {"X-Reviewer-Key": "wrong"}, {"X-Reviewer-Key": ""}])
def test_reviewer_endpoints_refuse_a_missing_or_wrong_key(headers: dict) -> None:
    client = client_for(ScriptedLLM(ESCALATION))
    thread_id = ask(client, "I missed the deadline. Can you make an exception?")["thread_id"]

    assert client.get("/api/reviews", headers=headers).status_code == 401
    decision = client.post(f"/api/reviews/{thread_id}/decision", json={"action": "reject"}, headers=headers)
    assert decision.status_code == 401
    assert client.get(f"/api/questions/{thread_id}").json()["status"] == "awaiting_review"  # still paused


def test_reviewer_endpoints_refuse_everything_without_a_configured_key() -> None:
    client = client_for(ScriptedLLM(ESCALATION), settings=replace(API_SETTINGS, reviewer_api_key=""))
    assert client.get("/api/reviews", headers={"X-Reviewer-Key": ""}).status_code == 403
    assert client.get("/api/reviews", headers=REVIEWER).status_code == 403


# --- Review flow -----------------------------------------------------------------


def test_staff_notes_and_withheld_draft_details_never_reach_the_applicant() -> None:
    client = client_for(ScriptedLLM(ADMISSIONS), fake_retriever([chunk(needs_confirmation=True)]))
    thread_id = ask(client, "How much is Law?")["thread_id"]
    staff_only = client.get("/api/reviews", headers=REVIEWER).json()[0]["evaluation"]["reason"]

    def applicant_sees() -> dict:
        return client.get(f"/api/questions/{thread_id}").json()

    assert staff_only and applicant_sees()["evaluation"]["reason"] != staff_only
    decided = client.post(f"/api/reviews/{thread_id}/decision", headers=REVIEWER,
                          json={"action": "edit", "edited_answer": "Call 19838.", "note": "secret note"})
    assert decided.json()["review"]["decision"]["note"] == "secret note"  # staff still see it
    seen = applicant_sees()
    assert seen["answer"] == "Call 19838." and seen["review"]["decision"]["action"] == "edit"
    assert "secret note" not in str(seen) and seen["evaluation"]["reason"] != staff_only


def test_the_applicant_still_sees_why_a_sent_answer_passed() -> None:
    result = ask(client_for(ScriptedLLM(ADMISSIONS)), "How much is Law per semester?")
    assert result["status"] == "answered" and "staff only" not in result["evaluation"]["reason"]


def test_reviewer_sees_waiting_runs_with_draft_and_approves() -> None:
    client = client_for(ScriptedLLM(ADMISSIONS), fake_retriever([chunk(needs_confirmation=True)]))
    thread_id = ask(client, "How much is Law?")["thread_id"]

    waiting = client.get("/api/reviews", headers=REVIEWER).json()
    assert [r["thread_id"] for r in waiting] == [thread_id]
    assert waiting[0]["question"] == "How much is Law?"
    assert "5005" in waiting[0]["draft_answer"] and waiting[0]["review"]["reason"] == "needs_confirmation"

    response = client.post(f"/api/reviews/{thread_id}/decision", json={"action": "approve"}, headers=REVIEWER)
    assert response.status_code == 200
    assert response.json()["status"] == "resolved_by_reviewer" and "5005" in response.json()["answer"]
    assert client.get("/api/reviews", headers=REVIEWER).json() == []
    assert client.get(f"/api/questions/{thread_id}").json()["status"] == "resolved_by_reviewer"


def test_refused_decision_is_409_and_the_run_stays_paused() -> None:
    client = client_for(ScriptedLLM(ESCALATION))
    thread_id = ask(client, "I missed the deadline. Can you make an exception?")["thread_id"]

    # An escalation from classify has no draft, so "approve" is not allowed.
    response = client.post(f"/api/reviews/{thread_id}/decision", json={"action": "approve"}, headers=REVIEWER)
    assert response.status_code == 409 and "not allowed" in response.json()["detail"]
    no_text = client.post(f"/api/reviews/{thread_id}/decision", json={"action": "edit"}, headers=REVIEWER)
    assert no_text.status_code == 409
    assert [r["thread_id"] for r in client.get("/api/reviews", headers=REVIEWER).json()] == [thread_id]


def test_unknown_action_is_rejected_before_the_graph() -> None:
    client = client_for(ScriptedLLM(ESCALATION))
    thread_id = ask(client, "I missed the deadline. Can you make an exception?")["thread_id"]
    response = client.post(f"/api/reviews/{thread_id}/decision", json={"action": "delete"}, headers=REVIEWER)
    assert response.status_code == 422


def test_edit_and_reject_deliver_the_reviewer_outcome() -> None:
    client = client_for(ScriptedLLM(ESCALATION))
    edited = ask(client, "I missed the deadline. Can you make an exception?")["thread_id"]
    rejected = ask(client, "I missed the deadline. Can you make an exception?")["thread_id"]

    result = client.post(f"/api/reviews/{edited}/decision", headers=REVIEWER,
                         json={"action": "edit", "edited_answer": "Please call 19838.", "note": "late"}).json()
    assert result["status"] == "resolved_by_reviewer" and result["answer"] == "Please call 19838."
    assert result["review"]["decision"]["note"] == "late"
    assert result["review"]["decision"]["reviewer_role"] == "reviewer"

    result = client.post(f"/api/reviews/{rejected}/decision", json={"action": "reject"}, headers=REVIEWER).json()
    assert result["status"] == "declined" and "19838" in result["answer"]


def test_clarify_then_applicant_reply_restarts_the_run() -> None:
    client = client_for(ClassifySequenceLLM(ESCALATION, ADMISSIONS))
    thread_id = ask(client, "Can I still pay?")["thread_id"]

    asked = client.post(f"/api/reviews/{thread_id}/decision", headers=REVIEWER,
                        json={"action": "clarify", "clarification_question": "Which program?"}).json()
    assert asked["status"] == "awaiting_applicant" and asked["answer"] == "Which program?"
    assert client.get("/api/reviews", headers=REVIEWER).json() == []

    response = client.post(f"/api/questions/{thread_id}/clarification", json={"reply": "Law"})
    assert response.status_code == 200
    assert response.json()["status"] == "answered" and "5005" in response.json()["answer"]


def test_clarification_is_409_when_not_waiting_or_refused() -> None:
    client = client_for(ClassifySequenceLLM(ESCALATION, ADMISSIONS))
    thread_id = ask(client, "Can I still pay?")["thread_id"]
    not_waiting = client.post(f"/api/questions/{thread_id}/clarification", json={"reply": "Law"})
    assert not_waiting.status_code == 409

    client.post(f"/api/reviews/{thread_id}/decision", headers=REVIEWER,
                json={"action": "clarify", "clarification_question": "Which program?"})
    empty = client.post(f"/api/questions/{thread_id}/clarification", json={"reply": "   "})
    assert empty.status_code == 409
    assert client.get(f"/api/questions/{thread_id}").json()["status"] == "awaiting_applicant"


# --- Model choice ----------------------------------------------------------------


def test_providers_offer_gemini_only_with_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    client = client_for(ScriptedLLM(ADMISSIONS))
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    assert client.get("/api/providers").json()["available"] == ["ollama"]
    refused = client.post("/api/questions", json={"question": "How much is Law?", "provider": "gemini"})
    assert refused.status_code == 400

    monkeypatch.setenv("GOOGLE_API_KEY", "test-only")
    assert client.get("/api/providers").json()["available"] == ["ollama", "gemini"]


def test_unknown_provider_is_rejected() -> None:
    response = client_for(ScriptedLLM(ADMISSIONS)).post(
        "/api/questions", json={"question": "How much is Law?", "provider": "gpt"}
    )
    assert response.status_code == 422


def test_each_thread_stays_on_the_provider_that_started_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "test-only")
    graphs = {
        name: build_graph(llm=ScriptedLLM(ESCALATION), retriever=fake_retriever([chunk()]), settings=API_SETTINGS)
        for name in ("ollama", "gemini")
    }
    client = TestClient(create_app(settings=API_SETTINGS, graphs=graphs, accounts=temp_accounts()))

    result = ask(client, "I missed the deadline. Can you make an exception?", provider="gemini")
    assert result["provider"] == "gemini"
    saved = {"configurable": {"thread_id": result["thread_id"]}}
    assert graphs["gemini"].get_state(saved).values and not graphs["ollama"].get_state(saved).values

    # The decision must reach the paused run in the gemini graph, not the default one.
    decided = client.post(f"/api/reviews/{result['thread_id']}/decision", json={"action": "reject"}, headers=REVIEWER)
    assert decided.status_code == 200 and decided.json()["status"] == "declined"
    assert decided.json()["provider"] == "gemini"
    assert client.get(f"/api/questions/{result['thread_id']}").json()["provider"] == "gemini"


# --- CORS and settings -------------------------------------------------------------


def preflight(client: TestClient, origin: str):
    return client.options("/api/questions", headers={
        "Origin": origin, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "Content-Type",
    })


def test_cors_allows_only_the_configured_origin() -> None:
    client = client_for(ScriptedLLM(ADMISSIONS))
    allowed = preflight(client, ORIGIN)
    assert allowed.status_code == 200 and allowed.headers["access-control-allow-origin"] == ORIGIN

    refused = preflight(client, "https://evil.example")
    assert "access-control-allow-origin" not in refused.headers


def test_wildcard_origin_is_refused_and_the_key_is_not_printed() -> None:
    with pytest.raises(ValueError, match="origins"):
        replace(API_SETTINGS, api_allowed_origins=("*",))
    assert KEY not in repr(API_SETTINGS)
