"""Reading Markdown tables: used by retrieval and by the fee check."""

import re

# Words in questions and row labels that do not identify a program.
_COMMON = frozenset(
    "and are branch category college cost country does egypt egyptian fee fees for from "
    "how language much other per program semester student sudan technology the tuition "
    "what with arabic english french alamein".split()
)


def table_rows(text: str) -> list[list[str]]:
    """The cells of every table line, header included, without separator lines."""
    return [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in text.split("\n")
        if line.startswith("|") and not set(line) <= set("|-: ")
    ]


# A program of the Maritime college (programs.md). Its name also matches the rows of the
# Engineering college, which has a separate Marine Engineering program with other fees.
_MARITIME_PROGRAM = re.compile(r"marine engineering technology", re.IGNORECASE)


def program_words(text: str) -> set[str]:
    """The words that can identify a program, such as "law" or "dentistry"."""
    text = _MARITIME_PROGRAM.sub("maritime transport", text)
    return {word for word in re.findall(r"[a-z]{3,}", text.lower()) if word not in _COMMON}


def names_a_row(question: str, text: str) -> bool:
    """True when the question names something that has its own table row in `text`."""
    asked = program_words(question)
    return any(asked & program_words(row[0]) for row in table_rows(text))
