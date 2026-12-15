"""Task 14: run the labeled test set against the real model and record the measurements.

    python -m scripts.evaluate                       # dev cases only (use while tuning)
    python -m scripts.evaluate --split all           # final run: dev + held-out cases
    python -m scripts.evaluate summarize results/evaluation/<run>   # recompute after manual judgments

Needs Ollama running and the index built (or LLM_PROVIDER=gemini with a key).
Each run writes a new folder under results/evaluation/ and never overwrites an
earlier one:

    run.json      model, settings, git commit, case files and their hashes
    cases.csv     one row per case: every automatic check, latency, and empty
                  manual_* columns for the team's own judgments
    summary.json  the metrics below, computed from cases.csv
    summary.md    the same metrics as tables for the report

How each metric is calculated is in DOCS/evaluation/EVALUATION.md. Nothing here
estimates or fills in a number: a metric with no cases to measure is reported
as "n/a", and the manual columns stay empty until a person fills them.
"""

import argparse
import csv
import hashlib
import json
import platform
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from src.config import PROJECT_ROOT, Settings, load_settings
from src.graph import workflow
from src.schemas import ReviewAction, UserRole, WorkflowStatus

DEV_CASES = PROJECT_ROOT / "data" / "sample_queries.json"
HELD_OUT_CASES = PROJECT_ROOT / "data" / "evaluation" / "held_out.json"
RESULTS_DIR = PROJECT_ROOT / "results" / "evaluation"
FINISHED_BY_REVIEW = {WorkflowStatus.RESOLVED_BY_REVIEWER, WorkflowStatus.DECLINED}
MANUAL_COLUMNS = ("manual_faithful", "manual_relevant", "manual_note")

COLUMNS = (
    "id", "split", "question", "expected_route", "route", "route_ok",
    "expected_intent", "intent", "intent_ok", "expected_complexity", "complexity", "complexity_ok",
    "should_escalate", "escalated", "escalation_ok", "expected_reason", "reason", "reason_ok",
    "status", "error",
    "expected_doc_ids", "retrieved_doc_ids", "cited_doc_ids", "doc_hit", "doc_recall",
    "context_precision", "citation_precision",
    "expected_facts", "facts_found", "facts_missing", "evaluator_score", "evaluator_grounded",
    "evaluator_relevant", "retry_count", "refined_queries",
    "review_action", "status_after_review", "hitl_completed",
    "latency_s", "resume_latency_s", "node_ms", "answer",
    *MANUAL_COLUMNS,
)


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------


def has_fact(fact: str, answer: str) -> bool:
    """Same rule as scripts/check_graph.py: every number must appear; otherwise the words must."""
    import re

    answer = re.sub(r"(?<=\d),(?=\d)", "", answer).replace("*", "").lower()
    numbers = re.findall(r"\d+%?", fact)
    if numbers:
        return all(re.search(rf"(?<!\d){n}(?!\d)", answer) for n in numbers)  # 600 is not in 6000
    return re.search(rf"\b{re.escape(fact.lower())}\b", answer) is not None


def ratio(part: int, whole: int) -> float | None:
    return round(part / whole, 3) if whole else None


def review_decision(result: dict) -> dict:
    """The scripted reviewer: approve a draft when allowed, otherwise reject.

    It only checks that a paused run can be finished; it is not a judgment of
    the draft. Real reviewer decisions are part of the UI demo (Task 13).
    """
    allowed = result["review"]["allowed_actions"]
    action = ReviewAction.APPROVE if result["draft_answer"] and ReviewAction.APPROVE in allowed else ReviewAction.REJECT
    return {"action": action, "reviewer_role": UserRole.REVIEWER, "note": "scripted evaluation decision"}


