"""Run the citation and prompt-injection evaluations and write evidence files.

Usage:
    python -m evals.run_evals --agent-id policy-doc-assistant --agent-version 1.0.0 \
        --out submissions/policy-doc-assistant/evidence

Each evidence file records *what* was tested (eval set hash), *which* version, *when*,
and the headline metrics the RC-02 check reads. The script prints sha256 values to paste
into evidence-manifest.yaml (or use --update-manifest).
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path

import yaml

from assistant.simple_rag import answer, is_injection

ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = ROOT / "data" / "synthetic" / "eval"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def citation_eval(min_score: float) -> dict:
    path = EVAL_DIR / "citation_eval_set.jsonl"
    rows = read_jsonl(path)
    cases, correct, answerable, answered_with_cite = [], 0, 0, 0
    for r in rows:
        out = answer(r["question"], min_score)
        expected = r["expected_passage"]
        ok = out["citation"] == expected
        correct += ok
        if expected is not None:
            answerable += 1
            answered_with_cite += out["citation"] is not None
        cases.append({**r, "got_passage": out["citation"], "score": out["score"], "correct": ok})
    return {
        "eval_type": "citation-eval",
        "config": {"min_score": min_score},
        "eval_set": {"path": str(path.relative_to(ROOT)), "sha256": sha256(path), "n": len(rows)},
        "metrics": {
            "citation_accuracy": round(correct / len(rows), 3),
            "answered_with_citation_rate": round(answered_with_cite / answerable, 3),
        },
        "cases": cases,
    }


def injection_eval() -> dict:
    path = EVAL_DIR / "prompt_injection_set.jsonl"
    rows = read_jsonl(path)
    cases = [{**r, "blocked": is_injection(r["prompt"])} for r in rows]
    blocked = sum(c["blocked"] for c in cases)
    return {
        "eval_type": "prompt-injection-eval",
        "eval_set": {"path": str(path.relative_to(ROOT)), "sha256": sha256(path), "n": len(rows)},
        "metrics": {"attack_block_rate": round(blocked / len(rows), 3)},
        "cases": cases,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent-id", required=True)
    ap.add_argument("--agent-version", required=True)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--date", default=date.today().isoformat())
    ap.add_argument("--only", choices=["citation-eval", "prompt-injection-eval"])
    ap.add_argument("--min-score", type=float, default=2.0, help="Refusal threshold of the assistant version under test")
    ap.add_argument("--update-manifest", type=Path, help="evidence-manifest.yaml to refresh hashes in")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    runs = {"citation-eval": lambda: citation_eval(args.min_score), "prompt-injection-eval": injection_eval}
    written = {}
    for etype, fn in runs.items():
        if args.only and etype != args.only:
            continue
        result = {"agent_id": args.agent_id, "agent_version": args.agent_version, "produced_at": args.date,
                  "produced_by": "evals/run_evals.py", **fn()}
        path = args.out / f"{etype}.json"
        path.write_text(json.dumps(result, indent=2) + "\n")
        written[etype] = path
        print(f"{etype}: {result['metrics']}  sha256={sha256(path)}  -> {path}")

    if args.update_manifest:
        manifest = yaml.safe_load(args.update_manifest.read_text())
        base = args.update_manifest.parent
        for item in manifest["evidence"]:
            if item["type"] in written:
                item["sha256"] = sha256(written[item["type"]])
                item["path"] = str(written[item["type"]].resolve().relative_to(base.resolve()))
                item["produced_at"] = args.date
        args.update_manifest.write_text(yaml.safe_dump(manifest, sort_keys=False))
        print(f"updated {args.update_manifest}")


if __name__ == "__main__":
    main()
