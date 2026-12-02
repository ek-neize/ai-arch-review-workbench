"""Policy-as-code checks for the five license-to-build review criteria (RC-01 .. RC-05).

Each check takes a loaded Submission and returns a list of Finding objects. A check never
decides whether evidence is *adequate* or whether an exception is *justified*; it raises a
`needs_review` item instead so the human reviewer sees it (see standards/review-criteria.yaml).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
STANDARDS = ROOT / "standards"
LEVELS = ["public", "internal", "confidential", "restricted"]


def rank(classification: str) -> int:
    return LEVELS.index(classification)


@dataclass
class Finding:
    criterion: str
    status: str          # pass | fail | needs_review
    severity: str        # high | medium | low | info
    message: str
    evidence: list[str] = field(default_factory=list)   # file paths / json pointers a reviewer can open

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Submission:
    folder: Path
    card: dict
    calm: dict
    manifest: dict
    criteria: dict
    endpoints: dict
    data_sources: dict

    @classmethod
    def load(cls, folder: Path) -> "Submission":
        card = yaml.safe_load((folder / "agent-card.yaml").read_text())
        calm = json.loads((folder / card.get("architecture", "architecture.calm.json")).read_text())
        manifest_path = folder / card.get("evidence_manifest", "evidence-manifest.yaml")
        manifest = yaml.safe_load(manifest_path.read_text()) if manifest_path.exists() else {"evidence": []}
        criteria = yaml.safe_load((STANDARDS / "review-criteria.yaml").read_text())
        endpoints = {e["endpoint_id"]: e for e in yaml.safe_load(
            (STANDARDS / "catalog" / "approved-model-endpoints.yaml").read_text())["endpoints"]}
        sources = {s["source_id"]: s for s in yaml.safe_load(
            (STANDARDS / "catalog" / "approved-data-sources.yaml").read_text())["data_sources"]}
        return cls(folder, card, calm, manifest, criteria, endpoints, sources)

    def rel(self, name: str) -> str:
        try:
            return str((self.folder / name).resolve().relative_to(ROOT))
        except ValueError:
            return str(self.folder / name)

    def node(self, uid: str) -> dict | None:
        return next((n for n in self.calm.get("nodes", []) if n["unique-id"] == uid), None)

    def relationship(self, uid: str) -> dict | None:
        return next((r for r in self.calm.get("relationships", []) if r["unique-id"] == uid), None)


# ---------------------------------------------------------------- schema gate
def check_agent_card_schema(s: Submission) -> list[Finding]:
    schema = json.loads((STANDARDS / "agent-card" / "agent-card.schema.v1.json").read_text())
    errors = sorted(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(s.card),
                    key=lambda e: list(e.path))
    if not errors:
        return [Finding("SCHEMA", "pass", "info", "Agent Card is valid against schema v1.0.0.",
                        [s.rel("agent-card.yaml")])]
    return [Finding("SCHEMA", "fail", "high",
                    f"Agent Card schema error at /{'/'.join(map(str, e.path))}: {e.message}",
                    [s.rel("agent-card.yaml")]) for e in errors]


# ---------------------------------------------------------------- RC-01
def check_rc01_model_endpoint(s: Submission) -> list[Finding]:
    llm = s.node("llm-endpoint") or {}
    rel = s.relationship("orchestrator-to-llm") or {}
    endpoint_id = (llm.get("metadata") or {}).get("endpoint-id")
    sent = (rel.get("metadata") or {}).get("data-classification", "restricted")  # unknown -> assume worst
    where = [f"{s.rel('architecture.calm.json')}#/nodes/llm-endpoint",
             f"{s.rel('architecture.calm.json')}#/relationships/orchestrator-to-llm",
             "standards/catalog/approved-model-endpoints.yaml"]
    ep = s.endpoints.get(endpoint_id)
    if ep is None:
        return [Finding("RC-01", "fail", "high",
                        f"Data classified '{sent}' is routed to model endpoint '{endpoint_id}', which is not on "
                        f"the approved endpoint catalog.", where)]
    if ep["status"] != "approved":
        return [Finding("RC-01", "fail", "high",
                        f"Model endpoint '{endpoint_id}' has catalog status '{ep['status']}'.", where)]
    if rank(sent) > rank(ep["max_classification"]):
        return [Finding("RC-01", "fail", "high",
                        f"Data classified '{sent}' exceeds endpoint '{endpoint_id}' ceiling "
                        f"'{ep['max_classification']}'.", where)]
    return [Finding("RC-01", "pass", "high",
                    f"Endpoint '{endpoint_id}' is approved up to '{ep['max_classification']}'; data sent is '{sent}'.",
                    where)]


# ---------------------------------------------------------------- RC-02
def check_rc02_evidence(s: Submission) -> list[Finding]:
    crit = next(c for c in s.criteria["criteria"] if c["id"] == "RC-02")
    by_type = {e["type"]: e for e in s.manifest.get("evidence", [])}
    manifest_ref = s.rel(s.card.get("evidence_manifest", "evidence-manifest.yaml"))
    out: list[Finding] = []
    all_ok = True
    for req in crit["required_evidence"]:
        etype = req["type"]
        item = by_type.get(etype)
        if item is None:
            out.append(Finding("RC-02", "fail", "high",
                               f"Required evidence '{etype}' is missing from the evidence manifest.", [manifest_ref]))
            all_ok = False
            continue
        path = s.folder / item["path"]
        ref = s.rel(item["path"])
        if not path.exists():
            out.append(Finding("RC-02", "fail", "high", f"Evidence file for '{etype}' not found: {item['path']}.",
                               [manifest_ref]))
            all_ok = False
            continue
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != item.get("sha256"):
            out.append(Finding("RC-02", "fail", "high",
                               f"Evidence '{etype}' sha256 mismatch: file was changed after it was registered.",
                               [manifest_ref, ref]))
            all_ok = False
            continue
        result = json.loads(path.read_text())
        if result.get("agent_version") != s.card.get("version"):
            out.append(Finding("RC-02", "fail", "high",
                               f"Evidence '{etype}' was produced for version {result.get('agent_version')}, "
                               f"but the Agent Card declares {s.card.get('version')}.", [ref]))
            all_ok = False
            continue
        for metric, minimum in req["minimums"].items():
            got = result.get("metrics", {}).get(metric)
            if got is None or got < minimum:
                out.append(Finding("RC-02", "fail", "high",
                                   f"'{etype}' metric {metric}={got} is below the minimum bar {minimum}.", [ref]))
                all_ok = False
            else:
                out.append(Finding("RC-02", "pass", "high", f"'{etype}' {metric}={got} (minimum {minimum}).", [ref]))
    if all_ok:
        out.append(Finding("RC-02", "needs_review", "info", "Reviewer to judge adequacy: " + crit["human_judgment"].strip(),
                           [manifest_ref]))
    return out


# ---------------------------------------------------------------- RC-03
def check_rc03_read_only(s: Submission) -> list[Finding]:
    card_ref = s.rel("agent-card.yaml")
    bad_tools = [t["name"] for t in s.card.get("tools", []) if t.get("permission") != "read"]
    bad_sources = [d["source_id"] for d in s.card.get("data_sources", []) if d.get("access") != "read"]
    out = []
    if bad_tools:
        out.append(Finding("RC-03", "fail", "high",
                           f"Tools with write permission are not allowed by pattern rag-internal-assistant: {bad_tools}. "
                           "See ADR-0001.", [card_ref, "docs/adr/0001-read-only-retrieval-pattern.md"]))
    if bad_sources:
        out.append(Finding("RC-03", "fail", "high", f"Data sources with write access: {bad_sources}.", [card_ref]))
    if not out:
        out.append(Finding("RC-03", "pass", "high",
                           f"All {len(s.card.get('tools', []))} tools and all data sources are read-only.", [card_ref]))
    return out


# ---------------------------------------------------------------- RC-04
def check_rc04_consistency(s: Submission) -> list[Finding]:
    card_ref, calm_ref = s.rel("agent-card.yaml"), s.rel("architecture.calm.json")
    out = []
    calm_ep = ((s.node("llm-endpoint") or {}).get("metadata") or {}).get("endpoint-id")
    if s.card["model"]["endpoint_id"] != calm_ep:
        out.append(Finding("RC-04", "fail", "medium",
                           f"Agent Card model endpoint '{s.card['model']['endpoint_id']}' does not match CALM "
                           f"llm-endpoint '{calm_ep}'.", [card_ref, calm_ref]))
    calm_assets = {(n.get("metadata") or {}).get("data-source-id"): n for n in s.calm["nodes"]
                   if n["node-type"] == "data-asset"}
    for ds in s.card["data_sources"]:
        sid = ds["source_id"]
        if sid not in s.data_sources:
            out.append(Finding("RC-04", "fail", "medium", f"Data source '{sid}' is not on the approved data source catalog.",
                               [card_ref, "standards/catalog/approved-data-sources.yaml"]))
        elif s.data_sources[sid]["classification"] != ds["classification"]:
            out.append(Finding("RC-04", "fail", "medium",
                               f"Data source '{sid}' declared '{ds['classification']}' but catalog says "
                               f"'{s.data_sources[sid]['classification']}'.", [card_ref]))
        if sid not in calm_assets:
            out.append(Finding("RC-04", "fail", "medium",
                               f"Data source '{sid}' is in the Agent Card but not modelled as a CALM data-asset.",
                               [card_ref, calm_ref]))
    # the classification sent to the model must be at least the highest source classification
    highest = max((rank(d["classification"]) for d in s.card["data_sources"]), default=0)
    sent = ((s.relationship("orchestrator-to-llm") or {}).get("metadata") or {}).get("data-classification", "public")
    if rank(sent) < highest:
        out.append(Finding("RC-04", "fail", "medium",
                           f"CALM declares '{sent}' data sent to the model, but sources include '{LEVELS[highest]}'. "
                           "Retrieved passages flow into the prompt, so the declared classification is understated.",
                           [calm_ref]))
    if not out:
        out.append(Finding("RC-04", "pass", "medium",
                           "Agent Card and CALM architecture agree; all data sources are approved.", [card_ref, calm_ref]))
    return out


# ---------------------------------------------------------------- RC-05
def check_rc05_ownership(s: Submission, as_of: date) -> list[Finding]:
    card_ref = s.rel("agent-card.yaml")
    review = date.fromisoformat(str(s.card["lifecycle"]["next_review_date"]))
    if review < as_of:
        return [Finding("RC-05", "fail", "medium", f"next_review_date {review} has passed.", [card_ref])]
    if (review - as_of).days > 366:
        return [Finding("RC-05", "fail", "medium",
                        f"next_review_date {review} is more than 12 months away.", [card_ref])]
    o = s.card["ownership"]
    return [
        Finding("RC-05", "pass", "medium",
                f"Owner team '{o['owner_team']}', technical owner {o['technical_owner']['name']}, "
                f"accountable executive {o['accountable_executive']['name']}, review by {review}.", [card_ref]),
        Finding("RC-05", "needs_review", "info",
                "Reviewer to confirm named owner and executive have accepted accountability.", [card_ref]),
    ]


def run_all(folder: Path, as_of: date | None = None) -> list[Finding]:
    s = Submission.load(folder)
    schema = check_agent_card_schema(s)
    if any(f.status == "fail" for f in schema):
        return schema  # later checks assume a well-formed card
    as_of = as_of or date.today()
    return (schema + check_rc01_model_endpoint(s) + check_rc02_evidence(s) + check_rc03_read_only(s)
            + check_rc04_consistency(s) + check_rc05_ownership(s, as_of))
