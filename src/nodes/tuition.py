"""Look up the tuition for a known fee category in code (used by generate and evaluate).

The local model picks the right row of the tuition table but sometimes the wrong
column: the category B price for a category A student, or the price for other
countries without saying so. The column is therefore chosen here, from the
retrieved tables, when the category is stated or follows from the score.
"""

import re
from typing import NamedTuple

from src.nodes.fee_check import AMOUNT
from src.nodes.score_category import worked_categories
from src.schemas import RetrievedChunk
from src.table_rows import program_words, table_rows

# tuition_fees.md: "Egypt/Sudan" is the brochure's "supporting countries" price.
_SUPPORTING, _OTHER = "Egypt/Sudan", "Other"

_STATED_CATEGORY = re.compile(r"\b[Cc]ategory ([ABC])\b")
_ASWAN = re.compile(r"aswan|south valley", re.IGNORECASE)  # its own fees, in its own document

# "Egyptian secondary certificate" and "Egyptian pounds" say nothing about nationality.
_FROM_SUPPORTING = re.compile(
    r"(?<!non-)(?<!non )\b(?:egypt|egyptians?|sudan|sudanese)\b(?! (?:secondary|certificate|pounds?))", re.IGNORECASE
)
_FROM_OTHER = re.compile(
    r"\b(?:non[- ]egyptians?|foreign(?:er|ers)?(?! certificate)|(?:an)?other (?:country|countries|nationality)"
    r"|international student)\b",
    re.IGNORECASE,
)
# An Arabic answer says it as "الدول الأخرى", "غير المصريين", "الوافدين" or "الأجانب".
_SAYS_OTHER = re.compile(
    r"\bother (?:countr|national)|non-egyptian|foreign|الدول الأخرى|الدول الاخرى|دول أخرى|دول اخرى|باقي الدول"
    r"|غير المصري|الوافد|الأجانب|الاجانب|أجنبي|اجنبي",
    re.IGNORECASE,
)


_ALAMEIN, _NOT_ALAMEIN = "Alamein", "all branches except Alamein"
_SAYS_ALAMEIN = re.compile(r"alamein|العلمين", re.IGNORECASE)
# "except Alamein" names Alamein only to leave it out.
_EXCEPT_ALAMEIN = re.compile(
    r"(?:except|other than|excluding|outside|عدا|ماعدا|ما عدا|باستثناء|غير|خارج)\s+"
    r"(?:the\s+|for\s+|at\s+)?(?:فرع\s+|ال?فرع\s+)?(?:alamein|العلمين)",
    re.IGNORECASE,
)


def _places_alamein(answer: str) -> bool:
    """True when the answer names Alamein as a place a price is for, not only to leave it out."""
    return len(_SAYS_ALAMEIN.findall(answer)) > len(_EXCEPT_ALAMEIN.findall(answer))


class TuitionOption(NamedTuple):
    program: str
    place: str  # _ALAMEIN, _NOT_ALAMEIN, or "" when the category was stated
    category: str
    supporting: str  # USD per semester for Egypt and Sudan
    other: str  # USD per semester for other countries


def tuition_options(question: str, documents: list[RetrievedChunk]) -> list[TuitionOption]:
    """The tuition for each category and place that fits the question.

    Empty unless the question names a program in the tuition tables and states a
    category, or gives a score that the category tables place.
    """
    if _ASWAN.search(question):
        return []
    general, alamein = _named_rows(question, documents)
    options: list[TuitionOption] = []
    for place, category in _categories(question, documents):
        if place == _ALAMEIN or (not place and not general):
            rows = alamein or general
        else:
            rows = [row for row in general if place != _NOT_ALAMEIN or "(Alamein)" not in row["Program"]]
        for row in rows:
            supporting, other = _price(row, _SUPPORTING, category), _price(row, _OTHER, category)
            option = TuitionOption(row["Program"], place, category, supporting, other)
            if supporting and other and option not in options:
                options.append(option)
    return _asked_for(question, options)


def _asked_for(question: str, options: list[TuitionOption]) -> list[TuitionOption]:
    """Only the branch and teaching language the question names, when there is such an option."""
    if _SAYS_ALAMEIN.search(question):
        options = [o for o in options if o.place != _NOT_ALAMEIN] or options
    languages = [name for name in ("Arabic", "English") if re.search(rf"\b{name}\b", question, re.IGNORECASE)]
    if len(languages) == 1:
        other = "(Arabic)" if languages[0] == "English" else "(English)"
        options = [o for o in options if other not in o.program] or options
    return options


def tuition_note(question: str, documents: list[RetrievedChunk]) -> str:
    """The looked-up tuition as lines for the prompt, or "" when there is none."""
    country = _country(question)
    lines = []
    for option in tuition_options(question, documents):
        prices = []
        if country != _OTHER:
            prices.append(f"{option.supporting} USD for Egypt/Sudan")
        if country != _SUPPORTING:
            prices.append(f"{option.other} USD for other countries")
        where = f" | {option.place}" if option.place else ""
        lines.append(f"{option.program}{where} | category {option.category} | {' or '.join(prices)}")
    return "\n".join(lines)


