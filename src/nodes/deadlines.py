"""Find dates in an answer that are already over (used by generate).

PROJECT_INSTRUCTIONS.md asks answers to say when a deadline has passed. The
model does not know today's date, so this is done in code and shown as a warning.
"""

import re
from datetime import date

_MONTHS = {name: number for number, name in enumerate(
    "january february march april may june july august september october november december".split(), start=1
)}
# Month names in an Arabic answer, as written in Egypt ("15 يوليو 2026").
_MONTHS |= {name: number for number, names in enumerate((
    "يناير", "فبراير", "مارس", "أبريل ابريل", "مايو", "يونيو", "يوليو", "أغسطس اغسطس",
    "سبتمبر", "أكتوبر اكتوبر", "نوفمبر", "ديسمبر",
), start=1) for name in names.split()}
_MONTH = "(" + "|".join(_MONTHS) + ")"
_DATE = re.compile(
    rf"\b(\d{{1,2}}) {_MONTH},? (\d{{4}})\b|\b{_MONTH} (\d{{1,2}}),? (\d{{4}})\b", re.IGNORECASE
)


def passed_dates(answer: str, today: date, language: str = "en") -> list[str]:
    """One notice per full date before `today`, in the order they appear, in `language`."""
    notices: list[str] = []
    for found in _DATE.finditer(answer):
        day, month, year = found.group(1, 2, 3) if found.group(1) else found.group(5, 4, 6)
        try:
            when = date(int(year), _MONTHS[month.lower()], int(day))
        except ValueError:
            continue  # not a real date, such as 31 June
        written = f"{when.day} {month.capitalize()} {year}"
        notice = f"موعد {written} قد فات." if language == "ar" else f"{written} has already passed."
        if when < today and notice not in notices:
            notices.append(notice)
    return notices
