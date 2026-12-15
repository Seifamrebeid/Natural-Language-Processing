from scripts.demo_graph import HOTLINE, numbers


def test_numbers_ignores_separators_and_single_digits() -> None:
    assert numbers("Fees are 5,360 USD in 2 semesters") == {"5360"}


def test_numbers_keeps_scores_and_years() -> None:
    assert numbers("A score of 75% before 13 August 2026") == {"75", "13", "2026"}


def test_hotline_is_a_number_the_prompt_adds() -> None:
    assert HOTLINE in numbers("Please confirm with AASTMT (19838, www.aast.edu).")
