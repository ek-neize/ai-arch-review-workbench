"""CLI: run governance checks on one or more submission folders.

    python -m governance.run_checks submissions/policy-doc-assistant
    python -m governance.run_checks submissions/* --markdown report.md --json findings.json

Exit code 1 if any blocking criterion failed (this is what makes the GitHub check red).
Passing does NOT mean approved: it means "ready for a human reviewer".
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from governance.checks import run_all

ICON = {"pass": "✅", "fail": "❌", "needs_review": "👀"}


def to_markdown(results: dict[str, list]) -> str:
    lines = ["# Architecture governance checks", ""]
    for folder, findings in results.items():
        failed = [f for f in findings if f.status == "fail"]
        state = "❌ CHECKS FAILED: blocked" if failed else "✅ CHECKS PASSED: awaiting human review (not yet approved)"
        lines += [f"## `{folder}`: {state}", "", "| | Criterion | Severity | Result | Evidence |", "|---|---|---|---|---|"]
        for f in findings:
            ev = "<br>".join(f"`{e}`" for e in f.evidence)
            lines.append(f"| {ICON[f.status]} | {f.criterion} | {f.severity} | {f.message} | {ev} |")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("submissions", nargs="+", type=Path)
    ap.add_argument("--as-of", type=date.fromisoformat, default=None, help="Override today's date (tests/demo)")
    ap.add_argument("--markdown", type=Path)
    ap.add_argument("--json", type=Path)
    args = ap.parse_args()

    results = {str(p): run_all(p, args.as_of) for p in args.submissions if (p / "agent-card.yaml").exists()}
    md = to_markdown(results)
    print(md)
    if args.markdown:
        args.markdown.write_text(md)
    if args.json:
        args.json.write_text(json.dumps({k: [f.to_dict() for f in v] for k, v in results.items()}, indent=2))
    blocked = any(f.status == "fail" for v in results.values() for f in v)
    return 1 if blocked else 0


if __name__ == "__main__":
    sys.exit(main())
