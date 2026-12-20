"""Choosing the tuition column for a category and country group."""

import pytest

from src.nodes.tuition import tuition_note, tuition_options, wrong_column


def _chunk(doc_id: str, section: str, text: str) -> dict:
    return {"text": text, "metadata": {"doc_id": doc_id, "section": f"Title > {section}"}, "score": 1.0}


DOCUMENTS = [
    _chunk("tuition_fees", "Bachelor tuition per semester", """## Bachelor tuition

| Program | Egypt/Sudan A | Egypt/Sudan B | Egypt/Sudan C | Other A | Other B | Other C |
|---|---|---|---|---|---|---|
| Maritime Transport Technology and Marine Engineering Technology | 4920 | 5680 | 6440 | 5795 | 6270 | 7030 |
| Engineering and Technology: Computer, Marine, Architecture | 5360 | 6260 | 6980 | 5465 | 6455 | 7175 |
| Pharmacy, PharmD | 6000 | 7000 | 7400 | 6200 | 7300 | 7700 |
| Pharmacy, Clinical PharmD | 6250 | 7250 | 7650 | 6450 | 7550 | 7950 |
| Dentistry (Alamein) | 6730 | 7630 | 7990 | 6910 | 7900 | 8260 |"""),
    _chunk("tuition_fees", "Alamein programs with different pricing", """| Program | Egypt/Sudan | Other countries |
|---|---|---|
| Human Medicine | 8900 | A 9170, B 9620, no category C |
| Engineering and Technology (Alamein) | 5810 | 6455 |"""),
    _chunk("fee_categories", "Egyptian secondary, Nile, STEM and Azhar certificates (all branches except Alamein)",
           """| College | Category A | Category B | Category C |
|---|---|---|---|
| Engineering and Technology | 80% and above | 72% to under 80% | under 72% |
| Pharmacy | 88% and above | 84% to under 88% | under 84% |"""),
    _chunk("fee_categories", "Alamein branch", """| College | Category A | Category B | Category C |
|---|---|---|---|
| Engineering and Technology | one band: 70% and above | | |"""),
]
ENGINEERING = "I got 75% in Thanaweya Amma. How much is Engineering per semester?"
PHARMACY = "With 90% in Thanaweya Amma, how much is Pharmacy PharmD for Egyptians?"


def _prices(question: str) -> set[tuple[str, str, str, str]]:
    return {(o.place, o.category, o.supporting, o.other) for o in tuition_options(question, DOCUMENTS)}


def test_score_gives_the_price_for_each_branch_group() -> None:
    assert _prices(ENGINEERING) == {
        ("Alamein", "A", "5810", "6455"),
        ("all branches except Alamein", "B", "6260", "6455"),
    }


def test_the_closest_program_row_is_used() -> None:
    assert _prices(PHARMACY) == {("all branches except Alamein", "A", "6000", "6200")}


def test_a_stated_category_needs_no_score() -> None:
    assert _prices("How much is Dentistry in category C for another country?") == {("", "C", "7990", "8260")}
    assert _prices("How much is Human Medicine in category B?") == {("", "B", "8900", "9620")}
    assert _prices("How much is Human Medicine in category C?") == set()  # no such price


@pytest.mark.parametrize(
    "question",
    ["How much is Engineering?", "How much is Law in category A?", "How much is Engineering in Aswan in category A?"],
)
def test_nothing_is_looked_up_without_a_category_a_listed_program_or_for_aswan(question: str) -> None:
    assert tuition_options(question, DOCUMENTS) == []


def test_note_names_only_the_applicants_price_group() -> None:
    assert "6000 USD for Egypt/Sudan" in tuition_note(PHARMACY, DOCUMENTS)
    assert "other countries" not in tuition_note(PHARMACY, DOCUMENTS)
    both = tuition_note(ENGINEERING, DOCUMENTS)  # the certificate does not tell the nationality
    assert "6260 USD for Egypt/Sudan or 6455 USD for other countries" in both


@pytest.mark.parametrize(
    ("question", "answer", "problem"),
    [
        (PHARMACY, "Category A, 7000 USD.", "not the category A tuition"),
        (PHARMACY, "Category A, 6200 USD.", "for other countries, not Egypt/Sudan"),
        ("Dentistry in category C for another country?", "7,990 USD.", "for Egypt/Sudan, not other countries"),
        (ENGINEERING, "Alamein: $5810. Other branches: $6455 for category B.", "does not say so"),
        # Seen in an Arabic answer: "except Alamein" lost, so 6260 became Alamein's price.
        (ENGINEERING, "الفئة B لجميع الفروع عدا العلمين. المصاريف للفرع العلمين هي 6260 USD و6455 USD لطلاب الدول الأخرى.",
         "gives it for Alamein"),
        (ENGINEERING, "At the Alamein branch, category B is 6260 USD for Egypt/Sudan.", "gives it for Alamein"),
    ],
)
def test_an_amount_from_the_wrong_column_is_reported(question: str, answer: str, problem: str) -> None:
    assert problem in wrong_column(question, answer, DOCUMENTS)


@pytest.mark.parametrize(
    ("question", "answer"),
    [
        (PHARMACY, "Category A, 6,000 USD."),
        (PHARMACY, "6000 USD, plus a lab fee of 800 USD."),
        (ENGINEERING, "6260 USD for Egypt/Sudan or 6455 USD for other countries."),
        ("How much is Engineering?", "5360 to 7175 USD."),
        ("Pharmacy PharmD in category A with an Egyptian secondary certificate?", "6200 USD for other countries."),
        ("Pharmacy PharmD in category A for a non-Egyptian?", "6200 USD."),
        (ENGINEERING, "Category B at all branches except Alamein: 6260 USD for Egypt/Sudan or 6455 USD for other countries."),
        (ENGINEERING, "المصروفات لجميع الفروع عدا العلمين 6260 USD لطلاب مصر والسودان و6455 USD لطلاب الدول الأخرى."),
        (ENGINEERING, "6260 USD for Egypt/Sudan, or at Alamein 5810 USD (6455 USD for other countries)."),
    ],
)
def test_right_amounts_are_not_reported(question: str, answer: str) -> None:
    assert wrong_column(question, answer, DOCUMENTS) == ""
