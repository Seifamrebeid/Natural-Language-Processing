"""Demonstrate every path through the graph on the real model.

    python -m scripts.demo_graph

Needs Ollama running and the index built. For each question it prints the nodes
that ran, each search, the retries, the sources, and whether every number in the
answer appears in the retrieved text or in the question. Nothing is mocked. The
exit code is 1 if a path differs from the expected one.
"""

import re
import sys
import uuid

from src.graph.workflow import build_graph, run
from src.schemas import GraphResult, Node

# (what it shows, question, nodes that must run, retries that must happen or None for any)
DEMOS: list[tuple[str, str, set[Node], int | None]] = [
    ("Search, one fact", "What is the application fee?", {Node.RETRIEVE, Node.GENERATE, Node.EVALUATE}, None),
    ("Search, several facts", "I got 75% in Thanaweya Amma. How much is Engineering per semester?",
     {Node.RETRIEVE, Node.GENERATE, Node.EVALUATE}, None),
    ("Refinement", "Can I get my money back?", {Node.REFINE_QUERY, Node.RETRIEVE}, None),
    ("Retry limit", "Does the Academy have a swimming pool for students?",
     {Node.REFINE_QUERY, Node.HUMAN_REVIEW}, 2),
    ("Conversation", "Hi! What can you help me with?", {Node.CONVERSE}, 0),
    ("Out of scope", "Can you write my physics homework?", {Node.OUT_OF_SCOPE_REPLY}, 0),
    ("Human review", "I missed the payment deadline. Can you make an exception for me?", {Node.HUMAN_REVIEW}, 0),
]


HOTLINE = "19838"  # the prompt adds "confirm with AASTMT (19838, ...)" to every answer


def numbers(text: str) -> set[str]:
    """Amounts, scores and years, without thousands separators; single digits are skipped."""
    return set(re.findall(r"\d{2,}", re.sub(r"(?<=\d),(?=\d)", "", text)))


def unsupported(result: GraphResult, graph) -> set[str]:
    """Numbers in the answer that are in neither the retrieved text nor the question."""
    state = graph.get_state({"configurable": {"thread_id": result["thread_id"]}}).values
    evidence = " ".join([result["question"], *(chunk["text"] for chunk in state["documents"])])
    return numbers(result["answer"]) - numbers(evidence) - {HOTLINE}


def main() -> int:
    graph = build_graph()
    failed = 0
    for name, question, expected, retries in DEMOS:
        result = run({"question": question, "thread_id": str(uuid.uuid4()), "user_role": "applicant"}, graph)
        path = [step["node"] for step in result["history"]]
        missing = expected - set(path)
        ok = not missing and not result["error"] and retries in (None, result["retry_count"])
        failed += not ok
        print(f"\n### {name}: {'PASS' if ok else 'FAIL'}")
        print("Question:", question)
        print("Path:", " -> ".join(path))
        print(f"Retries: {result['retry_count']}", *result["refined_queries"], sep=" | ")
        print("Status:", result["status"], "| reason:", result["review"]["reason"])
        print("Answer:", " ".join((result["answer"] or "(waiting for staff)").split()))
        for warning in result["warnings"]:
            print("Warning:", warning)
        for source in result["sources"]:
            print("Source:", source["doc_id"], ">", source["section"])
        if result["sources"] and result["answer"]:
            print("Numbers not in the retrieved text:", ", ".join(sorted(unsupported(result, graph))) or "none")
    print(f"\n{len(DEMOS) - failed} of {len(DEMOS)} paths as expected")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
