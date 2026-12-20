"""Run Arabic questions through the real graph and check the result.

    python -m scripts.check_arabic

Needs Ollama running and the index built (the same as scripts/check_graph.py).
Each case in data/evaluation/arabic.json is an Arabic version of a question from
data/sample_queries.json. A case passes if

  - the route is the expected one,
  - the run is paused for staff exactly when it should be,
  - every expected number appears in the Arabic answer (a fact such as "ABET" must appear as written),
  - and an answered question is in Arabic.

The English translation of each question is printed so that it can be read. A
pass says nothing about the quality of the Arabic wording; read the answers too.
"""

import json
import sys
import time
import uuid
from pathlib import Path

from src.graph.workflow import build_graph, run
from src.nodes.translation import is_arabic, numbers_in

CASES = Path("data/evaluation/arabic.json")


def fact_present(fact: str, answer: str) -> bool:
    if fact.isdigit():
        return numbers_in(fact).keys() <= numbers_in(answer).keys()
    return fact.lower() in answer.lower()


def main() -> int:
    graph = build_graph()
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    rows, passed = [], 0
    for case in cases:
        started = time.perf_counter()
        result = run(
            {"question": case["question"], "thread_id": str(uuid.uuid4()), "user_role": "applicant", "language": "ar"},
            graph,
        )
        seconds = time.perf_counter() - started
        escalated = result["status"] == "awaiting_review"
        text = result["answer"]
        problems = []
        if result["route"] != case["expected_route"] and not (escalated and case["should_escalate"] and case["expected_route"] == "retrieve"):
            problems.append(f"route {result['route']}")
        if escalated != case["should_escalate"]:
            problems.append(f"status {result['status']}")
        if not escalated:
            missing = [f for f in case["expected_facts"] if not fact_present(f, text)]
            if missing:
                problems.append(f"missing {missing}")
            if not is_arabic(text):
                problems.append("answer is not Arabic")
            if any("could not be checked" in w for w in result["warnings"]):
                problems.append("translation check failed")
        passed += not problems
        rows.append({"id": case["id"], "pass": not problems, "problems": problems, "seconds": round(seconds, 1),
                     "route": result["route"], "status": result["status"], "retries": result["retry_count"],
                     "english": result["question"], "answer": text})
        print(f"\n### {case['id']} {'PASS' if not problems else 'FAIL ' + '; '.join(problems)} [{seconds:.0f}s, retries {result['retry_count']}]")
        print("Q :", case["question"])
        print("EN:", result["question"])
        print("A :", " ".join((text or result["error"] or "(waiting for staff)").split())[:400])
    print(f"\nPASSED {passed}/{len(cases)}")
    out = Path("results/arabic")
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    (out / f"{stamp}_check_arabic.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