def evaluate_case(case: dict, graph, thread_id: str) -> dict:
    started = time.perf_counter()
    result = workflow.run({"question": case["question"], "thread_id": thread_id, "user_role": "applicant"}, graph)
    latency = time.perf_counter() - started

    # The applicant view hides the draft while a review is pending; the reviewer view shows it.
    reviewer_view = workflow.get_result(thread_id, UserRole.REVIEWER, graph)
    documents = graph.get_state({"configurable": {"thread_id": thread_id}}).values.get("documents") or []
    retrieved = sorted({chunk["metadata"]["doc_id"] for chunk in documents})
    cited = sorted({source["doc_id"] for source in result["sources"]})
    expected_docs = case["expected_doc_ids"]
    text = result["answer"] or reviewer_view["draft_answer"]
    found = [fact for fact in case["expected_facts"] if has_fact(fact, text)]
    evaluation = result["evaluation"] or {}
    escalated = result["status"] == WorkflowStatus.AWAITING_REVIEW
    reason = result["review"]["reason"]

    row = {
        "id": case["id"], "split": case["split"], "question": case["question"],
        "expected_route": case["expected_route"], "route": result["route"] or "",
        "route_ok": result["route"] == case["expected_route"],
        "expected_intent": case["expected_intent"], "intent": result["intent"] or "",
        "intent_ok": result["intent"] == case["expected_intent"],
        "expected_complexity": case["expected_complexity"], "complexity": result["complexity"] or "",
        "complexity_ok": result["complexity"] == case["expected_complexity"],
        "should_escalate": case["should_escalate"], "escalated": escalated,
        "escalation_ok": escalated == case["should_escalate"],
        "expected_reason": case["escalation_reason"] or "", "reason": reason or "",
        "reason_ok": (reason == case["escalation_reason"]) if case["should_escalate"] and escalated else "",
        "status": result["status"], "error": result["error"] or "",
        "expected_doc_ids": expected_docs, "retrieved_doc_ids": retrieved, "cited_doc_ids": cited,
        "doc_hit": bool(set(expected_docs) & set(retrieved)) if expected_docs else "",
        "doc_recall": ratio(len(set(expected_docs) & set(retrieved)), len(expected_docs)) if expected_docs else "",
        "context_precision": (ratio(sum(c["metadata"]["doc_id"] in expected_docs for c in documents), len(documents))
                              if expected_docs and documents else ""),
        "citation_precision": ratio(len(set(cited) & set(expected_docs)), len(cited)) if expected_docs and cited else "",
        "expected_facts": case["expected_facts"],
        "facts_found": ratio(len(found), len(case["expected_facts"])) if case["expected_facts"] else "",
        "facts_missing": [fact for fact in case["expected_facts"] if fact not in found],
        "evaluator_score": evaluation.get("score", ""), "evaluator_grounded": evaluation.get("grounded", ""),
        "evaluator_relevant": evaluation.get("retrieval_relevant", ""),
        "retry_count": result["retry_count"], "refined_queries": result["refined_queries"],
        "review_action": "", "status_after_review": "", "hitl_completed": "",
        "latency_s": round(latency, 3), "resume_latency_s": "",
        "node_ms": {step["node"]: round(step["duration_ms"]) for step in result["history"]},
        "answer": " ".join(text.split()),
        **{column: "" for column in MANUAL_COLUMNS},
    }

    if escalated:
        decision = review_decision(reviewer_view)
        started = time.perf_counter()
        try:
            after = workflow.resume(thread_id, decision, graph)
            row["status_after_review"] = after["status"]
            row["hitl_completed"] = after["status"] in FINISHED_BY_REVIEW
        except Exception as exc:  # recorded as a failure, never hidden
            row["status_after_review"] = f"failed: {type(exc).__name__}"
            row["hitl_completed"] = False
        row["review_action"] = decision["action"]
        row["resume_latency_s"] = round(time.perf_counter() - started, 3)
    return row


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


def _truthy(value) -> bool | None:
    """Reads a check from a row or from cases.csv; '' (not applicable) is None."""
    if value in ("", None):
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("true", "yes", "y", "1"):
        return True
    if text in ("false", "no", "n", "0"):
        return False
    return None


def _number(value) -> float | None:
    if value in ("", None):
        return None
    return float(value)


def share(rows: list[dict], column: str) -> dict:
    values = [v for v in (_truthy(row[column]) for row in rows) if v is not None]
    return {"value": ratio(sum(values), len(values)), "n": len(values)}


def mean(rows: list[dict], column: str) -> dict:
    values = [v for v in (_number(row[column]) for row in rows) if v is not None]
    return {"value": round(statistics.fmean(values), 3) if values else None, "n": len(values)}


def latency(values: list[float]) -> dict:
    if not values:
        return {"n": 0, "mean": None, "median": None, "p95": None, "max": None}
    ordered = sorted(values)
    p95 = ordered[min(len(ordered) - 1, round(0.95 * (len(ordered) - 1)))]
    return {"n": len(values), "mean": round(statistics.fmean(values), 2), "median": round(statistics.median(values), 2),
            "p95": round(p95, 2), "max": round(ordered[-1], 2)}


