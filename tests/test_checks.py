"""Each test proves one rule path. Run: pytest -q"""
import json
import shutil
from datetime import date
from pathlib import Path

import pytest
import yaml

from governance.checks import run_all

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples" / "policy-doc-assistant"
AS_OF = date(2026, 12, 1)


def fails(findings):
    return sorted({f.criterion for f in findings if f.status == "fail"})


@pytest.fixture
def sub(tmp_path):
    """A writable copy of the passing submission we can break one rule at a time."""
    dst = tmp_path / "sub"
    shutil.copytree(EX / "passing", dst)
    return dst


def edit_yaml(path, fn):
    d = yaml.safe_load(path.read_text()); fn(d); path.write_text(yaml.safe_dump(d, sort_keys=False))


def edit_json(path, fn):
    d = json.loads(path.read_text()); fn(d); path.write_text(json.dumps(d, indent=2))


def test_failing_example_flags_exactly_rc01_and_rc02():
    assert fails(run_all(EX / "failing", AS_OF)) == ["RC-01", "RC-02"]


def test_passing_example_has_no_failures_but_needs_review():
    findings = run_all(EX / "passing", AS_OF)
    assert fails(findings) == []
    assert any(f.status == "needs_review" for f in findings)  # passed != approved


def test_tampered_evidence_is_detected(sub):
    edit_json(sub / "evidence" / "citation-eval.json", lambda d: d["metrics"].update(citation_accuracy=0.99))
    msgs = [f.message for f in run_all(sub, AS_OF) if f.status == "fail"]
    assert any("sha256 mismatch" in m for m in msgs)


def test_write_tool_violates_rc03(sub):
    edit_yaml(sub / "agent-card.yaml", lambda d: d["tools"].append(
        {"name": "update_policy", "permission": "write", "description": "edits a policy"}))
    assert "RC-03" in fails(run_all(sub, AS_OF))


def test_classification_above_endpoint_ceiling(sub):
    def to_sandbox(d):
        next(n for n in d["nodes"] if n["unique-id"] == "llm-endpoint")["metadata"]["endpoint-id"] = "mep-public-sandbox-01"
    edit_json(sub / "architecture.calm.json", to_sandbox)
    edit_yaml(sub / "agent-card.yaml", lambda d: d["model"].update(endpoint_id="mep-public-sandbox-01"))
    findings = run_all(sub, AS_OF)
    assert fails(findings) == ["RC-01"]
    assert any("exceeds" in f.message for f in findings)


def test_deprecated_endpoint(sub):
    def dep(d):
        next(n for n in d["nodes"] if n["unique-id"] == "llm-endpoint")["metadata"]["endpoint-id"] = "mep-gpt-ca-central-00"
    edit_json(sub / "architecture.calm.json", dep)
    edit_yaml(sub / "agent-card.yaml", lambda d: d["model"].update(endpoint_id="mep-gpt-ca-central-00"))
    assert fails(run_all(sub, AS_OF)) == ["RC-01"]


def test_card_and_calm_disagree_rc04(sub):
    edit_yaml(sub / "agent-card.yaml", lambda d: d["model"].update(endpoint_id="mep-claude-ca-east-01"))
    assert fails(run_all(sub, AS_OF)) == ["RC-04"]


def test_review_date_passed_rc05(sub):
    assert fails(run_all(sub, date(2027, 12, 15))) == ["RC-05"]


def test_evidence_for_wrong_version(sub):
    edit_yaml(sub / "agent-card.yaml", lambda d: d.update(version="1.1.0"))
    assert fails(run_all(sub, AS_OF)) == ["RC-02"]


def test_schema_gate_stops_malformed_card(sub):
    edit_yaml(sub / "agent-card.yaml", lambda d: d.pop("ownership"))
    assert fails(run_all(sub, AS_OF)) == ["SCHEMA"]


# ---------------------------------------------------------------- v1.1.0 demo submission
V11 = ROOT / "examples" / "policy-doc-assistant-v1.1.0"


def test_v110_failing_flags_exactly_rc01_and_rc02():
    assert fails(run_all(V11 / "failing", AS_OF)) == ["RC-01", "RC-02"]


def test_v110_passing_has_no_failures():
    assert fails(run_all(V11 / "passing", AS_OF)) == []


def test_v110_evidence_shows_q13_now_refused():
    cases = json.loads((V11 / "passing" / "evidence" / "citation-eval.json").read_text())["cases"]
    q13 = next(c for c in cases if c["qid"] == "Q13")
    assert q13["got_passage"] is None and q13["correct"]


def test_reusing_v100_evidence_for_v110_is_rejected(sub):
    # classic shortcut: bump the version but keep last version's eval results
    edit_yaml(sub / "agent-card.yaml", lambda d: d.update(version="1.1.0"))
    msgs = [f.message for f in run_all(sub, AS_OF) if f.status == "fail"]
    assert any("produced for version 1.0.0" in m for m in msgs)
