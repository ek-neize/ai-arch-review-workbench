"""Seed the SYNTHETIC AI estate catalog for Northbridge Bank (fictional).

Two kinds of synthetic data live here, on purpose:

1. Scenario data (hand-designed): each asset exists to tell one governance story in the demo
   (clean approval, overdue exception, off-pattern endpoint, stale review date, in review).
   Random data would not reliably produce those stories, so these fields are written by hand.
   Checks status and approval status are NOT stored here: they are derived later from live
   checks/open findings and from reviews/decisions/*.yaml (one source of truth per fact).

2. Volume data (seeded random): weekly active users and adoption history only make charts look
   realistic. They come from random.Random(SEED) so every run produces identical numbers.

Run:  python data/synthetic/catalog/seed_catalog.py   -> writes catalog.json next to this file
"""
from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 20261201                 # fixed seed -> reproducible output
AS_OF = date(2026, 12, 1)       # fixed "today" so 'overdue' never changes between runs
OUT = Path(__file__).with_name("catalog.json")

# WAU range by lifecycle stage: assumption chosen to look plausible for an internal tool at a
# ~5,000-employee fictional bank. Not derived from any real bank's figures.
WAU_RANGE = {"proposed": (0, 0), "pilot": (20, 150), "production": (300, 2500), "retired": (0, 0)}

ASSETS = [
    {   # Story: the demo submission. Starts in review; the demo records the approval.
        "agent_id": "policy-doc-assistant", "name": "Policy Document Review Assistant",
        "reference_pattern": "rag-internal-assistant@1.0.0", "lifecycle": "pilot", "risk_tier": "medium",
        "owner_team": "HR Digital", "technical_owner": "Priya Raman", "accountable_executive": "Daniel Okafor",
        "endpoint_id": "mep-gpt-ca-central-01",
        "next_review_date": "2027-11-30",
    },
    {   # Story: the clean, boring, approved asset (what 'good' looks like).
        "agent_id": "it-runbook-helper", "name": "IT Runbook Helper",
        "reference_pattern": "rag-internal-assistant@1.0.0", "lifecycle": "production", "risk_tier": "low",
        "owner_team": "Technology Operations", "technical_owner": "Marc Tremblay", "accountable_executive": "Aisha Bello",
        "endpoint_id": "mep-claude-ca-east-01",
        "next_review_date": "2027-05-15",
    },
    {   # Story: approved WITH a time-limited exception that has now expired (overdue). Demo step 3.
        "agent_id": "complaint-triage-agent", "name": "Complaint Triage Agent",
        "reference_pattern": "classification-agent@0.9.0", "lifecycle": "production", "risk_tier": "high",
        "owner_team": "Client Care Analytics", "technical_owner": "Sofia Chen", "accountable_executive": "Robert Singh",
        "endpoint_id": "mep-oss-llm-onprem-01",
        "next_review_date": "2027-03-01",
    },
    {   # Story: drifted - review date in the past, so RC-05 now fails for an approved asset.
        "agent_id": "product-faq-bot", "name": "Retail Product FAQ Bot",
        "reference_pattern": "rag-internal-assistant@1.0.0", "lifecycle": "pilot", "risk_tier": "low",
        "owner_team": "Retail Digital", "technical_owner": "Liam O'Connor", "accountable_executive": "Grace Kim",
        "endpoint_id": "mep-gpt-ca-central-01",
        "next_review_date": "2026-10-31",
    },
    {   # Story: off-pattern - internal data going to a public sandbox endpoint. Blocked.
        "agent_id": "meeting-notes-summarizer", "name": "Meeting Notes Summarizer",
        "reference_pattern": "rag-internal-assistant@1.0.0", "lifecycle": "proposed", "risk_tier": "medium",
        "owner_team": "Corporate Strategy", "technical_owner": "Noah Williams", "accountable_executive": "Elena Petrova",
        "endpoint_id": "mep-public-sandbox-01",
        "next_review_date": "2027-06-30",
    },
]