def summarize(rows: list[dict]) -> dict:
    retrieval = [row for row in rows if row["expected_route"] == "retrieve"]
    escalated = [row for row in rows if _truthy(row["escalated"])]
    answered_retrieval = [row for row in retrieval if row["status"] == WorkflowStatus.ANSWERED]
    by_route: dict[str, list[float]] = {}
    for row in rows:
        by_route.setdefault(row["expected_route"], []).append(float(row["latency_s"]))
    retries = [int(row["retry_count"]) for row in retrieval]
    return {
        "cases": len(rows),
        "splits": {split: sum(row["split"] == split for row in rows) for split in sorted({r["split"] for r in rows})},
        "errors": sum(row["status"] == WorkflowStatus.ERROR for row in rows),
        "routing": {
            "route_accuracy": share(rows, "route_ok"),
            "intent_accuracy": share(rows, "intent_ok"),
            "complexity_accuracy": share(rows, "complexity_ok"),
            "escalation_accuracy": share(rows, "escalation_ok"),
            "escalation_reason_accuracy": share(rows, "reason_ok"),
        },
        "retrieval": {
            "doc_hit_rate": share(rows, "doc_hit"),
            "doc_recall": mean(rows, "doc_recall"),
            "context_precision": mean(rows, "context_precision"),
            "citation_precision": mean(rows, "citation_precision"),
            "manual_relevant": share(rows, "manual_relevant"),
        },
        "faithfulness": {
            "expected_facts_found": mean(rows, "facts_found"),
            "evaluator_grounded": share(answered_retrieval, "evaluator_grounded"),
            "manual_faithful": share(rows, "manual_faithful"),
        },
        "quality_loop": {
            "retrieval_cases": len(retrieval),
            "retry_frequency": {"value": ratio(sum(r > 0 for r in retries), len(retries)), "n": len(retries)},
            "mean_retries": {"value": round(statistics.fmean(retries), 2) if retries else None, "n": len(retries)},
            "retry_distribution": {str(k): retries.count(k) for k in sorted(set(retries))},
        },
        "hitl": {
            "escalated": len(escalated),
            "completion_rate": share(escalated, "hitl_completed"),
            "resume_latency_s": latency([float(r["resume_latency_s"]) for r in escalated if r["resume_latency_s"] != ""]),
        },
        "latency_s": {
            "end_to_end": latency([float(row["latency_s"]) for row in rows]),
            "by_expected_route": {route: latency(values) for route, values in sorted(by_route.items())},
        },
    }


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------


def load_cases(split: str) -> list[dict]:
    cases = []
    if split in ("dev", "all"):
        cases += json.loads(DEV_CASES.read_text(encoding="utf-8"))
    if split in ("held_out", "all"):
        cases += json.loads(HELD_OUT_CASES.read_text(encoding="utf-8"))
    ids = [case["id"] for case in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("Case ids must be unique across the test files")
    return cases


def git_commit() -> str:
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=PROJECT_ROOT, capture_output=True, text=True,
                                check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "src", "data", "scripts"], cwd=PROJECT_ROOT,
                               capture_output=True, text=True, check=True).stdout.strip()
        return commit + ("-dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def sha256(path: Path) -> str:
    # Git on Windows checks files out with CRLF; hash the committed (LF) form so runs can be compared.
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def run_metadata(settings: Settings, split: str, model: str, started: str) -> dict:
    files = [p for p, s in ((DEV_CASES, "dev"), (HELD_OUT_CASES, "held_out")) if split in (s, "all")]
    return {
        "started_utc": started,
        "model": model,
        "provider": settings.llm_provider,
        "embedding_model": settings.embedding_model,
        "settings": {"top_k": settings.top_k, "retrieval_min_score": settings.retrieval_min_score,
                     "quality_threshold": settings.quality_threshold, "max_retries": settings.max_retries,
                     "chunk_size": settings.chunk_size, "chunk_overlap": settings.chunk_overlap},
        "git_commit": git_commit(),
        "python": platform.python_version(),
        "machine": f"{platform.system()} {platform.machine()}",
        "split": split,
        "case_files": {p.relative_to(PROJECT_ROOT).as_posix(): sha256(p) for p in files},
    }


def write_cases(rows: list[dict], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
                             for k, v in row.items()})


