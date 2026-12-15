"""Tests for scripts/evaluate.py (Task 14) with the stand-in model and retriever.

These check the measuring code, not the system's quality: the numbers come
from scripted replies and must never be reported as results.
"""

import json

import pytest

from scripts import evaluate as ev
from src.graph.workflow import build_graph
from src.prompts import templates
from src.schemas import EvalCase
from tests.test_graph import ADMISSIONS, SETTINGS, ScriptedLLM, chunk, fake_retriever

ESCALATION = {"intent": "escalation", "complexity": "simple", "escalation_reason": "exception_request"}
WEAK = {"score": 0.2, "retrieval_relevant": False, "grounded": False, "reason": "not found"}


def case(i: int, route: str = "retrieve", docs=("tuition_fees",), facts=("5005",), escalate=False, reason=None,
         intent="admissions") -> dict:
    return {"id": f"t-{i}", "question": f"How much is Law per semester? ({i})", "expected_intent": intent,
            "expected_route": route, "expected_complexity": "simple", "expected_doc_ids": list(docs),
            "expected_facts": list(facts), "should_escalate": escalate, "escalation_reason": reason,
            "split": "dev", "notes": ""}


def run_eval(tmp_path, cases, classify=ADMISSIONS, evaluate=None):
    graph = build_graph(llm=ScriptedLLM(classify, evaluate), retriever=fake_retriever([chunk()]), settings=SETTINGS)
    folder = ev.evaluate(cases, graph, SETTINGS, "stand-in", "dev", tmp_path)
    return folder, ev.read_cases(folder / "cases.csv"), json.loads((folder / "summary.json").read_text())


def test_answered_case_scores_route_retrieval_and_facts(tmp_path) -> None:
    folder, rows, summary = run_eval(tmp_path, [case(1), case(2, facts=("5005", "9999"))])
    assert {p.name for p in folder.iterdir()} == {"run.json", "cases.csv", "summary.json", "summary.md"}
    assert rows[0]["route_ok"] == "True" and rows[0]["doc_hit"] == "True" and rows[0]["facts_found"] == "1.0"
    assert rows[1]["facts_found"] == "0.5" and json.loads(rows[1]["facts_missing"]) == ["9999"]
    assert summary["routing"]["route_accuracy"] == {"value": 1.0, "n": 2}
    assert summary["faithfulness"]["expected_facts_found"] == {"value": 0.75, "n": 2}
    assert summary["retrieval"]["citation_precision"]["value"] == 1.0
    assert summary["quality_loop"]["retry_frequency"] == {"value": 0.0, "n": 2}
    assert summary["latency_s"]["end_to_end"]["n"] == 2


def test_wrong_route_is_counted_as_a_miss(tmp_path) -> None:
    _, rows, summary = run_eval(tmp_path, [case(1, route="converse", docs=(), facts=(), intent="conversation")])
    assert rows[0]["route_ok"] == "False" and rows[0]["doc_hit"] == ""
    assert summary["routing"]["route_accuracy"] == {"value": 0.0, "n": 1}
    assert summary["retrieval"]["doc_hit_rate"] == {"value": None, "n": 0}


def test_retries_and_escalation_are_recorded_and_the_review_is_finished(tmp_path) -> None:
    _, rows, summary = run_eval(tmp_path, [case(1, escalate=True, reason="insufficient_evidence")], evaluate=WEAK)
    row = rows[0]
    assert row["retry_count"] == str(SETTINGS.max_retries) and len(json.loads(row["refined_queries"])) == 2
    assert row["escalated"] == "True" and row["reason_ok"] == "True"
    assert row["review_action"] == "approve" and row["status_after_review"] == "resolved_by_reviewer"
    assert summary["quality_loop"]["retry_frequency"] == {"value": 1.0, "n": 1}
    assert summary["hitl"]["completion_rate"] == {"value": 1.0, "n": 1}
    assert summary["faithfulness"]["evaluator_grounded"]["n"] == 0  # not answered, so not counted


def test_direct_escalation_without_a_draft_is_rejected_and_completes(tmp_path) -> None:
    _, rows, summary = run_eval(tmp_path, [case(1, route="human_review", docs=(), facts=(), escalate=True,
                                                reason="exception_request", intent="escalation")],
                                classify=ESCALATION)
    assert rows[0]["route_ok"] == "True" and rows[0]["review_action"] == "reject"
    assert rows[0]["status_after_review"] == "declined" and summary["hitl"]["completion_rate"]["value"] == 1.0


