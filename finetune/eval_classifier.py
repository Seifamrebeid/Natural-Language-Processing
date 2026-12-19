"""Measure the classifier on the labeled test questions, before and after LoRA.

    python -m finetune.eval_classifier --out results/peft/base.json
    python -m finetune.eval_classifier --adapter finetune/adapter --out results/peft/lora.json

Apple Silicon only (mlx-lm). Both runs use the same model, the same system
prompt as the app and greedy decoding, so the adapter is the only difference.
A reply that is not valid JSON counts as wrong for every check.
"""

import argparse
import json
import statistics
import time
from pathlib import Path

from src.prompts import templates

ROOT = Path(__file__).resolve().parent.parent
MODEL = "mlx-community/Qwen2.5-1.5B-Instruct-4bit"
CASE_FILES = (ROOT / "data" / "sample_queries.json", ROOT / "data" / "evaluation" / "held_out.json")


def parse(reply: str) -> dict:
    """The first JSON object in the reply, or {} when there is none."""
    start = reply.find("{")
    if start < 0:
        return {}
    try:
        value, _ = json.JSONDecoder().raw_decode(reply[start:])
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def score(case: dict, reply: str) -> dict:
    got = parse(reply)
    hints = got.get("doc_hints")
    hints = set(h for h in hints if isinstance(h, str)) if isinstance(hints, list) else set()
    expected_docs = set(case["expected_doc_ids"])
    escalating = case["expected_intent"] == "escalation"
    return {
        "id": case["id"], "split": case["split"], "question": case["question"], "reply": reply,
        "valid_json": bool(got),
        "intent_ok": got.get("intent") == case["expected_intent"],
        "complexity_ok": got.get("complexity") == case["expected_complexity"],
        # None: the check does not apply to this case.
        "reason_ok": got.get("escalation_reason") == case["escalation_reason"] if escalating else None,
        "hint_recall": len(hints & expected_docs) / len(expected_docs) if expected_docs else None,
    }


def summarise(rows: list[dict]) -> dict:
    out = {"cases": len(rows)}
    for key in ("valid_json", "intent_ok", "complexity_ok", "reason_ok", "hint_recall", "seconds"):
        values = [row[key] for row in rows if row.get(key) is not None]
        out[key] = {"value": round(statistics.fmean(values), 3) if values else None, "n": len(values)}
    return out


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--adapter", help="folder with the trained LoRA adapter")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    from mlx_lm import generate, load  # imported here so tests run without mlx

    model, tokenizer = load(MODEL, adapter_path=args.adapter)
    cases = [c for path in CASE_FILES for c in json.loads(path.read_text(encoding="utf-8"))]
    rows = []
    for case in cases:
        prompt = tokenizer.apply_chat_template(
            [{"role": "system", "content": templates.CLASSIFY},
             {"role": "user", "content": templates.data_block("question", case["question"])}],
            add_generation_prompt=True,
        )
        started = time.perf_counter()
        reply = generate(model, tokenizer, prompt=prompt, max_tokens=120)
        rows.append({**score(case, reply), "seconds": round(time.perf_counter() - started, 3)})

    result = {
        "model": MODEL,
        "adapter": args.adapter,
        "summary": {split: summarise([r for r in rows if split in ("all", r["split"])])
                    for split in ("all", "dev", "held_out")},
        "cases": rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
