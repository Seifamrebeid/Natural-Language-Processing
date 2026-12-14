"""Tests for reading the document numbers an answer cites."""

import pytest

from src.nodes.answering import cited_numbers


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
