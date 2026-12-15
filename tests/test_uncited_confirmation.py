"""A figure taken from a "needs confirmation" section that the answer does not cite."""

import pytest

from src.nodes.answering import uncited_marked


def _chunk(text: str, marked: bool) -> dict:
    return {"text": text, "metadata": {"doc_id": "discounts", "needs_confirmation": marked}, "score": 1.0}


SIBLINGS = _chunk("Only one of them gets the sibling discount.", marked=False)
PERCENTAGES = _chunk("Not in the 2026-2027 brochure. Sibling: 30% of credit hours. Fee 1,200 USD.", marked=True)
QUESTION = "What is the discount for a sibling?"


@pytest.mark.parametrize("answer", ["It is 30% [1].", "It is 30 % [1].", "The fee is 1200 USD [1].", "It is $1,200 [1]."])
def test_marked_section_behind_a_miscited_figure_is_found(answer: str) -> None:
    assert uncited_marked(QUESTION, answer, [SIBLINGS, PERCENTAGES], [SIBLINGS]) == [PERCENTAGES]


@pytest.mark.parametrize(
    "answer",
    [
        "Only one sibling gets it [1].",  # no figure
        "It is for 2026-2027 [1].",  # years are not figures
        "It is 3% [1].",  # 3% is not 30%
        "It is 200 USD [1].",  # 200 is not 1200
    ],
)
def test_other_answers_add_nothing(answer: str) -> None:
    assert uncited_marked(QUESTION, answer, [SIBLINGS, PERCENTAGES], [SIBLINGS]) == []


def test_a_figure_found_in_a_cited_section_adds_nothing() -> None:
    confirmed = _chunk("Medical sector students get at most 30%.", marked=False)
    assert uncited_marked(QUESTION, "At most 30% [1].", [confirmed, PERCENTAGES], [confirmed]) == []


def test_unmarked_sections_are_never_added() -> None:
    unmarked = _chunk("Sibling: 30%.", marked=False)
    assert uncited_marked(QUESTION, "It is 30% [1].", [SIBLINGS, unmarked], [SIBLINGS]) == []


def test_a_figure_repeated_from_the_question_adds_nothing() -> None:
    question = "I got 30%. Is there a sibling discount?"
    assert uncited_marked(question, "With 30%, only one sibling gets it [1].", [SIBLINGS, PERCENTAGES], [SIBLINGS]) == []
