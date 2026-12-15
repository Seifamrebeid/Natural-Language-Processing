"""Builds the report tables of one evaluation run from its saved files. Runs no model.

python -m scripts.report_tables results/evaluation/<folder>

Writes report_tables.md in that folder, using the same summarize() as the run itself.
"""

import csv
import sys
from pathlib import Path

from scripts.evaluate import fmt, read_cases, summarize

# Held-out questions whose text was seen while the tuition lookup was written (DOCS/evaluation/EVALUATION.md).
SEEN = {f"eval-{n:03d}" for n in [*range(1, 11), *range(14, 18), 19, 22, 23]}

METRICS = [
    ("Route accuracy", "routing", "route_accuracy"),
    ("Intent accuracy", "routing", "intent_accuracy"),
    ("Complexity accuracy", "routing", "complexity_accuracy"),
    ("Escalation decision accuracy", "routing", "escalation_accuracy"),
    ("Escalation reason accuracy", "routing", "escalation_reason_accuracy"),
    ("Expected document retrieved", "retrieval", "doc_hit_rate"),
    ("Expected-document recall", "retrieval", "doc_recall"),
    ("Context precision", "retrieval", "context_precision"),
    ("Citation precision", "retrieval", "citation_precision"),
    ("Expected facts found", "faithfulness", "expected_facts_found"),
    ("Grounded (graph's own evaluator)", "faithfulness", "evaluator_grounded"),
    ("Retry frequency", "quality_loop", "retry_frequency"),
    ("HITL completion rate", "hitl", "completion_rate"),
]


def groups(rows: list[dict]) -> dict[str, list[dict]]:
    held = [row for row in rows if row["split"] == "held_out"]
    named = {
        "Development": [row for row in rows if row["split"] == "dev"],
        "Held-out": held,
        "Held-out, seen": [row for row in held if row["id"] in SEEN],
        "Held-out, unseen": [row for row in held if row["id"] not in SEEN],
        "All": rows,
    }
    return {name: members for name, members in named.items() if members}


def table(header: list[str], lines: list[list[str]]) -> list[str]:
    return ["| " + " | ".join(cells) + " |" for cells in [header, ["---"] * len(header), *lines]]


def review_lines(review: list[dict], names: dict[str, list[dict]]) -> list[list[str]]:
    """AI review counts per group. A cell with no judged case is n/a."""
    lines = []
    for label, column in [("Sources relevant (AI review)", "ai_relevant"), ("Answer faithful (AI review)", "ai_faithful")]:
        cells = [label]
        for rows in names.values():
            ids = {row["id"] for row in rows}
            judged = [entry[column] for entry in review if entry["id"] in ids and entry[column]]
            cells.append(f"{judged.count('yes') / len(judged):.0%} ({len(judged)})" if judged else "n/a")
        lines.append(cells)
    return lines


def report(rows: list[dict], review: list[dict], run: str) -> str:
    names = groups(rows)
    summaries = {name: summarize(members) for name, members in names.items()}
    metric_lines = [
        [label, *(f"{fmt(s[part][key])} ({s[part][key]['n']})" for s in summaries.values())]
        for label, part, key in METRICS
    ]
    if review:
        metric_lines += review_lines(review, names)

    latency_lines = []
    for name, summary in summaries.items():
        times = {**summary["latency_s"]["by_expected_route"], "complete workflow": summary["latency_s"]["end_to_end"]}
        latency_lines += [
            [name, route, str(t["n"]), str(t["mean"]), str(t["median"]), str(t["p95"]), str(t["max"])]
            for route, t in times.items()
        ]

    wrong = [
        [row["id"], row["expected_route"], row["route"], row["status"], row["facts_missing"].strip("[]") or "none"]
        for row in rows
        if row["route"] != row["expected_route"] or row["facts_missing"] not in ("", "[]")
    ]
    return "\n".join([
        f"# Report tables for {run}",
        "",
        "Made by `python -m scripts.report_tables` from the files in this folder. Do not edit by hand.",
        "The number in brackets is how many cases were measured.",
        "",
        "## Metrics",
        "",
        *table(["Metric", *(f"{name} ({len(members)})" for name, members in names.items())], metric_lines),
        "",
        "## Latency (seconds), by expected route",
        "",
        *table(["Cases", "Route", "Count", "Mean", "Median", "p95", "Max"], latency_lines),
        "",
        "## Cases with a wrong route or a missing fact",
        "",
        *table(["Case", "Expected route", "Route", "Status", "Facts missing"], wrong),
        "",
    ])


def main(argv: list[str] | None = None) -> None:
    folder = Path((sys.argv[1:] if argv is None else argv)[0])
    review_file = folder / "ai_review.csv"
    review = []
    if review_file.exists():
        with review_file.open(encoding="utf-8-sig", newline="") as file:
            review = list(csv.DictReader(file))
    target = folder / "report_tables.md"
    target.write_text(report(read_cases(folder / "cases.csv"), review, folder.name), encoding="utf-8")
    print(target)


if __name__ == "__main__":
    main()
