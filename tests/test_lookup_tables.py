"""Keeping the tables the fee category was worked out from (retrieve and generate nodes)."""

import pytest
from langchain_core.messages import AIMessage

from src.nodes.answering import generate, retrieve_documents
from src.nodes.score_category import worked_categories
from src.nodes.tuition import tuition_note, wrong_column
from src.table_rows import program_words

QUESTION = ("A Sudanese student got 70% in the Egyptian secondary certificate. "
            "What is the Maritime Transport Technology tuition per semester?")


def _chunk(doc_id: str, section: str, text: str, marked: bool = False) -> dict:
    info = {"doc_id": doc_id, "title": "Title", "section": f"Title > {section}", "source_pages": "page 3",
            "version": "2026-2027", "needs_confirmation": marked}
    return {"text": text, "metadata": info, "score": 1.0}


CATEGORIES = _chunk(
    "fee_categories", "Egyptian secondary, Nile, STEM and Azhar certificates (all branches except Alamein)",
    """| College | Category A | Category B | Category C |
|---|---|---|---|
| Maritime Transport and Technology | 70% and above | 65% to under 70% | under 65% |
| Engineering and Technology | 80% and above | 72% to under 80% | under 72% |
| Management; International Transport and Logistics | 65% and above | 60% to under 65% | under 60% |""")
ALAMEIN = _chunk("fee_categories", "Alamein branch", """| College | Category A | Category B | Category C |
|---|---|---|---|
| Engineering and Technology | one band: 70% and above | | |
| Management; International Transport and Logistics | one band: 55% and above | | |""")
TUITION = _chunk("tuition_fees", "Bachelor tuition per semester",
                 """| Program | Egypt/Sudan A | Egypt/Sudan B | Egypt/Sudan C | Other A | Other B | Other C |
|---|---|---|---|---|---|---|
| Maritime Transport Technology and Marine Engineering Technology | 4920 | 5680 | 6440 | 5795 | 6270 | 7030 |
| Engineering and Technology: Computer, Marine | 5360 | 6260 | 6980 | 5465 | 6455 | 7175 |""")
ALAMEIN_TUITION = _chunk("tuition_fees", "Alamein programs with different pricing",
                         """| Program | Egypt/Sudan | Other countries |
|---|---|---|
| International Transport and Logistics, English (Alamein) | 5250 | A 5135, B 6125, C 6485 |""")
TRANSFERS = _chunk("transfers", "Additional transfer rules", "Needs confirmation.", marked=True)
FOUND = [TUITION, ALAMEIN_TUITION, CATEGORIES, ALAMEIN, TRANSFERS]


class _Reply:
    def __init__(self, text: str) -> None:
        self.text = text

    def invoke(self, messages):
        return AIMessage(self.text)


def test_maritime_transport_is_not_international_transport() -> None:
    found = worked_categories(QUESTION, FOUND)

    assert [category for _, category in found] == ["A"]
    assert "Maritime Transport" in found[0][0]
    note = tuition_note(QUESTION, FOUND)
    assert "4920 USD" in note and "5250" not in note


def test_marine_engineering_technology_belongs_to_the_maritime_college() -> None:
    question = "I am from another country with 74% in Thanaweya Amma. How much is Marine Engineering Technology?"

    assert [category for _, category in worked_categories(question, FOUND)] == ["A"]
    assert "5795 USD" in tuition_note(question, FOUND)
    # The Engineering college has its own Marine Engineering program.
    assert program_words("Marine Engineering") == {"marine", "engineering"}


def _retry(question: str, previous: list[dict], found: list[dict], retry_count: int = 1) -> list[dict]:
    state = {"question": question, "search_query": "rewritten", "user_role": "applicant", "doc_hints": [],
             "documents": previous, "retry_count": retry_count}
    return retrieve_documents(state, lambda *args: found)["documents"]


def test_a_retry_keeps_the_tables_behind_the_category() -> None:
    documents = _retry(QUESTION, FOUND, [TRANSFERS, TUITION])

    assert documents[:2] == [TRANSFERS, TUITION] and CATEGORIES in documents
    assert documents.count(TUITION) == 1
    assert "4920 USD" in tuition_note(QUESTION, documents)


@pytest.mark.parametrize(
    ("question", "retry_count"),
    [("How much is Maritime Transport?", 1), (QUESTION, 0)],  # no score; not a retry
)
def test_other_searches_replace_the_documents(question: str, retry_count: int) -> None:
    assert _retry(question, FOUND, [TRANSFERS], retry_count) == [TRANSFERS]