def read_cases(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def fmt(metric: dict) -> str:
    value = metric["value"]
    return "n/a" if value is None else f"{value:.0%}" if value <= 1 else f"{value}"


def summary_markdown(summary: dict, meta: dict) -> str:
    r, q, f, h = summary["retrieval"], summary["quality_loop"], summary["faithfulness"], summary["hitl"]
    lines = [
        f"# Evaluation run {meta['started_utc']}",
        "",
        f"Model `{meta['model']}` ({meta['provider']}), embeddings `{meta['embedding_model']}`, "
        f"commit `{meta['git_commit']}`, {summary['cases']} cases {summary['splits']}, {summary['errors']} errors.",
        "",
        "| Metric | Value | Cases measured |",
        "|---|---|---|",
    ]
    rows = [
        ("Route accuracy", summary["routing"]["route_accuracy"]),
        ("Intent accuracy", summary["routing"]["intent_accuracy"]),
        ("Complexity accuracy", summary["routing"]["complexity_accuracy"]),
        ("Escalation decision accuracy", summary["routing"]["escalation_accuracy"]),
        ("Escalation reason accuracy", summary["routing"]["escalation_reason_accuracy"]),
        ("Retrieval: expected doc retrieved (hit rate)", r["doc_hit_rate"]),
        ("Retrieval: expected-doc recall", r["doc_recall"]),
        ("Retrieval: context precision", r["context_precision"]),
        ("Citation precision", r["citation_precision"]),
        ("Retrieval relevant (manual)", r["manual_relevant"]),
        ("Expected facts found in answer", f["expected_facts_found"]),
        ("Grounded according to the evaluator node", f["evaluator_grounded"]),
        ("Faithful (manual)", f["manual_faithful"]),
        ("Retry frequency (retrieval cases with 1+ retry)", q["retry_frequency"]),
        ("HITL completion rate", h["completion_rate"]),
    ]
    lines += [f"| {name} | {fmt(metric)} | {metric['n']} |" for name, metric in rows]
    lines += ["", f"Mean retries per retrieval case: {q['mean_retries']['value']}; "
              f"distribution {q['retry_distribution']}.", "",
              "## Latency (seconds)", "", "| Route | Cases | Mean | Median | p95 | Max |", "|---|---|---|---|---|---|"]
    latencies = {**summary["latency_s"]["by_expected_route"], "complete workflow (all cases)":
                 summary["latency_s"]["end_to_end"], "resume after review": h["resume_latency_s"]}
    for name, stats in latencies.items():
        lines.append(f"| {name} | {stats['n']} | {stats['mean']} | {stats['median']} | {stats['p95']} | {stats['max']} |")
    lines += ["", "n/a means no case measured it (for example, manual columns not filled yet). "
              "Methods: DOCS/evaluation/EVALUATION.md.", ""]
    return "\n".join(lines)


def write_summary(folder: Path, rows: list[dict], meta: dict) -> dict:
    summary = summarize(rows)
    (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    (folder / "summary.md").write_text(summary_markdown(summary, meta), encoding="utf-8")
    return summary


def evaluate(cases: list[dict], graph, settings: Settings, model: str, split: str, out_dir: Path) -> Path:
    """Runs every case once and writes a new results folder. Returns the folder."""
    started = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    folder = out_dir / f"{started}_{settings.llm_provider}_{model.replace(':', '-').replace('/', '-')}"
    folder.mkdir(parents=True, exist_ok=False)
    meta = run_metadata(settings, split, model, started)
    (folder / "run.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    rows = []
    for number, case in enumerate(cases, 1):
        row = evaluate_case(case, graph, f"eval-{started}-{case['id']}")
        rows.append(row)
        print(f"[{number}/{len(cases)}] {case['id']} route={row['route']} ok={row['route_ok']} "
              f"status={row['status']} retries={row['retry_count']} {row['latency_s']}s", flush=True)
    write_cases(rows, folder / "cases.csv")
    write_summary(folder, read_cases(folder / "cases.csv"), meta)
    return folder


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command")
    again = sub.add_parser("summarize", help="recompute summary files from an edited cases.csv")
    again.add_argument("folder", type=Path)
    parser.add_argument("--split", choices=("dev", "held_out", "all"), default="dev")
    parser.add_argument("--out", type=Path, default=RESULTS_DIR)
    args = parser.parse_args(argv)

    if args.command == "summarize":
        meta = json.loads((args.folder / "run.json").read_text(encoding="utf-8"))
        summary = write_summary(args.folder, read_cases(args.folder / "cases.csv"), meta)
        print(json.dumps(summary, indent=2))
        return

    settings = load_settings()
    model = settings.llm_model if settings.llm_provider == "ollama" else settings.gemini_model
    folder = evaluate(load_cases(args.split), workflow.build_graph(settings=settings), settings, model,
                      args.split, args.out)
    print(f"\nResults: {folder.relative_to(PROJECT_ROOT) if folder.is_relative_to(PROJECT_ROOT) else folder}")
    print((folder / "summary.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    sys.exit(main())