FINDINGS = [
    {"finding_id": "F-0031", "agent_id": "complaint-triage-agent", "criterion": "RC-02", "severity": "high",
     "status": "open", "summary": "Prompt-injection evaluation evidence missing for v2.3.0.",
     "evidence_link": "data/synthetic/estate/complaint-triage-agent/evidence-manifest.yaml", "opened": "2026-07-10"},
    {"finding_id": "F-0044", "agent_id": "product-faq-bot", "criterion": "RC-05", "severity": "medium",
     "status": "open", "summary": "next_review_date 2026-10-31 has passed.",
     "evidence_link": "data/synthetic/estate/product-faq-bot/agent-card.yaml", "opened": "2026-11-01"},
    {"finding_id": "F-0047", "agent_id": "meeting-notes-summarizer", "criterion": "RC-01", "severity": "high",
     "status": "open", "summary": "Internal data routed to mep-public-sandbox-01 (ceiling: public).",
     "evidence_link": "data/synthetic/estate/meeting-notes-summarizer/architecture.calm.json", "opened": "2026-11-20"},
    {"finding_id": "F-0048", "agent_id": "meeting-notes-summarizer", "criterion": "RC-02", "severity": "high",
     "status": "open", "summary": "Citation evaluation evidence missing.",
     "evidence_link": "data/synthetic/estate/meeting-notes-summarizer/evidence-manifest.yaml", "opened": "2026-11-20"},
    {"finding_id": "F-0049", "agent_id": "policy-doc-assistant", "criterion": "RC-01", "severity": "high",
     "status": "resolved", "summary": "Internal data routed to unapproved endpoint ext-llm-gateway-us.",
     "evidence_link": "examples/policy-doc-assistant/failing/architecture.calm.json", "opened": "2026-11-27"},
    {"finding_id": "F-0050", "agent_id": "policy-doc-assistant", "criterion": "RC-02", "severity": "high",
     "status": "resolved", "summary": "Citation evaluation evidence missing.",
     "evidence_link": "examples/policy-doc-assistant/failing/evidence-manifest.yaml", "opened": "2026-11-27"},
]

EXCEPTIONS = [
    {"exception_id": "EX-0007", "agent_id": "complaint-triage-agent", "criterion": "RC-02", "finding_id": "F-0031",
     "granted_by": "AI Architecture Review Board (mock)", "granted_on": "2026-07-15", "expires_on": "2026-10-15",
     "remediation_plan": "Run prompt-injection eval on on-prem eval harness once available.",
     "evidence_link": "data/synthetic/estate/complaint-triage-agent/exception-EX-0007.yaml",
     "board_decision": "ARB-2026-009"},
]


def main() -> None:
    rng = random.Random(SEED)
    for a in ASSETS:
        lo, hi = WAU_RANGE[a["lifecycle"]]
        a["weekly_active_users"] = rng.randint(lo, hi)
        # 8 weeks of adoption history: random walk ending at the current WAU
        hist, v = [], a["weekly_active_users"]
        for _ in range(8):
            hist.append(v)
            v = max(0, int(v * rng.uniform(0.80, 0.98)))
        a["wau_history_8w"] = list(reversed(hist))

    for ex in EXCEPTIONS:  # derived field, never hand-typed
        ex["overdue"] = date.fromisoformat(ex["expires_on"]) < AS_OF
        ex["days_overdue"] = max(0, (AS_OF - date.fromisoformat(ex["expires_on"])).days)

    catalog = {"_synthetic": True, "_generator": "data/synthetic/catalog/seed_catalog.py", "seed": SEED,
               "as_of": AS_OF.isoformat(), "assets": ASSETS, "findings": FINDINGS, "exceptions": EXCEPTIONS}
    OUT.write_text(json.dumps(catalog, indent=2) + "\n")
    print(f"wrote {OUT} ({len(ASSETS)} assets, {len(FINDINGS)} findings, {len(EXCEPTIONS)} exceptions)")


if __name__ == "__main__":
    main()
