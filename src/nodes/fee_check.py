"""A code check on fee amounts, used by the evaluate node.

The model-based evaluator accepts a fee that is somewhere in the documents, even
when it belongs to another program. This check catches that case: if the question
names a program that has a table row, a fee taken from a table must come from
such a row. The column (category and country group) is checked in tuition.py.
"""

import re

from src.schemas import RetrievedChunk
from src.table_rows import program_words, table_rows

# An amount written as money: "6,260 USD", "$6260", "5360 EGP", "800 US dollars", and in
# an Arabic answer "6260 دولار" or "5360 جنيه".
AMOUNT = re.compile(r"\$\s?([\d,]{3,})|([\d,]{3,})\**\s?(?:USD|EGP|US dollars|دولار|جنيه)")


# The Aswan branch has its own fees (aswan_branch.md).
_ASWAN = re.compile(r"aswan|south valley|أسوان|اسوان", re.IGNORECASE)


def wrong_branch_amounts(question: str, answer: str, documents: list[RetrievedChunk]) -> list[str]:
    """For an Aswan question, return the fees not found in any Aswan document."""
    if not _ASWAN.search(question):
        return []
    aswan = "\n".join(c["text"] for c in documents if c["metadata"]["doc_id"] == "aswan_branch")
    amounts = [(m.group(1) or m.group(2)).replace(",", "") for m in AMOUNT.finditer(answer)]
    return [a for a in amounts if not re.search(rf"(?<!\d){a}(?!\d)", aswan)]


def wrong_row_amounts(question: str, answer: str, documents: list[RetrievedChunk]) -> list[str]:
    """Return the fees in `answer` that only appear in rows about something else."""
    rows = [row for chunk in documents for row in table_rows(chunk["text"])]
    asked = program_words(question)
    matching = [row for row in rows if asked & program_words(row[0])]
    if not matching:
        return []  # the question names no program that has a row, so nothing to compare

    wrong = []
    for found in AMOUNT.finditer(answer):
        amount = (found.group(1) or found.group(2)).replace(",", "")
        in_table = any(_has(row, amount) for row in rows)
        if in_table and not any(_has(row, amount) for row in matching):
            wrong.append(amount)
    return wrong


def _has(row: list[str], amount: str) -> bool:
    return any(re.search(rf"(?<!\d){amount}(?!\d)", cell) for cell in row[1:])
