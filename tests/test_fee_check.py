"""Tests for the fee-row check and the labelled table rows in prompts."""

import pytest

from src.nodes.fee_check import wrong_branch_amounts, wrong_row_amounts
from src.prompts.templates import label_table_rows

TABLE = """## Bachelor tuition

| Program | Egypt/Sudan A | Other C |
|---|---|---|
| Dentistry (Alamein) | 6730 | 8260 |
| Pharmacy, PharmD | 6000 | 7700 |
| Law | 5005 | 6485 |"""

DOCUMENTS = [{"text": TABLE, "metadata": {}, "score": 1.0}]


def check(question: str, answer: str) -> list[str]:
    return wrong_row_amounts(question, answer, DOCUMENTS)


def test_fee_from_another_row_is_reported() -> None:
    assert check("How much is Dentistry in category C?", "It is 6,485 USD.") == ["6485"]


@pytest.mark.parametrize(
    ("question", "answer"),
    [
        ("How much is Dentistry in category C?", "It is **8260** US dollars."),
        ("How much is Law?", "5005 USD, which is 115,115 EGP."),  # computed, not from a table
        ("What is the application fee?", "300 USD."),
        ("How much is the tuition?", "6485 USD."),  # no program named
        ("كم مصاريف الحقوق؟", "5005 USD."),
    ],
)
def test_other_answers_are_not_reported(question: str, answer: str) -> None:
    assert check(question, answer) == []


def test_rows_are_written_with_their_column_names() -> None:
    text = label_table_rows(TABLE)

    assert "- Dentistry (Alamein) | Egypt/Sudan A: 6730 | Other C: 8260" in text
    assert "|---" not in text
    assert text.startswith("## Bachelor tuition\n")


def test_text_without_a_table_is_unchanged() -> None:
    assert label_table_rows("## Fees\n\n- Law: 150 USD.") == "## Fees\n\n- Law: 150 USD."


def test_aswan_question_needs_an_aswan_fee() -> None:
    documents = [
        {"text": TABLE, "metadata": {"doc_id": "tuition_fees"}, "score": 1.0},
        {"text": "| Engineering | 2705 |", "metadata": {"doc_id": "aswan_branch"}, "score": 1.0},
    ]

    question = "How much is Engineering at the Aswan branch?"
    assert wrong_branch_amounts(question, "It is 5005 USD.", documents) == ["5005"]
    assert wrong_branch_amounts(question, "It is 2705 EGP.", documents) == []
    assert wrong_branch_amounts("How much is Law?", "It is 5005 USD.", documents) == []
