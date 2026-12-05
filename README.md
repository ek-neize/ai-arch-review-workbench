# AI Architecture Review Workbench

> **Independent portfolio project for a fictional bank ("Northbridge Bank").** Not affiliated with, endorsed by, or based on the internal standards of any real financial institution. All data is synthetic. See [`data/DATA_PROVENANCE.md`](data/DATA_PROVENANCE.md).

> 🎬 **3-minute demo:** [Watch the 3-minute demo](https://youtu.be/f0nSVVsti4g) (script: [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md))
> 📄 **Sample review packet:** [`reviews/packets/policy-doc-assistant-v1.0.0.md`](reviews/packets/policy-doc-assistant-v1.0.0.md) → board decision [`ARB-2026-014`](reviews/decisions/ARB-2026-014.yaml)

An "architecture as code" governance workflow for AI agents:

1. A team **submits** an agent as a pull request: a [FINOS CALM](https://calm.finos.org) architecture, a versioned **Agent Card**, and an **evidence manifest**.
2. **Automated gates** (CALM CLI + Python policy checks in GitHub Actions) turn written standards into pass/fail findings with links to evidence.
3. A **human reviewer** decides what automation can't: whether the evidence is adequate and whether an exception is justified.
4. Leaders see **portfolio insights** in a Streamlit dashboard: which AI assets have unresolved findings, overdue exceptions, and pattern adoption.
5. Reviewers ask questions through a **read-only MCP server** ("Which agents have open high-severity findings?") and get answers linked to evidence.

**Where automation stops and human judgment begins:** the pipeline verifies declared data flows, checks endpoints against an allowlist, and flags missing or tampered evidence. A reviewer still decides whether the evidence is adequate and whether a time-limited exception is justified. Green CI means *ready for review*, never *approved*.

| Portfolio dashboard | Generated architecture diagram (from CALM) |
|---|---|
| ![dashboard](docs/img/dashboard-overview.png) | ![diagram](docs/img/packet-architecture.png) |

## Quick start

```bash
pip install -r requirements.txt
npm ci                                   # pinned @finos/calm-cli
pytest -q                                # 27 tests

scripts/demo.sh fail && CALM="npx calm" scripts/validate_submissions.sh   # v1.1.0 ❌ RC-01, RC-02
scripts/demo.sh fix  && CALM="npx calm" scripts/validate_submissions.sh   # v1.1.0 ✅ awaiting human review
scripts/demo.sh approve                                                    # records ARB-2026-017
scripts/demo.sh reset                                                      # back to v1.0.0

python -m governance.review_packet submissions/policy-doc-assistant   # board packet
python -m governance.estate_db                                         # rebuild SQLite read model
streamlit run dashboard/app.py                                         # portfolio dashboard
python -m mcp_server.demo_client                                       # MCP tools over stdio
```

## Repository map

| Path | What it is |
|---|---|
| `standards/reference-architectures/rag-internal-assistant.md` | Human-readable reference pattern + license-to-build criteria |
| `standards/patterns/rag-internal-assistant.pattern.json` | Same pattern, machine-readable (CALM 1.2) |
| `standards/review-criteria.yaml` | RC-01…RC-05, each labelled automated / hybrid / human |
| `standards/agent-card/agent-card.schema.v1.json` | Versioned Agent Card JSON Schema |
| `standards/catalog/` | Approved model endpoints and data sources (synthetic) |
| `standards/controls/` | CALM control-requirement for RC-01 |
| `submissions/<agent>/` | What a team submits in a PR |
| `examples/policy-doc-assistant/{failing,passing}` | v1.0.0 before / after (used by tests) |
| `examples/policy-doc-assistant-v1.1.0/{failing,passing}` | v1.1.0 demo submission: closes board condition 3 |
| `governance/` | Python policy checks + CLI |
| `assistant/`, `evals/` | Minimal RAG stand-in and the eval runner that produces evidence |
| `data/synthetic/` | Policies, eval sets, seeded AI estate catalog |
| `docs/adr/` | Architecture Decision Records |
| `governance/review_packet.py` | Board packet: CALM→Mermaid diagram, findings, evidence, reviewer questions, proposed disposition |
| `governance/record_decision.py` | Records a board decision with guardrails, bound to the packet + submission hash |
| `reviews/packets/`, `reviews/decisions/` | Generated packets and (mock) board decisions |
| `governance/estate_db.py` | Rebuilds the disposable SQLite read model from Git |
| `dashboard/app.py` | Streamlit dashboard |
| `mcp_server/` | Read-only MCP server (`list_open_findings`, `get_asset_review`) + demo client |
| `docs/LEARNING_GUIDE.md` | Step-by-step build notes and interview prep |

## Roadmap

- [x] **Milestone 1:** reference pattern, 5 criteria, Agent Card schema, failing + passing submission, CALM + Python checks in CI
- [x] **Milestone 2:** review packet generator, mock board decision records, Streamlit + SQLite dashboard, read-only MCP server
- [ ] Record the 3-minute demo and link it above
- [ ] Next ideas: run evals inside CI with signed outputs; nightly re-check of the whole estate; Action Agent pattern; swap the BM25 stand-in for the LangGraph assistant