def wrong_column(question: str, answer: str, documents: list[RetrievedChunk]) -> str:
    """Why a tuition amount in the answer is from the wrong column, or ""."""
    options = tuition_options(question, documents)
    if not options:
        return ""
    supporting = {option.supporting for option in options}
    other = {option.other for option in options}
    named = [row for rows in _named_rows(question, documents) for row in rows]
    in_rows = {number for row in named for name, cell in row.items() if name != "Program"
               for number in re.findall(r"\d{3,}", cell)}
    country = _country(question)
    amounts = [(found.group(1) or found.group(2)).replace(",", "") for found in AMOUNT.finditer(answer)]
    places = {amount: {o.place for o in options if amount in (o.supporting, o.other)} for amount in amounts}
    # "6260 USD at the Alamein branch" when 6260 is the price everywhere but Alamein, and
    # no price in the answer is Alamein's alone: seen in Arabic answers, where "all
    # branches except Alamein" lost its "except".
    if (_places_alamein(answer) and not _SAYS_ALAMEIN.search(question)
            and {_ALAMEIN} not in places.values()):
        for amount, where in places.items():
            if where == {_NOT_ALAMEIN}:
                return f"{amount} USD is the tuition at all branches except Alamein, and the answer gives it for Alamein"
    for found in AMOUNT.finditer(answer):
        amount = (found.group(1) or found.group(2)).replace(",", "")
        if amount not in in_rows:
            continue  # another kind of fee
        if amount not in supporting | other:
            categories = ", ".join(sorted({option.category for option in options}))
            return f"{amount} USD is not the category {categories} tuition"
        if country == _SUPPORTING and amount not in supporting:
            return f"{amount} USD is the tuition for other countries, not Egypt/Sudan"
        if country == _OTHER and amount not in other:
            return f"{amount} USD is the tuition for Egypt/Sudan, not other countries"
        if not country and amount not in supporting and not _SAYS_OTHER.search(answer):
            return f"{amount} USD is the tuition for other countries, and the answer does not say so"
        places = {option.place for option in options if amount in (option.supporting, option.other)}
        if places == {_ALAMEIN} and not _SAYS_ALAMEIN.search(question + answer):
            return f"{amount} USD is the tuition at the Alamein branch, and the answer does not say so"
    return ""


def _country(question: str) -> str:
    """The price group the question asks about, or "" when it does not say."""
    supporting, other = bool(_FROM_SUPPORTING.search(question)), bool(_FROM_OTHER.search(question))
    if supporting == other:
        return ""
    return _SUPPORTING if supporting else _OTHER


def _categories(question: str, documents: list[RetrievedChunk]) -> list[tuple[str, str]]:
    """(place, category) pairs; place is "" when the applicant stated the category."""
    stated = set(_STATED_CATEGORY.findall(question))
    if len(stated) == 1:
        return [("", stated.pop())]
    return [
        (_ALAMEIN if line.startswith(_ALAMEIN) else _NOT_ALAMEIN, category)
        for line, category in worked_categories(question, documents)
    ]


def _named_rows(question: str, documents: list[RetrievedChunk]) -> tuple[list[dict], list[dict]]:
    """The tuition rows that fit the question best: (general table, Alamein prices)."""
    general: list[dict] = []
    alamein: list[dict] = []
    for chunk in documents:
        if chunk["metadata"].get("doc_id") != "tuition_fees":
            continue
        rows = table_rows(chunk["text"])
        for cells in rows[1:]:
            row = dict(zip(rows[0], cells))
            table = general if f"{_SUPPORTING} A" in row else alamein if _SUPPORTING in row else None
            if table is not None and row not in table:
                table.append(row)
    asked = program_words(question)
    return _best(asked, general), _best(asked, alamein)


def _best(asked: set[str], rows: list[dict]) -> list[dict]:
    """Rows sharing the most words with the question; a tie goes to the college
    name with the fewest words the applicant did not use ("Pharmacy, PharmD"
    before "Pharmacy, Clinical PharmD")."""
    ranked = [
        (len(asked & program_words(row["Program"])), -len(program_words(row["Program"].split(":")[0]) - asked), row)
        for row in rows
    ]
    ranked = [entry for entry in ranked if entry[0]]
    if not ranked:
        return []
    top = max(entry[:2] for entry in ranked)
    return [row for *rank, row in ranked if tuple(rank) == top]


def _price(row: dict, group: str, category: str) -> str:
    """The amount for a price group and category; "" when the table has none."""
    if f"{group} {category}" in row:
        return row[f"{group} {category}"]
    cell = next((value for name, value in row.items() if name.startswith(group)), "")
    if cell.isdigit():
        return cell  # one price for every category
    found = re.search(rf"\b{category} (\d+)", cell)  # "A 5135, B 6125, C 6485"
    return found.group(1) if found else ""