def _sources(question: str, answer: str) -> set[str]:
    state = {"question": question, "documents": FOUND}
    return {source["doc_id"] for source in generate(state, _Reply(answer))["sources"]}


def test_an_uncited_looked_up_fee_is_sourced_to_its_tables() -> None:
    assert _sources(QUESTION, "Category A, 4920 USD for Egypt/Sudan.") == {"fee_categories", "tuition_fees"}


def test_other_uncited_answers_still_list_every_document() -> None:
    assert "transfers" in _sources("What are the transfer rules?", "Ask the admissions office.")


COLLEGES = _chunk("fee_categories", "Egyptian secondary, Nile, STEM and Azhar certificates (all branches except Alamein)",
                  """| College | Category A | Category B | Category C |
|---|---|---|---|
| Engineering and Technology | 80% and above | 72% to under 80% | under 72% |
| Computing and Information Technology | 70% and above | 65% to under 70% | under 65% |
| Management; Language and Media | 65% and above | 60% to under 65% | under 60% |""")
MAJORS = _chunk("tuition_fees", "Bachelor tuition per semester",
                """| Program | Egypt/Sudan A | Egypt/Sudan B | Egypt/Sudan C | Other A | Other B | Other C |
|---|---|---|---|---|---|---|
| Engineering and Technology: Computer, Mechanical, Architecture | 5360 | 6260 | 6980 | 5465 | 6455 | 7175 |
| Computing and Information Technology: Computer Science, Cyber Security | 5210 | 6110 | 6470 | 5315 | 6305 | 6665 |
| Management: Marketing, Media Management (English) | 5215 | 6215 | 6615 | 5365 | 6465 | 6865 |""")


@pytest.mark.parametrize(
    ("program", "score", "category", "college"),
    [
        ("Computer Science", 64, "C", "Computing"),  # not the Engineering major "Computer"
        ("Computer Engineering", 74, "B", "Engineering"),
        ("Architecture", 81, "A", "Engineering"),
        ("Media Management", 62, "B", "Management"),
    ],
)
def test_a_major_takes_the_category_of_its_college(program: str, score: int, category: str, college: str) -> None:
    question = f"I have {score}% in Thanaweya Amma. How much is {program} for an Egyptian?"
    found = worked_categories(question, [COLLEGES, MAJORS])

    assert [c for _, c in found] == [category]
    assert f"| {college}" in found[0][0]


def test_the_fee_of_a_major_is_looked_up() -> None:
    question = "I have 64% in Thanaweya Amma. How much is Computer Science for an Egyptian?"
    assert "6470 USD" in tuition_note(question, [COLLEGES, MAJORS])


TRANSPORT = _chunk("tuition_fees", "Bachelor tuition per semester",
                   """| Program | Egypt/Sudan A | Egypt/Sudan B | Egypt/Sudan C | Other A | Other B | Other C |
|---|---|---|---|---|---|---|
| Logistics: Supply Chain, Transport (Arabic) | 4565 | 4925 | 5285 | 4695 | 5055 | 5505 |
| Logistics: Supply Chain, Transport (English) | 5005 | 5905 | 6265 | 5135 | 6125 | 6485 |""")
BRANCHES = [TRANSPORT, ALAMEIN_TUITION, CATEGORIES, ALAMEIN]
TRANSPORT_QUESTION = "I am Egyptian with 66% in Thanaweya Amma. How much is International Transport and Logistics in English?"


def test_a_price_only_for_alamein_must_say_so() -> None:
    problem = wrong_column(TRANSPORT_QUESTION, "Category A, 5250 USD for Egypt/Sudan [2].", BRANCHES)

    assert "Alamein" in problem
    assert wrong_column(TRANSPORT_QUESTION, "5005 USD, or 5250 USD at Alamein [2].", BRANCHES) == ""
    assert wrong_column(TRANSPORT_QUESTION, "Category A, 5005 USD [1].", BRANCHES) == ""


def test_the_named_language_and_branch_choose_the_row() -> None:
    english = tuition_note(TRANSPORT_QUESTION, BRANCHES)
    assert "5005" in english and "5250" in english and "4565" not in english

    alamein = tuition_note(TRANSPORT_QUESTION.replace("in English", "at Alamein"), BRANCHES)
    assert "5250" in alamein and "5005" not in alamein and "4565" not in alamein
