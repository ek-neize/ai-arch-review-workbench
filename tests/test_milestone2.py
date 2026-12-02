"""Milestone 2: review packet, decision guardrails, estate read model, MCP tools."""
import shutil
import sqlite3
from datetime import date
from pathlib import Path

import pytest
import yaml

from governance import estate_db
from governance.record_decision import DecisionRefused, record
from governance.review_packet import build_packet

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples" / "policy-doc-assistant"
AS_OF = date(2026, 12, 1)


# ---------------------------------------------------------------- review packet
def test_packet_for_passing_submission(tmp_path):
    out, digest = build_packet(EX / "passing", AS_OF, tmp_path)
    text = out.read_text()
    assert "```mermaid" in text and "==>" in text            # diagram with boundary-crossing arrow
    assert "Q13" in text                                      # the real eval miss becomes a reviewer question
    assert "APPROVE, subject to reviewer judgment" in text
    assert len(digest) == 64


def test_packet_for_failing_submission_proposes_return(tmp_path):
    text = build_packet(EX / "failing", AS_OF, tmp_path)[0].read_text()
    assert "RETURN TO TEAM" in text and "RC-01" in text and "RC-02" in text


# ---------------------------------------------------------------- decision guardrails
def _rec(folder, tmp_path, **kw):
    base = dict(decision_id="ARB-T", decided_on=AS_OF, reviewers=["R"], rationale="r",
                out_dir=tmp_path / "d", packet_dir=tmp_path / "p")
    base.update(kw)
    return record(folder, **base)


def test_cannot_approve_failing_submission(tmp_path):
    with pytest.raises(DecisionRefused, match="cannot approve"):
        _rec(EX / "failing", tmp_path, decision="approved")


def test_exception_longer_than_90_days_refused(tmp_path):
    with pytest.raises(DecisionRefused, match="90"):
        _rec(EX / "failing", tmp_path, decision="approved_with_exception",
             exception_id="EX-T", exception_expires=date(2027, 6, 1))


def test_exception_records_waived_criteria(tmp_path):
    out = _rec(EX / "failing", tmp_path, decision="approved_with_exception",
               exception_id="EX-T", exception_expires=date(2027, 1, 15))
    rec = yaml.safe_load(out.read_text())
    assert rec["waived_criteria"] == ["RC-01", "RC-02"]
    assert rec["bound_to"]["submission_digest"]


def test_decision_needs_a_named_reviewer(tmp_path):
    with pytest.raises(DecisionRefused, match="reviewer"):
        _rec(EX / "passing", tmp_path, decision="approved", reviewers=[])


# ---------------------------------------------------------------- estate read model
@pytest.fixture
def estate(tmp_path):
    """Isolated copy of submissions + decisions so tests can change them."""
    subs, decs = tmp_path / "submissions", tmp_path / "decisions"
    shutil.copytree(EX / "passing", subs / "policy-doc-assistant")
    shutil.copytree(ROOT / "reviews" / "decisions", decs)
    return tmp_path, subs, decs


def _assets(db):
    con = sqlite3.connect(db); con.row_factory = sqlite3.Row
    return {r["agent_id"]: dict(r) for r in con.execute("SELECT * FROM assets")}


def test_checks_and_review_status_are_separate(estate):
    tmp, subs, decs = estate
    a = _assets(estate_db.build(tmp / "e.sqlite", AS_OF, subs, decs))
    assert (a["policy-doc-assistant"]["checks_status"], a["policy-doc-assistant"]["review_status"]) == ("passed", "approved")
    assert (a["product-faq-bot"]["checks_status"], a["product-faq-bot"]["review_status"]) == ("failed", "approved")
    assert a["meeting-notes-summarizer"]["review_status"] == "blocked"


def test_changed_submission_makes_approval_stale(estate):
    tmp, subs, decs = estate
    card = subs / "policy-doc-assistant" / "agent-card.yaml"
    card.write_text(card.read_text().replace("support_channel: '#hr-digital-support'", "support_channel: '#new'")
                    .replace('support_channel: "#hr-digital-support"', 'support_channel: "#new"'))
    a = _assets(estate_db.build(tmp / "e.sqlite", AS_OF, subs, decs))
    assert a["policy-doc-assistant"]["approval_stale"] == 1


def test_overdue_exception_computed(estate):
    tmp, subs, decs = estate
    con = sqlite3.connect(estate_db.build(tmp / "e.sqlite", AS_OF, subs, decs))
    assert con.execute("SELECT overdue, days_overdue FROM exceptions WHERE exception_id='EX-0007'").fetchone() == (1, 47)


def test_readonly_connection_rejects_writes(estate):
    tmp, subs, decs = estate
    con = estate_db.connect_readonly(estate_db.build(tmp / "e.sqlite", AS_OF, subs, decs))
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        con.execute("DELETE FROM findings")


# ---------------------------------------------------------------- MCP tools
@pytest.fixture
def mcp_db(estate, monkeypatch):
    tmp, subs, decs = estate
    db = estate_db.build(tmp / "e.sqlite", AS_OF, subs, decs)
    from mcp_server import server
    monkeypatch.setattr(server, "DEFAULT_DB", db)
    return server


def test_list_open_high_findings(mcp_db):
    res = mcp_db.list_open_findings_impl("high")
    assert set(res["agents"]) == {"complaint-triage-agent", "meeting-notes-summarizer"}
    assert all(f["evidence"]["exists_in_repo"] for f in res["findings"])


def test_get_asset_review_overdue_exception(mcp_db):
    r = mcp_db.get_asset_review_impl("complaint-triage-agent")
    assert r["ownership"]["technical_owner"] == "Sofia Chen"
    assert r["exceptions"][0]["overdue"] and r["exceptions"][0]["days_overdue"] == 47
    assert r["exceptions"][0]["evidence"]["exists_in_repo"]


def test_unknown_agent_is_helpful(mcp_db):
    assert "known_agent_ids" in mcp_db.get_asset_review_impl("nope")