def test_a_review_that_cannot_finish_is_recorded_as_not_completed(tmp_path, monkeypatch) -> None:
    # An applicant-role decision is refused by resume(), so the run stays paused.
    monkeypatch.setattr(ev, "review_decision", lambda result: {"action": "reject", "reviewer_role": "applicant"})
    _, rows, summary = run_eval(tmp_path, [case(1, route="human_review", docs=(), facts=(), escalate=True,
                                                reason="exception_request", intent="escalation")],
                                classify=ESCALATION)
    assert rows[0]["hitl_completed"] == "False" and rows[0]["status_after_review"] == "failed: ReviewError"
    assert summary["hitl"]["completion_rate"] == {"value": 0.0, "n": 1}


def test_manual_judgments_are_counted_after_summarize(tmp_path) -> None:
    folder, rows, summary = run_eval(tmp_path, [case(1), case(2)])
    assert summary["faithfulness"]["manual_faithful"] == {"value": None, "n": 0}  # nobody judged yet
    rows[0]["manual_faithful"], rows[1]["manual_faithful"] = "yes", "no"
    ev.write_cases(rows, folder / "cases.csv")
    ev.main(["summarize", str(folder)])
    again = json.loads((folder / "summary.json").read_text())
    assert again["faithfulness"]["manual_faithful"] == {"value": 0.5, "n": 2}


def test_each_run_gets_its_own_folder_and_records_the_model(tmp_path) -> None:
    first, _, _ = run_eval(tmp_path, [case(1)])
    meta = json.loads((first / "run.json").read_text())
    assert meta["model"] == "stand-in" and "data/sample_queries.json" in meta["case_files"]
    assert "n/a" in (first / "summary.md").read_text()  # unmeasured manual metrics are not filled in


def test_checksum_is_the_same_with_windows_line_endings(tmp_path) -> None:
    (tmp_path / "lf").write_bytes(b"[\n1\n]\n")
    (tmp_path / "crlf").write_bytes(b"[\r\n1\r\n]\r\n")
    assert ev.sha256(tmp_path / "lf") == ev.sha256(tmp_path / "crlf")


@pytest.mark.parametrize(
    ("fact", "answer", "found"),
    [
        ("600", "The fee is 600 USD.", True),
        ("600", "The fee is 6000 USD.", False),
        ("800", "You pay 8,000 USD.", False),
        ("5210", "Tuition is 5,210 USD", True),
        ("5210", "code 52100", False),
        ("50%", "Half, that is 50%.", True),
    ],
)
def test_a_number_fact_matches_only_the_whole_number(fact: str, answer: str, found: bool) -> None:
    assert ev.has_fact(fact, answer) is found


@pytest.mark.parametrize("path", [ev.DEV_CASES, ev.HELD_OUT_CASES])
def test_case_files_follow_the_schema(path) -> None:
    cases = json.loads(path.read_text(encoding="utf-8"))
    for item in cases:
        assert set(item) == set(EvalCase.__annotations__), item["id"]
        assert item["should_escalate"] == (item["escalation_reason"] is not None), item["id"]
        if item["expected_route"] != "retrieve":
            assert not item["expected_doc_ids"] and not item["expected_facts"], item["id"]


def test_held_out_cases_are_separate_from_the_dev_cases() -> None:
    cases = ev.load_cases("all")
    held_out = [c for c in cases if c["split"] == "held_out"]
    assert len(held_out) >= 20 and len(cases) == len(ev.load_cases("dev")) + len(held_out)
    dev_questions = {c["question"].lower() for c in ev.load_cases("dev")}
    assert not dev_questions & {c["question"].lower() for c in held_out}


def test_a_model_that_stops_is_counted_as_an_error_not_a_pass(tmp_path) -> None:
    llm = ScriptedLLM(ADMISSIONS)
    llm.replies[templates.GENERATE] = ""  # unusable reply
    graph = build_graph(llm=llm, retriever=fake_retriever([chunk()]), settings=SETTINGS)
    folder = ev.evaluate([case(1), case(2)], graph, SETTINGS, "stand-in", "dev", tmp_path)

    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    assert summary["errors"] == 2
    assert summary["faithfulness"]["expected_facts_found"]["value"] == 0
    assert summary["faithfulness"]["evaluator_grounded"]["n"] == 0
    assert summary["hitl"]["escalated"] == 0
