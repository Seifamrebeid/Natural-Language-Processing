"""Task 12 acceptance check: pause and resume with the real model.

    python -m scripts.check_human_review

Needs the model running and the index built. Runs the samples that must go to
staff, takes every reviewer action at least once, and checks what the applicant
gets and that the saved state survives the pause. All text is made up.
"""

import json

from src.config import load_settings
from src.graph.workflow import answer_clarification, build_graph, get_result, resume, run
from src.human_loop.review import ReviewError
from src.schemas import GraphResult

STAFF_TEXT = "Test reply written by staff."
STAFF_QUESTION = "Which semester is the payment for?"
APPLICANT_REPLY = "The first semester of 2026-2027."
# sample id -> the staff actions to take, in order
ACTIONS = {
    "route-006": ["clarify", "edit"],
    "route-007": ["reject"],
    "route-024": ["approve"],
    "route-025": ["approve"],
    "route-026": ["edit"],
}


def act(graph, thread_id: str, action: str) -> tuple[GraphResult, list[str]]:
    """Take one staff action and return the result with any problems found."""
    paused = get_result(thread_id, "reviewer", graph)
    decision = {"action": action, "reviewer_role": "reviewer"}
    if action == "edit":
        decision["edited_answer"] = STAFF_TEXT
    if action == "clarify":
        decision["clarification_question"] = STAFF_QUESTION
    problems = []
    try:
        resume(thread_id, {**decision, "reviewer_role": "applicant"}, graph)
        problems.append("an applicant could decide")
    except ReviewError:
        pass  # expected: only the reviewer role may decide

    result = resume(thread_id, decision, graph)
    expected_status = {"clarify": "awaiting_applicant", "reject": "declined"}.get(action, "resolved_by_reviewer")
    if result["status"] != expected_status:
        problems.append(f"{action}: status {result['status']}")
    expected_answer = {"approve": paused["draft_answer"], "edit": STAFF_TEXT, "clarify": STAFF_QUESTION}.get(action)
    if not result["answer"] or (expected_answer is not None and result["answer"] != expected_answer):
        problems.append(f"{action}: the applicant got {result['answer']!r}")
    for key in ("question", "route", "sources", "retry_count"):
        if result[key] != paused[key]:
            problems.append(f"{action}: {key} changed during the pause")
    if result["history"][: len(paused["history"])] != paused["history"]:
        problems.append(f"{action}: step history was lost")
    return result, problems


def main() -> int:
    settings = load_settings()
    cases = {c["id"]: c for c in json.loads(settings.sample_queries_path.read_text(encoding="utf-8"))}
    graph = build_graph(settings=settings)
    print(f"provider={settings.llm_provider}")
    passed = 0
    for case_id, actions in ACTIONS.items():
        case = cases[case_id]
        result = run({"question": case["question"], "thread_id": case_id, "user_role": "applicant"}, graph)
        problems = []
        if result["draft_answer"]:
            problems.append("the applicant could see the draft")
        reason = result["review"]["reason"]
        for action in actions:
            if result["status"] != "awaiting_review":
                problems.append(f"not paused before {action}: {result['status']}")
                break
            result, found = act(graph, case_id, action)
            problems += found
            if action == "clarify":
                result = answer_clarification(case_id, APPLICANT_REPLY, graph, settings)
                if APPLICANT_REPLY not in result["question"]:
                    problems.append("the applicant's reply was lost")
        # A different reason still reaches staff, so it is reported but is not a failure.
        note = "" if reason == case["escalation_reason"] else f" (expected {case['escalation_reason']})"
        passed += not problems
        print(f"{case_id} {'PASS' if not problems else 'FAIL ' + '; '.join(problems)} | reason: {reason}{note} | "
              f"actions: {', '.join(actions)} | final: {result['status']}", flush=True)
    print(f"\nPASSED {passed}/{len(ACTIONS)}")
    return 0 if passed == len(ACTIONS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
