"""Warnings about dates that are already over."""

from datetime import date

import pytest

from src.nodes.deadlines import passed_dates

TODAY = date(2026, 8, 13)


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("Pay by **17 April 2026** for 10%.", ["17 April 2026 has already passed."]),
        ("Pay by April 17, 2026.", ["17 April 2026 has already passed."]),
        ("17 April 2026, again 17 April 2026, then 9 July 2026.",
         ["17 April 2026 has already passed.", "9 July 2026 has already passed."]),
        ("Full refund until 13 August 2026.", []),  # today still counts
        ("From 14 August 2026.", []),
        ("The 2026-2027 year, renewed in December 2024, not 31 June 2026.", []),
    ],
)
def test_passed_dates(answer: str, expected: list[str]) -> None:
    assert passed_dates(answer, TODAY) == expected
