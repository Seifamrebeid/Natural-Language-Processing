"""Tests for reading the document numbers an answer cites."""

import pytest

from src.nodes.answering import cited_numbers, source_warnings


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("Law is 5005 USD [2].", {2}),
        ("Category A [1] and 5,360 USD [2, 12].", {1, 2, 12}),
        ("Both [3,4].", {3, 4}),
        ("Out of range [99] and [0].", set()),
        ("No citation, only 2026-2027.", set()),
    ],
)
def test_cited_numbers(answer: str, expected: set[int]) -> None:
    assert cited_numbers(answer, 12) == expected


def test_warnings_name_the_section_once_and_flag_preliminary_figures() -> None:
    sources = [
        {"title": "Discounts", "section": "Discounts > Percentages", "needs_confirmation": True},
        {"title": "Tests", "section": "Tests > Minimum scores (2023-2024, preliminary)", "needs_confirmation": False},
        {"title": "Fees", "section": "Fees > Other fees", "needs_confirmation": False},
    ]

    assert source_warnings(sources) == [
        "Needs confirmation: Discounts > Percentages",
        "Older, preliminary figures: Tests > Minimum scores (2023-2024, preliminary)",
    ]
