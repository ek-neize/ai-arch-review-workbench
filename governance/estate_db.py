"""Build the AI estate SQLite *read model* from files in Git.

    python -m governance.estate_db [--as-of 2026-12-01] [--db .estate/estate.sqlite]

Sources of truth (all in Git, all reviewed by PR):
  data/synthetic/catalog/catalog.json  -> assets, historical findings, exceptions, adoption
  submissions/*/                       -> live check results (re-run here, never cached)
  reviews/decisions/*.yaml             -> board decisions (approval status)

SQLite is disposable: delete it and rebuild. The dashboard and MCP server only ever read it.
Two statuses are kept deliberately separate:
  checks_status   - what the machine says now        (passed | failed)
  review_status   - what the board decided           (approved | approved_with_exception | returned | rejected | awaiting_review | blocked)
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import date
from pathlib import Path

import yaml

from governance.checks import ROOT, run_all
from governance.review_packet import submission_digest

DEFAULT_DB = ROOT / ".estate" / "estate.sqlite"
CATALOG = ROOT / "data" / "synthetic" / "catalog" / "catalog.json"

SCHEMA = """
CREATE TABLE assets (
  agent_id TEXT PRIMARY KEY, name TEXT, reference_pattern TEXT, lifecycle TEXT, risk_tier TEXT,
  owner_team TEXT, technical_owner TEXT, accountable_executive TEXT, endpoint_id TEXT,
  next_review_date TEXT, weekly_active_users INTEGER,
  checks_status TEXT, review_status TEXT, last_decision_id TEXT, approval_stale INTEGER,
  submission_path TEXT, review_packet TEXT
);
CREATE TABLE wau_history (agent_id TEXT, week INTEGER, wau INTEGER);
CREATE TABLE findings (
  finding_id TEXT PRIMARY KEY, agent_id TEXT, criterion TEXT, severity TEXT, status TEXT,
  summary TEXT, evidence_link TEXT, opened TEXT, source TEXT
);
CREATE TABLE exceptions (
  exception_id TEXT PRIMARY KEY, agent_id TEXT, criterion TEXT, finding_id TEXT, granted_on TEXT,
  expires_on TEXT, overdue INTEGER, days_overdue INTEGER, remediation_plan TEXT,
  board_decision TEXT, evidence_link TEXT
);
CREATE TABLE decisions (
  decision_id TEXT PRIMARY KEY, agent_id TEXT, agent_version TEXT, decision TEXT, decided_on TEXT,
  reviewers TEXT, rationale TEXT, conditions TEXT, submission_digest TEXT, review_packet TEXT, file TEXT
);
CREATE TABLE criteria (criterion TEXT PRIMARY KEY, title TEXT, severity TEXT, automation TEXT, blocking INTEGER);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
"""


def build(db_path: Path = DEFAULT_DB, as_of: date | None = None, submissions_dir: Path | None = None,
          decisions_dir: Path | None = None) -> Path:
    as_of = as_of or date.today()
    catalog = json.loads(CATALOG.read_text())
    criteria = yaml.safe_load((ROOT / "standards" / "review-criteria.yaml").read_text())["criteria"]
    blocking = {c["id"] for c in criteria if c["blocking"]} | {"SCHEMA"}

    db_path.parent.mkdir(parents=True, exist_ok=True)
    db_path.unlink(missing_ok=True)
    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA)

    con.executemany("INSERT INTO criteria VALUES (?,?,?,?,?)",
                    [(c["id"], c["title"], c["severity"], c["automation"], int(c["blocking"])) for c in criteria])

    # 1. historical findings + exceptions from the registry export
    for f in catalog["findings"]:
        con.execute("INSERT INTO findings VALUES (?,?,?,?,?,?,?,?,?)",
                    (f["finding_id"], f["agent_id"], f["criterion"], f["severity"], f["status"], f["summary"],
                     f["evidence_link"], f["opened"], "registry"))
    for e in catalog["exceptions"]:
        exp = date.fromisoformat(e["expires_on"])
        con.execute("INSERT INTO exceptions VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (e["exception_id"], e["agent_id"], e["criterion"], e["finding_id"], e["granted_on"],
                     e["expires_on"], int(exp < as_of), max(0, (as_of - exp).days), e["remediation_plan"],
                     e["board_decision"], e.get("evidence_link")))

    # 2. decisions (latest per asset wins)
    latest: dict[str, dict] = {}
    for p in sorted((decisions_dir or ROOT / "reviews" / "decisions").glob("*.yaml")):
        d = yaml.safe_load(p.read_text())
        bound = d.get("bound_to") or {}
        con.execute("INSERT INTO decisions VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (d["decision_id"], d["agent_id"], d["agent_version"], d["decision"], d["decided_on"],
                     "; ".join(d["reviewers"]), d["rationale"].strip(), json.dumps(d.get("conditions", [])),
                     bound.get("submission_digest"), bound.get("review_packet"),
                     str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)))
        key = (d["decided_on"], d["decision_id"])          # decision_id breaks same-day ties
        cur = latest.get(d["agent_id"])
        if cur is None or key > (cur["decided_on"], cur["decision_id"]):
            latest[d["agent_id"]] = d

    # 3. assets: live checks where a submission exists, otherwise derive from open blocking findings
    for a in catalog["assets"]:
        aid = a["agent_id"]
        sub = (submissions_dir or ROOT / "submissions") / aid
        packet = None
        if (sub / "agent-card.yaml").exists():
            live = run_all(sub, as_of)
            failed = [f for f in live if f.status == "fail"]
            checks = "failed" if failed else "passed"
            for i, f in enumerate(failed, 1):
                con.execute("INSERT INTO findings VALUES (?,?,?,?,?,?,?,?,?)",
                            (f"CI-{aid}-{i:02d}", aid, f.criterion, f.severity, "open", f.message,
                             f.evidence[0] if f.evidence else None, as_of.isoformat(), "ci"))
            digest = submission_digest(sub)
            sub_path = str(sub.relative_to(ROOT)) if sub.is_relative_to(ROOT) else str(sub)
        else:
            open_blocking = con.execute(
                "SELECT COUNT(*) FROM findings WHERE agent_id=? AND status='open' AND criterion IN (%s)"
                % ",".join("?" * len(blocking)), (aid, *blocking)).fetchone()[0]
            checks = "failed" if open_blocking else "passed"
            digest, sub_path = None, None

        d = latest.get(aid)
        if d:
            review = d["decision"]
            stale = int(bool(digest and (d.get("bound_to") or {}).get("submission_digest") not in (None, digest)))
            packet = (d.get("bound_to") or {}).get("review_packet")
        else:
            review = "awaiting_review" if checks == "passed" else "blocked"
            stale = 0
        con.execute("INSERT INTO assets VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (aid, a["name"], a["reference_pattern"], a["lifecycle"], a["risk_tier"], a["owner_team"],
                     a["technical_owner"], a["accountable_executive"], a["endpoint_id"], a["next_review_date"],
                     a["weekly_active_users"], checks, review, d["decision_id"] if d else None, stale,
                     sub_path, packet))
        con.executemany("INSERT INTO wau_history VALUES (?,?,?)",
                        [(aid, w, v) for w, v in enumerate(a["wau_history_8w"], 1)])

    con.executemany("INSERT INTO meta VALUES (?,?)", [("as_of", as_of.isoformat()), ("synthetic", "true")])
    con.commit()
    con.close()
    return db_path


def connect_readonly(db_path: Path = DEFAULT_DB) -> sqlite3.Connection:
    """Read-only connection: SQLite itself rejects writes (used by dashboard and MCP server)."""
    if not db_path.exists():
        build(db_path)
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    ap.add_argument("--as-of", type=date.fromisoformat)
    a = ap.parse_args()
    path = build(a.db, a.as_of)
    con = connect_readonly(path)
    for r in con.execute("SELECT agent_id, checks_status, review_status, approval_stale FROM assets"):
        print(dict(r))
    print(f"built {path}")


if __name__ == "__main__":
    main()
