"""Tests for the PEFT data and scoring code (no model and no mlx needed)."""

import json

from finetune import eval_classifier as ec
from finetune import make_data as md
from src.schemas import Complexity, EscalationReason, Intent


def test_training_data_has_valid_labels_and_no_test_questions() -> None:
    data = md.build()
    tests = md.test_questions()
    assert len(data) > 500
    questions = [md.normalise(row["question"]) for row in data]
    assert len(questions) == len(set(questions))
    assert not any(md.too_close(row["question"], tests) for row in data)
    for row in data:
        answer = json.loads(row["messages"][2]["content"])
        Intent(answer["intent"]), Complexity(answer["complexity"])
        assert (answer["escalation_reason"] is not None) == (answer["intent"] == "escalation")
        if answer["escalation_reason"]:
            EscalationReason(answer["escalation_reason"])
    assert {json.loads(row["messages"][2]["content"])["intent"] for row in data} == {str(i) for i in Intent}


def test_a_copied_test_question_is_rejected() -> None:
    tests = md.test_questions()
    assert md.too_close(tests[0].upper() + "??", tests)


def test_committed_files_match_the_generator() -> None:
    lines = sum(len((md.OUT / f"{n}.jsonl").read_text().splitlines()) for n in ("train", "valid"))
    assert lines == len(md.build())


def test_scoring_a_good_a_wrong_and_a_broken_reply() -> None:
    case = {"id": "x", "split": "dev", "question": "q", "expected_intent": "escalation",
            "expected_complexity": "simple", "expected_doc_ids": [], "escalation_reason": "complaint"}
    good = ec.score(case, 'ok {"intent": "escalation", "complexity": "simple", "escalation_reason": "complaint"}')
    assert good["intent_ok"] and good["reason_ok"] and good["hint_recall"] is None
    wrong = ec.score(case, '{"intent": "admissions", "complexity": "multi_step"}')
    assert not wrong["intent_ok"] and not wrong["complexity_ok"] and wrong["reason_ok"] is False
    broken = ec.score(case, "I think it is a complaint")
    assert not broken["valid_json"] and not broken["intent_ok"]
