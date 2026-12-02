"""Record a (mock) Architecture Review Board decision as a YAML file in reviews/decisions/.

    python -m governance.record_decision submissions/policy-doc-assistant \
        --decision approved --decision-id ARB-2026-014 --decided-on 2026-12-01 \
        --reviewer "A. Reviewer (AI Architecture)" --reviewer "S. Analyst (Security)" \
        --rationale "..." --condition "..." --answer "1=..."

Guardrails (the pipeline enforces the *rules* of decision-making, the human makes the decision):
  * 'approved' is refused while any blocking check fails.
  * 'approved_with_exception' needs --exception-id and --exception-expires <= 90 days out,
    and records which criteria it waives.
  * every decision binds to the review packet and the submission digest it was made on.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from datetime import date
from pathlib import Path

import yaml

from governance.checks import ROOT, Submission, run_all
from governance.review_packet import build_packet

DECISION_DIR = ROOT / "reviews" / "decisions"
DECISIONS = ["approved", "approved_with_exception", "returned", "rejected"]
MAX_EXCEPTION_DAYS = 90


class DecisionRefused(Exception):
    pass


def record(folder: Path, decision: str, decision_id: str, decided_on: date, reviewers: list[str], rationale: str,
           conditions: list[str] | None = None, answers: list[str] | None = None,
           exception_id: str | None = None, exception_expires: date | None = None,
           out_dir: Path = DECISION_DIR, packet_dir: Path | None = None) -> Path:
    if decision not in DECISIONS:
        raise DecisionRefused(f"decision must be one of {DECISIONS}")
    if not reviewers:
        raise DecisionRefused("at least one named reviewer is required")
    s = Submission.load(folder)
    findings = run_all(folder, decided_on)
    failed = sorted({f.criterion for f in findings if f.status == "fail"})

    if decision == "approved" and failed:
        raise DecisionRefused(f"cannot approve: blocking checks failed {failed}. "
                              "Use 'returned', or 'approved_with_exception' with an exception.")
    if decision == "approved_with_exception":
        if not failed:
            raise DecisionRefused("no failing criteria to waive; use 'approved'")
        if not (exception_id and exception_expires):
            raise DecisionRefused("approved_with_exception needs --exception-id and --exception-expires")
        if (exception_expires - decided_on).days > MAX_EXCEPTION_DAYS or exception_expires <= decided_on:
            raise DecisionRefused(f"exception must expire within 1..{MAX_EXCEPTION_DAYS} days of the decision")

    packet, digest = build_packet(folder, decided_on, packet_dir or ROOT / "reviews" / "packets")
    rec = {
        "decision_id": decision_id,
        "agent_id": s.card["agent_id"],
        "agent_version": s.card["version"],
        "decision": decision,
        "decided_on": decided_on.isoformat(),
        "reviewers": reviewers,
        "rationale": rationale,
        "conditions": conditions or [],
        "reviewer_answers": answers or [],
        "waived_criteria": failed if decision == "approved_with_exception" else [],
        "exception": ({"exception_id": exception_id, "expires_on": exception_expires.isoformat()}
                      if decision == "approved_with_exception" else None),
        "bound_to": {
            "submission_digest": digest,
            "review_packet": str(packet.relative_to(ROOT)) if packet.is_relative_to(ROOT) else str(packet),
            "review_packet_sha256": hashlib.sha256(packet.read_bytes()).hexdigest(),
        },
        "checks_at_decision": {f.criterion: f.status for f in findings if f.status != "needs_review"},
        "_synthetic": "Mock board decision for a fictional bank.",
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{decision_id}.yaml"
    out.write_text(yaml.safe_dump(rec, sort_keys=False, allow_unicode=True))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("submission", type=Path)
    ap.add_argument("--decision", required=True, choices=DECISIONS)
    ap.add_argument("--decision-id", required=True)
    ap.add_argument("--decided-on", type=date.fromisoformat, default=date.today())
    ap.add_argument("--reviewer", action="append", default=[])
    ap.add_argument("--rationale", required=True)
    ap.add_argument("--condition", action="append", default=[])
    ap.add_argument("--answer", action="append", default=[], help="Answer to a packet question, e.g. '3=Accepted: ...'")
    ap.add_argument("--exception-id")
    ap.add_argument("--exception-expires", type=date.fromisoformat)
    a = ap.parse_args()
    try:
        out = record(a.submission, a.decision, a.decision_id, a.decided_on, a.reviewer, a.rationale,
                     a.condition, a.answer, a.exception_id, a.exception_expires)
    except DecisionRefused as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    print(f"recorded {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
