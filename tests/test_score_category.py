"""Tests for working out the fee category from a score."""

import pytest

from src.nodes.score_category import worked_categories, wrong_category

TABLE = """| College | Category A | Category B | Category C |
|---|---|---|---|
| Management; Art and Design; Law | 75% and above | 65% to under 75% | under 65% |
| Engineering and Technology | one band: 70% and above | | |"""

DOCUMENTS = [{"text": TABLE, "metadata": {"section": "Fees > Equivalent certificates"}, "score": 1.0}]


@pytest.mark.parametrize(
    ("score", "category"),
    [("78", "A"), ("75", "A"), ("74.9", "B"), ("65", "B"), ("64", "C")],
)
def test_score_is_placed_in_its_range(score: str, category: str) -> None:
    found = worked_categories(f"Law with {score}%?", DOCUMENTS)

    assert [c for _, c in found] == [category]
    assert "Equivalent certificates" in found[0][0]


@pytest.mark.parametrize(
    "question",
    ["Which category is Law?", "Medicine with 78%?", "Law with 60% or 80%?"],
)
def test_nothing_is_worked_out_without_one_score_and_a_listed_program(question: str) -> None:
    assert worked_categories(question, DOCUMENTS) == []


def test_single_band_row() -> None:
    assert [c for _, c in worked_categories("Engineering, 72%", DOCUMENTS)] == ["A"]
    assert worked_categories("Engineering, 60%", DOCUMENTS) == []


def test_a_wrong_category_in_the_answer_is_reported() -> None:
    question = "Law with 78%?"

    assert "category A, not B" in wrong_category(question, "It is **Category B**.", DOCUMENTS)
    assert wrong_category(question, "It is Category A.", DOCUMENTS) == ""
    assert wrong_category(question, "I cannot tell.", DOCUMENTS) == ""
