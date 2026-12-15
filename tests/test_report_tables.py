"""The report tables must repeat the committed measurements, not change them."""

import csv
import json
from pathlib import Path

from scripts.evaluate import fmt, read_cases, summarize
from scripts.report_tables import METRICS, SEEN, groups, report

RUN = Path("results/evaluation/20261215T171850Z_ollama_qwen3-8b")


def _review():
    with (RUN / "ai_review.csv").open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def test_committed_tables_come_from_the_committed_cases():
    expected = report(read_cases(RUN / "cases.csv"), _review(), RUN.name)
    assert (RUN / "report_tables.md").read_text(encoding="utf-8") == expected


def test_summary_json_can_be_rebuilt_from_cases_csv():
    saved = json.loads((RUN / "summary.json").read_text(encoding="utf-8"))
    assert json.loads(json.dumps(summarize(read_cases(RUN / "cases.csv")))) == saved


def test_all_column_matches_summary_json():
    saved = json.loads((RUN / "summary.json").read_text(encoding="utf-8"))
    text = report(read_cases(RUN / "cases.csv"), _review(), RUN.name)
    for label, part, key in METRICS:
        line = next(line for line in text.splitlines() if line.startswith(f"| {label} |"))
        assert line.endswith(f"| {fmt(saved[part][key])} ({saved[part][key]['n']}) |")


def test_groups_split_the_held_out_cases():
    named = groups(read_cases(RUN / "cases.csv"))
    assert {name: len(rows) for name, rows in named.items()} == {
        "Development": 28, "Held-out": 27, "Held-out, seen": 17, "Held-out, unseen": 10, "All": 55}
    assert {row["id"] for row in named["Held-out, seen"]} == SEEN


def test_empty_groups_and_missing_review_are_left_out():
    rows = [row for row in read_cases(RUN / "cases.csv") if row["split"] == "dev"]
    text = report(rows, [], "dev-only")
    assert "Held-out" not in text and "AI review" not in text
