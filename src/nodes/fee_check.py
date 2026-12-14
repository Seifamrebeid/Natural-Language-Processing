"""A code check on fee amounts, used by the evaluate node.

The model-based evaluator accepts a fee that is somewhere in the documents, even
when it belongs to another program. This check catches that case: if the question
names a program that has a table row, a fee taken from a table must come from
such a row. It does not check the column (category or country group).
"""

import re

from src.schemas import RetrievedChunk

# Words in questions and row labels that do not identify a program.
_COMMON = frozenset(
    "and are branch category college cost country does egypt egyptian fee fees for from "
    "how language much other per program semester student sudan technology the tuition "
    "what with arabic english french alamein".split()
)
# An amount written as money: "6,260 USD", "$6260", "5360 EGP", "800 US dollars".
_AMOUNT = re.compile(r"\$\s?([\d,]{3,})|([\d,]{3,})\**\s?(?:USD|EGP|US dollars)")


# The Aswan branch has its own fees (aswan_branch.md).
_ASWAN = re.compile(r"aswan|south valley|أسوان|اسوان", re.IGNORECASE)


def wrong_branch_amounts(question: str, answer: str, documents: list[RetrievedChunk]) -> list[str]:
    """For an Aswan question, return the fees not found in any Aswan document."""
    if not _ASWAN.search(question):
        return []
    aswan = "\n".join(c["text"] for c in documents if c["metadata"]["doc_id"] == "aswan_branch")
    amounts = [(m.group(1) or m.group(2)).replace(",", "") for m in _AMOUNT.finditer(answer)]
    return [a for a in amounts if not re.search(rf"(?<!\d){a}(?!\d)", aswan)]


def wrong_row_amounts(question: str, answer: str, documents: list[RetrievedChunk]) -> list[str]:
    """Return the fees in `answer` that only appear in rows about something else."""
    rows = [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for chunk in documents
        for line in chunk["text"].split("\n")
        if line.startswith("|") and not set(line) <= set("|-: ")
    ]
    asked = _words(question)
    matching = [row for row in rows if asked & _words(row[0])]
    if not matching:
        return []  # the question names no program that has a row, so nothing to compare

    wrong = []
    for found in _AMOUNT.finditer(answer):
        amount = (found.group(1) or found.group(2)).replace(",", "")
        in_table = any(_has(row, amount) for row in rows)
        if in_table and not any(_has(row, amount) for row in matching):
            wrong.append(amount)
    return wrong


def _words(text: str) -> set[str]:
    return {word for word in re.findall(r"[a-z]{3,}", text.lower()) if word not in _COMMON}


def _has(row: list[str], amount: str) -> bool:
    return any(re.search(rf"(?<!\d){amount}(?!\d)", cell) for cell in row[1:])
