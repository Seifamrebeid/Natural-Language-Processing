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


def _chunk(section: str, row: str) -> dict:
    header = "| College | Category A | Category B | Category C |\n|---|---|---|---|\n"
    return {"text": header + row, "metadata": {"section": f"Fees > {section}"}, "score": 1.0}


ENGINEERING = [
    _chunk("Alamein branch", "| Engineering and Technology | one band: 70% and above | | |"),
    _chunk(
        "Egyptian secondary, Nile, STEM and Azhar certificates (all branches except Alamein)",
        "| Engineering and Technology | 80% and above | 72% to under 80% | under 72% |",
    ),
    _chunk(
        "Equivalent certificates (all branches except Alamein)",
        "| Engineering and Technology | 90% and above | 80% to under 90% | under 80% |",
    ),
]


def test_a_wrong_category_is_not_hidden_by_a_right_one_for_another_branch() -> None:
    question = "I got 75% in Thanaweya Amma. How much is Engineering per semester?"

    problem = wrong_category(question, "Alamein: Category A. Other branches: Category C.", ENGINEERING)

    assert "not C" in problem
    assert wrong_category(question, "Alamein: Category A. Other branches: Category B.", ENGINEERING) == ""


@pytest.mark.parametrize(
    ("certificate", "categories"),
    [("in Thanaweya Amma", {"A", "B"}), ("in the American diploma", {"A", "C"}), ("", {"A", "B", "C"})],
)
def test_only_the_tables_for_the_named_certificate_are_used(certificate: str, categories: set[str]) -> None:
    found = worked_categories(f"I got 75% {certificate}. How much is Engineering?", ENGINEERING)

    assert {c for _, c in found} == categories
