"""Work out the fee category from a score in code (used by generate and evaluate).

The local model compares a score with the category ranges wrongly (for example
it put 78% below 75%), so the comparison is done here, from the retrieved tables.
"""

import re

from src.schemas import RetrievedChunk
from src.table_rows import program_words, table_rows

_SCORE = re.compile(r"(?<!\d)(\d{2}(?:\.\d+)?)\s*(?:%|percent)", re.IGNORECASE)


def worked_categories(question: str, documents: list[RetrievedChunk]) -> list[tuple[str, str]]:
    """(description, category) for each retrieved category table that applies.

    Empty unless the question gives exactly one score and names a program that
    has a row in a category table.
    """
    scores = {float(s) for s in _SCORE.findall(question)}
    if len(scores) != 1:
        return []
    score = scores.pop()
    asked = program_words(question)

    found: dict[tuple[str, str], str] = {}
    for chunk in documents:
        header: list[str] = []
        for row in table_rows(chunk["text"]):
            if "Category A" in row:
                header = row
                continue
            if not header or len(row) != len(header) or not asked & program_words(row[0]):
                continue
            for name, rule in zip(header[1:], row[1:]):
                if _in_range(score, rule):
                    table = chunk["metadata"]["section"].split(" > ")[-1]
                    found[(table, row[0])] = name.removeprefix("Category ")
                    break
    return [
        (f"{table} | {college} | score {score:g}% is in Category {category}", category)
        for (table, college), category in found.items()
    ]


def wrong_category(question: str, answer: str, documents: list[RetrievedChunk]) -> str:
    """Why the answer's category is wrong, or "" when there is nothing to object to."""
    right = {category for _, category in worked_categories(question, documents)}
    stated = set(re.findall(r"[Cc]ategory[\s*:]+([ABC])\b", answer))
    if right and stated and not right & stated:
        return f"the score gives category {', '.join(sorted(right))}, not {', '.join(sorted(stated))}"
    return ""


def _in_range(score: float, rule: str) -> bool:
    """Read "75% and above", "65% to under 75%" or "under 65%"."""
    if match := re.search(r"(\d+)% to under (\d+)%", rule):
        return float(match[1]) <= score < float(match[2])
    if match := re.search(r"(\d+)% and above", rule):
        return score >= float(match[1])
    if match := re.search(r"under (\d+)%", rule):
        return score < float(match[1])
    return False
