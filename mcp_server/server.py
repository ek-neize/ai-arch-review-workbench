"""Read-only MCP server over the AI estate read model.

Lets a reviewer ask an AI assistant questions like
  "Which agents have open high-severity findings?"
  "Show me the review status of complaint-triage-agent."
and get answers that link back to the underlying evidence files.

Run (stdio, for Claude Desktop / Claude Code / any MCP client):
    python -m mcp_server.server

Why read-only?  An assistant connected to governance data should never be able to change a finding,
close an exception, or record a decision. Those are accountable human actions with their own CLI
and PR review. Read-only is enforced three ways:
  1. only query tools are registered (no create/update/delete tools exist);
  2. each tool is annotated readOnlyHint=True so clients can show it as safe;
  3. the SQLite connection is opened with mode=ro, so even a bug cannot write.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Literal

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from governance.estate_db import DEFAULT_DB, build, connect_readonly  # noqa: E402

try:  # MCP Python SDK v2
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # MCP Python SDK v1
    from mcp.server.fastmcp import FastMCP as _Server
from mcp.types import ToolAnnotations  # noqa: E402

REPO_URL = os.environ.get("WORKBENCH_REPO_URL", "").rstrip("/")   # e.g. https://github.com/<you>/<repo>/blob/main
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
SEVERITIES = ("high", "medium", "low")

mcp = _Server(
    "ai-governance-workbench",
    instructions=("Read-only access to a FICTIONAL bank's AI estate governance data (synthetic). "
                  "Always cite evidence_link values when answering. You cannot change findings or decisions."),
)


def _link(path: str | None) -> dict | None:
    if not path:
        return None
    return {"path": path, "url": f"{REPO_URL}/{path.split('#')[0]}" if REPO_URL else None,
            "exists_in_repo": (ROOT / path.split("#")[0]).exists()}


def _rows(sql: str, args: tuple = ()) -> list[dict]:
    con = connect_readonly(DEFAULT_DB)
    try:
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()


def list_open_findings_impl(severity: str | None = None, agent_id: str | None = None) -> dict:
    if severity and severity not in SEVERITIES:
        raise ValueError(f"severity must be one of {SEVERITIES}")
    sql = ("SELECT f.finding_id, f.agent_id, a.name AS agent_name, f.criterion, c.title AS criterion_title, "
           "f.severity, f.summary, f.opened, f.evidence_link, f.source, a.technical_owner, a.owner_team, "
           "a.review_status, a.checks_status FROM findings f JOIN assets a USING(agent_id) "
           "LEFT JOIN criteria c ON c.criterion=f.criterion WHERE f.status='open'")
    args: list = []
    if severity:
        sql += " AND f.severity=?"; args.append(severity)
    if agent_id:
        sql += " AND f.agent_id=?"; args.append(agent_id)
    rows = _rows(sql + " ORDER BY CASE f.severity WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END, f.opened", tuple(args))
    for r in rows:
        r["evidence"] = _link(r.pop("evidence_link"))
    as_of = _rows("SELECT value FROM meta WHERE key='as_of'")[0]["value"]
    return {"as_of": as_of, "count": len(rows), "agents": sorted({r["agent_id"] for r in rows}), "findings": rows,
            "note": "Synthetic data for a fictional bank."}


def get_asset_review_impl(agent_id: str) -> dict:
    asset = _rows("SELECT * FROM assets WHERE agent_id=?", (agent_id,))
    if not asset:
        known = [r["agent_id"] for r in _rows("SELECT agent_id FROM assets ORDER BY agent_id")]
        return {"error": f"unknown agent_id '{agent_id}'", "known_agent_ids": known}
    a = asset[0]
    decisions = _rows("SELECT decision_id, decision, decided_on, reviewers, rationale, conditions, file "
                      "FROM decisions WHERE agent_id=? ORDER BY decided_on DESC", (agent_id,))
    for d in decisions:
        d["conditions"] = json.loads(d["conditions"] or "[]")
        d["record"] = _link(d.pop("file"))
    exceptions = _rows("SELECT exception_id, criterion, finding_id, granted_on, expires_on, overdue, days_overdue, "
                       "remediation_plan, board_decision, evidence_link FROM exceptions WHERE agent_id=?", (agent_id,))
    for e in exceptions:
        e["overdue"] = bool(e["overdue"])
        e["evidence"] = _link(e.pop("evidence_link"))
    findings = list_open_findings_impl(agent_id=agent_id)["findings"]
    attention = []
    if any(e["overdue"] for e in exceptions):
        attention.append("Exception overdue: remediation not delivered and exception has expired.")
    if a["review_status"] in ("approved", "approved_with_exception") and a["checks_status"] == "failed":
        attention.append("Approved asset currently fails automated checks.")
    if a["approval_stale"]:
        attention.append("Submission changed after the approval was recorded.")
    return {
        "agent_id": agent_id, "name": a["name"], "reference_pattern": a["reference_pattern"],
        "lifecycle": a["lifecycle"], "risk_tier": a["risk_tier"],
        "ownership": {"owner_team": a["owner_team"], "technical_owner": a["technical_owner"],
                      "accountable_executive": a["accountable_executive"]},
        "checks_status": a["checks_status"], "review_status": a["review_status"],
        "approval_stale": bool(a["approval_stale"]), "next_review_date": a["next_review_date"],
        "needs_attention": attention, "open_findings": findings, "exceptions": exceptions,
        "decisions": decisions, "review_packet": _link(a["review_packet"]),
        "submission": _link(a["submission_path"]),
    }


@mcp.tool(annotations=READ_ONLY)
def list_open_findings(severity: Literal["high", "medium", "low"] | None = None,
                       agent_id: str | None = None) -> dict:
    """List open governance findings across the AI estate, most severe first.

    Each finding includes the failed review criterion, the owning team and technical owner,
    and an evidence link (repo path) the reviewer can open. Filter by severity and/or agent_id.
    Example: severity="high" answers "Which agents have open high-severity findings?"
    """
    return list_open_findings_impl(severity, agent_id)


@mcp.tool(annotations=READ_ONLY)
def get_asset_review(agent_id: str) -> dict:
    """Get the full review picture for one AI asset.

    Returns ownership, automated checks status and board review status (tracked separately),
    open findings, exceptions (with overdue flag and days overdue), board decisions with
    conditions, and links to the review packet, decision records and evidence files.
    """
    return get_asset_review_impl(agent_id)


def main() -> None:
    if "--rebuild" in sys.argv or not DEFAULT_DB.exists():
        build(DEFAULT_DB)
    mcp.run()


if __name__ == "__main__":
    main()
