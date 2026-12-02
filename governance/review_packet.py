"""Generate an Architecture Review Board packet for one submission.

    python -m governance.review_packet submissions/policy-doc-assistant [--as-of 2026-12-01]

Writes reviews/packets/<agent_id>-v<version>.md containing:
  1. summary (owner, pattern, risk tier, checks state)
  2. architecture diagram generated from the CALM file (Mermaid, renders on GitHub)
  3. automated findings with evidence links
  4. evidence inventory (hash, producer, date, headline metrics, failed eval cases)
  5. questions for the reviewer: generated from the evidence, but answered by a human
  6. proposed disposition: a *proposal*; the board records the actual decision separately
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path

from governance.checks import ROOT, Finding, Submission, run_all

PACKET_DIR = ROOT / "reviews" / "packets"
ICON = {"pass": "✅", "fail": "❌", "needs_review": "👀"}


def submission_digest(folder: Path) -> str:
    """One hash over the three submitted artifacts: identifies exactly what was reviewed."""
    s = Submission.load(folder)
    h = hashlib.sha256()
    for name in ("agent-card.yaml", s.card.get("architecture", "architecture.calm.json"),
                 s.card.get("evidence_manifest", "evidence-manifest.yaml")):
        p = folder / name
        h.update(name.encode() + b"\0" + (p.read_bytes() if p.exists() else b""))
    return h.hexdigest()


def _mid(uid: str) -> str:
    return uid.replace("-", "_")


def calm_to_mermaid(calm: dict) -> str:
    nodes = {n["unique-id"]: n for n in calm["nodes"]}
    rels = calm["relationships"]
    zones = {r["relationship-type"]["deployed-in"]["container"]: r["relationship-type"]["deployed-in"]["nodes"]
             for r in rels if "deployed-in" in r["relationship-type"]}
    in_zone = {n for members in zones.values() for n in members}
    shape = {"actor": ('(["', '"])'), "database": ('[("', '")]'), "data-asset": ('[/"', '"/]'),
             "webclient": ('["', '"]'), "service": ('["', '"]')}
    lines = ["flowchart LR"]

    def node_line(uid: str) -> str:
        n = nodes[uid]
        a, b = shape.get(n["node-type"], ('["', '"]'))
        extra = (n.get("metadata") or {}).get("endpoint-id") or (n.get("metadata") or {}).get("data-classification")
        label = n["name"] + (f"<br/><i>{extra}</i>" if extra else "")
        return f"    {_mid(uid)}{a}{label}{b}"

    for zone, members in zones.items():
        lines.append(f'  subgraph {_mid(zone)}["{nodes[zone]["name"]} (trust boundary)"]')
        lines += [node_line(m) for m in members]
        lines.append("  end")
    for uid, n in nodes.items():
        if uid not in in_zone and uid not in zones:
            lines.append(node_line(uid).replace("    ", "  ", 1))
    for r in rels:
        rt = r["relationship-type"]
        md = r.get("metadata") or {}
        if "connects" in rt:
            label = " / ".join(x for x in [r.get("protocol"), md.get("access-mode"), md.get("data-classification")] if x)
            arrow = "==>" if r["unique-id"] == "orchestrator-to-llm" else "-->"
            lines.append(f'  {_mid(rt["connects"]["source"]["node"])} {arrow}|"{label}"| {_mid(rt["connects"]["destination"]["node"])}')
        elif "interacts" in rt:
            for target in rt["interacts"]["nodes"]:
                lines.append(f'  {_mid(rt["interacts"]["actor"])} -->|uses| {_mid(target)}')
        elif "composed-of" in rt:
            for part in rt["composed-of"]["nodes"]:
                lines.append(f'  {_mid(part)} -.->|indexed into| {_mid(rt["composed-of"]["container"])}')
    return "\n".join(lines)


def reviewer_questions(s: Submission, findings: list[Finding]) -> list[str]:
    """Turn evidence into *questions*. The pipeline points; the reviewer decides."""
    qs: list[str] = []
    crit = next(c for c in s.criteria["criteria"] if c["id"] == "RC-02")
    minimums = {r["type"]: r["minimums"] for r in crit["required_evidence"]}
    for item in s.manifest.get("evidence", []):
        path = s.folder / item["path"]
        if not path.exists():
            continue
        result = json.loads(path.read_text())
        for metric, value in result.get("metrics", {}).items():
            floor = minimums.get(item["type"], {}).get(metric)
            if value == 1.0:
                qs.append(f"`{item['type']}` reports a perfect {metric} (1.0) on {result['eval_set']['n']} cases. "
                          "Was the test set written independently of the system under test?")
            elif floor is not None and value - floor < 0.10:
                qs.append(f"`{item['type']}` {metric}={value} is within 0.10 of the minimum ({floor}). "
                          f"Is that margin enough for a `{s.card['risk_tier']}` risk-tier asset?")
        misses = [c for c in result.get("cases", []) if c.get("correct") is False]
        for c in misses:
            qs.append(f"`{item['type']}` case {c['qid']} (\"{c['question']}\") expected `{c['expected_passage']}` "
                      f"but got `{c['got_passage']}` (score {c['score']}). Acceptable failure mode, or a fix before approval?")
        if result.get("eval_set", {}).get("n", 0) < 30:
            what = "real-world attack techniques" if "injection" in item["type"] else "real employee questions"
            qs.append(f"`{item['type']}` uses only {result['eval_set']['n']} cases. Representative of {what}?")
    qs += [f.message.replace("Reviewer to ", "Reviewer: ") for f in findings
           if f.status == "needs_review" and f.criterion == "RC-05"]
    return qs


def proposed_disposition(findings: list[Finding]) -> tuple[str, str]:
    fails = [f for f in findings if f.status == "fail"]
    if fails:
        ids = sorted({f.criterion for f in fails})
        return ("RETURN TO TEAM",
                f"Blocking criteria failed: {', '.join(ids)}. The board may instead grant a time-limited exception "
                "(max 90 days, owner + remediation plan) if the failure is a temporary evidence gap. That is a human "
                "decision and cannot be proposed by the pipeline.")
    return ("APPROVE, subject to reviewer judgment",
            "All blocking automated criteria pass. Approval depends on the reviewer answering the questions in section 5.")


def build_packet(folder: Path, as_of: date | None = None, out_dir: Path = PACKET_DIR) -> tuple[Path, str]:
    s = Submission.load(folder)
    findings = run_all(folder, as_of)
    disp, why = proposed_disposition(findings)
    c, o = s.card, s.card["ownership"]
    digest = submission_digest(folder)
    checks_state = "❌ FAILED" if any(f.status == "fail" for f in findings) else "✅ PASSED (awaiting human review)"

    md = [
        f"# Architecture Review Packet: {c['name']} v{c['version']}",
        "",
        "> Northbridge Bank is fictional. Independent portfolio project. Generated by `governance/review_packet.py`.",
        "",
        "## 1. Summary",
        "",
        "| Field | Value |", "|---|---|",
        f"| Agent ID | `{c['agent_id']}` |",
        f"| Reference pattern | `{c['reference_pattern']['id']}@{c['reference_pattern']['version']}` |",
        f"| Risk tier | {c['risk_tier']} |",
        f"| Owner team | {o['owner_team']} |",
        f"| Technical owner | {o['technical_owner']['name']} ({o['technical_owner']['email']}) |",
        f"| Accountable executive | {o['accountable_executive']['name']} |",
        f"| Model endpoint | `{c['model']['endpoint_id']}` ({c['model']['model_family']} {c['model']['model_version']}) |",
        f"| Automated checks | {checks_state} |",
        f"| Submission digest | `{digest[:16]}…` (decision records bind to this) |",
        f"| Generated | {(as_of or date.today()).isoformat()} |",
        "",
        "## 2. Architecture (generated from CALM)",
        "",
        "Thick arrow = data crossing a trust boundary to the model. Labels show protocol / access mode / classification.",
        "",
        "```mermaid", calm_to_mermaid(s.calm), "```",
        "",
        f"Source: `{s.rel(c['architecture'])}`. CALM pattern validation runs in CI (`scripts/validate_submissions.sh`).",
        "",
        "## 3. Automated control findings",
        "",
        "| | Criterion | Severity | Result | Evidence |", "|---|---|---|---|---|",
    ]
    for f in findings:
        md.append(f"| {ICON[f.status]} | {f.criterion} | {f.severity} | {f.message} | "
                  + "<br>".join(f"`{e}`" for e in f.evidence) + " |")
    md += ["", "## 4. Evidence inventory", "", "| ID | Type | Produced | Metrics | sha256 |", "|---|---|---|---|---|"]
    for item in s.manifest.get("evidence", []):
        p = s.folder / item["path"]
        metrics = json.loads(p.read_text()).get("metrics", {}) if p.exists() else {}
        md.append(f"| {item['evidence_id']} | [{item['type']}]({Path('../..') / s.rel(item['path'])}) | "
                  f"{item.get('produced_at')} by `{item.get('produced_by')}` | "
                  + ", ".join(f"{k}={v}" for k, v in metrics.items()) + f" | `{str(item.get('sha256'))[:12]}…` |")
    md += ["", "## 5. Questions for the reviewer", "",
           "Generated from the evidence. **The pipeline raises these; it does not answer them.**", ""]
    md += [f"{i}. {q}" for i, q in enumerate(reviewer_questions(s, findings), 1)]
    md += ["", "## 6. Proposed disposition", "", f"**{disp}**", "", why, "",
           "## 7. Board decision", "",
           "Recorded separately in `reviews/decisions/` with `python -m governance.record_decision`. "
           "The decision binds to the submission digest above, so later changes make the approval stale.", ""]
    text = "\n".join(md)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{c['agent_id']}-v{c['version']}.md"
    out.write_text(text)
    return out, digest


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("submission", type=Path)
    ap.add_argument("--as-of", type=date.fromisoformat)
    args = ap.parse_args()
    out, digest = build_packet(args.submission, args.as_of)
    print(f"wrote {out.relative_to(ROOT)} (submission digest {digest[:16]}…)")


if __name__ == "__main__":
    main()
