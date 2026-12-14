"""Which retrieved chunks a question rules out (retrieve node)."""

import pytest

from src.nodes.answering import retrieve_documents

EGYPTIAN = "Egyptian secondary, Nile, STEM and Azhar certificates (all branches except Alamein)"
EQUIVALENT = "Equivalent certificates (all branches except Alamein)"


def _chunk(doc_id: str, section: str) -> dict:
    return {"text": "x", "metadata": {"doc_id": doc_id, "section": f"Title > {section}"}, "score": 1.0}


FOUND = [
    _chunk("tuition_fees", "Bachelor tuition per semester"),
    _chunk("aswan_branch", "Tuition per semester"),
    _chunk("fee_categories", EGYPTIAN),
    _chunk("fee_categories", EQUIVALENT),
]


def _sections(question: str) -> list[str]:
    state = {"question": question, "search_query": "rewritten", "user_role": "applicant", "doc_hints": []}
    update = retrieve_documents(state, lambda *args: FOUND)
    return [c["metadata"]["section"].removeprefix("Title > ") for c in update["documents"]]


def test_aswan_is_left_out_unless_the_question_names_it() -> None:
    assert "Tuition per semester" not in _sections("How much is Engineering?")
    assert "Tuition per semester" in _sections("How much is Engineering in Aswan?")
    assert "Tuition per semester" in _sections("Fees at the South Valley branch?")


@pytest.mark.parametrize(
    ("question", "kept", "dropped"),
    [
        ("I got 75% in Thanaweya Amma.", EGYPTIAN, EQUIVALENT),
        ("I got 75% in the American diploma.", EQUIVALENT, EGYPTIAN),
    ],
)
def test_only_the_named_certificate_table_is_kept(question: str, kept: str, dropped: str) -> None:
    sections = _sections(question)

    assert kept in sections and dropped not in sections
