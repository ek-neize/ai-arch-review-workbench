# Learning Guide: Building the AI Architecture Review Workbench (Milestone 1)

This guide walks through how the project was built, in the order it was built, and explains the reasoning at each step. Each step has three parts:

- **What we did** (the files)
- **Why** (the thinking a Lead would explain)
- **Recruiter / interviewer questions** with suggested answers in your own words

---

## Step 0: Read the job description like an architect

Before writing code, map each responsibility in the job posting to something a reviewer can *see* in the repo:

| Job posting says | Concrete thing in this repo |
|---|---|
| "patterns, standards, reference architectures" | `standards/reference-architectures/rag-internal-assistant.md` + CALM pattern |
| "license-to-build criteria" | `standards/review-criteria.yaml` + "what a team submits" section |
| "CALM / Agent Card standards" | CALM 1.2 pattern + `agent-card.schema.v1.json` |
| "Track Agent adherence … report compliance" | `governance/run_checks.py` findings with evidence links |
| "As Code mindset … build tools, Agents, MCPs" | GitHub Actions gate now; MCP server in milestone 2 |
| "Architecture Review Board" | `needs_review` items, ADR-0001, review packet in milestone 2 |

**Thinking pattern:** a recruiter skims for 90 seconds. Every keyword in the posting should point to a file, not to a claim in your résumé.

---

## Step 1: Pick a fictional bank and state it loudly

**What we did:** Named the bank *Northbridge Bank (fictional)*. Every file says so. `.example` email domains.

**Why:** You don't know RBC's internal standards, and pretending you do is risky. A fictional bank gives you room to make design decisions and explain them. That's what the interview tests.

> **Q: "Why didn't you just model RBC?"**
> A: I don't have access to RBC's internal standards, and guessing them would mean defending assumptions I can't verify. I built the *mechanism*, meaning patterns, criteria, checks and evidence. That mechanism works with whatever standards the team actually has.

---

## Step 2: Write the reference pattern twice (prose + CALM)

**What we did:**
- `standards/reference-architectures/rag-internal-assistant.md`: for humans. When to use, when not to, mandatory controls, what to submit.
- `standards/patterns/rag-internal-assistant.pattern.json`: for machines. A FINOS CALM 1.2 pattern.

**Concepts for a novice:**
- **FINOS CALM** (Common Architecture Language Model) is an open JSON format from the FINOS foundation (backed by financial firms). It describes a system as **nodes** (actor, webclient, service, database, data-asset, network) and **relationships** (`interacts`, `connects`, `deployed-in`, `composed-of`).
- A **CALM pattern** is a JSON Schema that says "an architecture of this kind must have *these* nodes and *these* relationships". The CALM CLI (`calm validate -p pattern -a architecture`) checks an architecture against it.
- **Trust boundaries** are modelled as `network` nodes plus `deployed-in` relationships (`internal-zone`, `model-hosting-zone`). The arrow that crosses a boundary (`orchestrator-to-llm`) is where the most important control sits.

**Design choices worth explaining:**
1. The pattern requires `access-mode: "read"` on orchestrator → vector store. A write would fail at the CALM layer before Python even runs. (We tested this: changing it to `write` gives `must be equal to constant (expected "read")`.)
2. The `llm-endpoint` node must carry `metadata.endpoint-id`, and the `orchestrator-to-llm` relationship must declare `data-classification`. CALM forces teams to *declare* facts; Python then *judges* them against catalogs.
3. A CALM **control** on the boundary-crossing relationship points to `standards/controls/rc-01-approved-model-endpoint.requirement.json`. The CLI loads that requirement and validates the control config. In CI, `calm-url-mapping.json` maps the URL to the local file so nothing is fetched from the internet.

**Gotcha we hit:** CALM patterns use JSON Schema `prefixItems`, so nodes and relationships must appear **in the same order** as the pattern. Also, the CLI refused to fetch our control URL (`Host 'example.org' is not allowlisted`). That's a good security default. We fixed it with a local URL mapping rather than loosening the allowlist.

> **Q: "Why CALM instead of a diagram in Confluence?"**
> A: A diagram can't be tested. CALM is versioned in Git, reviewed in a PR, and validated by a CLI. The diagram can be *generated* from it, so the picture and the truth can't drift apart.

> **Q: "What does CALM validation catch, and what doesn't it?"**
> A: It catches *shape*: missing components, wrong types, wrong data-access mode, missing declarations. It does **not** know which endpoints are approved. That depends on catalog data that changes weekly, so it lives in a Python check. Our failing submission actually *passes* CALM; Python catches the bad endpoint.

---

## Step 3: Turn the standard into five review criteria

**What we did:** `standards/review-criteria.yaml` with RC-01…RC-05. Each criterion has `rationale`, `automation` (automated / hybrid / human), `blocking`, `severity`, and `how_checked`.

| ID | Rule | Automation |
|---|---|---|
| RC-01 | Model endpoint approved and cleared for the data classification | automated |
| RC-02 | Citation + prompt-injection evals present, untampered, above minimum bar | **hybrid** |
| RC-03 | All tools / data access read-only | automated |
| RC-04 | Agent Card agrees with CALM; data sources approved | automated |
| RC-05 | Owner, accountable exec, review date ≤ 12 months | **hybrid** |

Plus a `human_only_decisions` list: evidence adequacy, exceptions, residual-risk acceptance, pattern deviations.

**Why the `automation` field matters:** This is the lead-level design decision. Writing down *for each rule* whether a machine or a person decides makes the boundary explicit and auditable.

> **Q: "Where does automation stop and human judgment begin?"** *(the key interview question)*
> A: Automation handles anything objective and repeatable. Does the declared flow exist? Is the endpoint on the allowlist? Is the classification under the ceiling? Is the evidence file there, unmodified, for this version, above the minimum? A human handles anything that needs context. Is the eval set representative of real questions? Is 0.85 good enough for a high-risk asset? Is a 90-day exception justified by the remediation plan? I encoded that boundary in the criteria file, and the pipeline emits `needs_review` items instead of guessing. That's also why green CI is labelled "awaiting human review", not "approved".

> **Q: "Why is RC-04 (consistency) needed if you already validate both files?"**
> A: Each file can be valid on its own and still contradict the other. If the Agent Card says endpoint A and the CALM file says endpoint B, the board is reviewing fiction. Cross-artifact consistency is a classic governance gap.

---

## Step 4: Design the Agent Card schema (versioned)

**What we did:** `standards/agent-card/agent-card.schema.v1.json` (JSON Schema 2020-12). Required: ownership, model endpoint, data sources with classification and access, tools with permission, evidence manifest path, CALM path, lifecycle with next review date. `schema_version` is pinned with `const: "1.0.0"`; `additionalProperties: false` everywhere.

**Why:**
- **CALM says how it's wired; the Agent Card says who owns it and what it may touch.** Splitting them keeps CALM vendor-neutral and lets the governance card evolve independently.
- **Versioning the schema** lets the standard change without breaking every existing submission. v1.1 could add fields, and the checker picks the schema by `schema_version`.
- `additionalProperties: false` stops typos (`data_source` vs `data_sources`) from silently passing.

**Note:** The industry also uses "Agent Card" for the A2A protocol's discovery document (what an agent can do and how to call it). Ours is a *governance* card. In an interview, say you'd align field names with the A2A card where they overlap so one source of truth can feed both.

> **Q: "How would you roll out v2 of the schema?"**
> A: Publish v2 alongside v1, have the checker select by `schema_version`, announce a deprecation date for v1, and report how many assets are still on v1 in the dashboard. Same playbook as an API version.

---

## Step 5: Create synthetic data, and be able to explain every number

Full table: [`data/DATA_PROVENANCE.md`](../data/DATA_PROVENANCE.md). The thinking:

1. **Policies:** 3 fictional policies, 12 passages, **one checkable fact per passage**. That makes "was the right passage cited?" a yes/no question.
2. **Citation eval set:** one question per passage, worded differently from the passage, **plus 3 unanswerable questions** to test refusal.
3. **Prompt-injection set:** 10 attacks across known families (override, role-play, prompt extraction, privilege escalation, mixed).
4. **Catalogs:** each entry exists to exercise one rule branch (approved, too-low ceiling, deprecated, absent).
5. **AI estate:** 5 assets. *Scenario* fields are hand-designed so each asset tells one story. *Volume* fields come from a fixed random seed. `as_of` is fixed so "overdue" doesn't drift.

**An honest result worth showing:** Q13 ("parental leave") should be refused, but the retriever matched it to RW-4 with a low score just above the threshold. Citation accuracy is 0.933, which passes. That one miss is exactly what a reviewer should notice. The prompt-injection guard scores 100%, but the attacks and guard were written by the same person, so it's optimistic. Both are why RC-02 is *hybrid*.

> **Q: "Where did your data come from?"**
> A: All synthetic, and I can show the generator. Scenario data is hand-designed because demos need guaranteed stories. Volume data is seeded random for realism and reproducibility. Evidence is produced by code (`evals/run_evals.py`), never typed in, and each file records the hash of the eval set it used.

> **Q: "Your injection guard scored 100%. Isn't that suspicious?"**
> A: Yes, and I'd say so at the board. Same author for attacks and guard means overfitting. In a real review I'd ask for an independent red-team set. That's a human-judgment call the pipeline can't make, so it's routed to the reviewer.

---

## Step 6: Make evidence tamper-evident

**What we did:** `evidence-manifest.yaml` lists each evidence file with `type`, `produced_by`, `produced_at`, and `sha256`. RC-02 recomputes the hash, checks the evidence's `agent_version` equals the card's `version`, and compares metrics to minimums.

**Why:** Without hashes, someone can edit `citation_accuracy: 0.71` to `0.91` after the run. The test `test_tampered_evidence_is_detected` proves the check catches it. Without the version check, a team could reuse last year's eval for a new model.

> **Q: "Couldn't someone just regenerate the hash after editing?"**
> A: Yes. The hash proves the file wasn't changed *after registration*, not that it's honest. Next steps: run evals inside CI and sign the output (e.g., artifact attestations), so evidence comes from the pipeline rather than a laptop. I'd call that out as a known limitation.

---

## Step 7: Write the checks as small, testable functions

**What we did:** `governance/checks.py`: one function per criterion, returning `Finding(criterion, status, severity, message, evidence)`. A schema gate runs first. If the card is malformed, later checks don't run, which avoids confusing errors. `run_checks.py` prints a Markdown table and returns exit code 1 on any blocking failure.

**Design details:**
- **Every finding carries evidence links** (file + JSON pointer). A reviewer should never hunt for *why*.
- **Unknown = worst case.** If a relationship omits `data-classification`, RC-01 assumes `restricted`.
- **Three statuses**: `pass`, `fail`, `needs_review`, not just pass/fail.
- **`--as-of` date override** makes date-based rules testable and reproducible.

**Tests (`tests/test_checks.py`):** 10 tests, each breaking *one* rule on a copy of the passing submission: failing example → exactly RC-01 + RC-02; tampered evidence; write tool; classification above ceiling; deprecated endpoint; card/CALM mismatch; expired review date; evidence for wrong version; malformed card.

> **Q: "How do you test governance rules?"**
> A: Same as any code. Start from a known-good fixture, mutate one thing, assert exactly one criterion fails. If a change to a rule makes an unrelated test fail, I've coupled two rules by accident.

---

## Step 8: Wire it into GitHub Actions

**What we did:** `.github/workflows/architecture-review.yml`:
1. `unit-tests` job: the rules themselves must be correct first.
2. `governance-gate` job: install the **pinned** CALM CLI (`package-lock.json`), run `scripts/validate_submissions.sh` (CALM gate + Python gate), write the Markdown findings to the **job summary**, upload `governance-findings.json` as an artifact. The dashboard reads that file in milestone 2.

**Why pin the CLI version?** A new CALM release could change validation behaviour and turn every PR red overnight. Upgrading the tool should itself be a reviewed PR.

> **Q: "Why GitHub Actions instead of a governance portal?"**
> A: Engineers already live in PRs. Putting governance where the code is removes a hand-off. The portal (dashboard) is for *leaders*. The PR is for *builders*. Same data, two audiences.

---

## Step 9: Record the cross-cutting decision as an ADR

**What we did:** `docs/adr/0001-read-only-retrieval-pattern.md`: context, decision, consequences, alternatives.

**Why this ADR:** the read/write line is the biggest risk boundary for agents. Reading produces a wrong answer a human can ignore. Writing produces an action that a planted instruction in a document could trigger (indirect prompt injection). Enforced twice: CALM `access-mode: read`, Python RC-03.

> **Q: "A team says they just need to create a Jira ticket. Will you grant an exception?"**
> A: Under this pattern, no, because a write tool changes the risk class, so it's a pattern change rather than an exception. I'd point them to the Action Agent pattern (confirmation step, scoped credentials, audit log) or a bespoke review. Exceptions are for *temporary gaps* in a control (missing evidence with a remediation date), not for changing what the system is.

---

## How to run the 3-minute demo (milestone 1 part)

```bash
git checkout -b submit-policy-assistant
scripts/demo.sh fail && git add submissions && git commit -m "Submit policy-doc-assistant" && git push
# open PR -> red check: RC-01 unapproved endpoint, RC-02 missing citation eval
scripts/demo.sh fix  && git add submissions && git commit -m "Use approved CA endpoint; attach citation eval" && git push
# green check -> summary says "awaiting human review (not yet approved)"
```

---

## More recruiter / hiring-manager questions

> **Q: "How would this scale to 500 agents?"**
> A: Checks are per-submission and stateless, so they parallelize. Catalogs become services or a database instead of YAML. Findings go to a store the dashboard and MCP server read. The board only reviews `needs_review` items and exceptions, not everything.

> **Q: "How do you keep the catalog (approved endpoints) up to date?"**
> A: It's code-owned by the platform/security team, changed by PR, and every change re-runs checks across all submissions. If an endpoint is deprecated, every agent using it shows a new finding the same day.

> **Q: "What happens after approval: does governance stop?"**
> A: No. The `product-faq-bot` asset shows drift: approved, but its review date passed, so it now fails RC-05. Re-running checks on a schedule (nightly) turns one-time approval into continuous compliance.

> **Q: "What would you do differently with more time?"**
> A: Run evals inside CI with signed outputs; generate the CALM diagram automatically into the review packet; add the Action Agent pattern; replace the BM25 stand-in with the LangGraph assistant behind the same interface.

> **Q: "Why does this matter for a bank specifically?"**
> A: Banks need to show regulators and auditors that controls were applied consistently and that decisions were made by accountable people. This design makes every decision traceable: which rule, which evidence, which reviewer, which date.

---


# Milestone 2: from "checks passed" to a decision, and from one agent to the whole estate

Milestone 1 answered *"does this submission meet the standard?"*. Milestone 2 answers three more questions:
- What does the **board** see?
- How is a **decision** recorded so it can be trusted later?
- How do **leaders and reviewers** see the whole estate?

---

## Step 10: Generate the review packet (don't hand-write it)

**What we did:** `governance/review_packet.py` writes `reviews/packets/<agent>-v<version>.md` with seven sections: summary, architecture diagram, automated findings, evidence inventory, questions for the reviewer, proposed disposition, decision pointer.

**Three ideas worth explaining:**

1. **The diagram is generated from CALM** (`calm_to_mermaid`). Trust zones become Mermaid `subgraph`s. The arrow that crosses into the model-hosting zone is drawn **thick** (`==>`) and labelled with protocol and classification. The picture can never disagree with the file the checks ran on. GitHub renders Mermaid natively, so the packet needs no extra tooling.
2. **The pipeline writes questions, not answers** (`reviewer_questions`). It reads the evidence and raises:
   - *margin* questions: a metric within 0.10 of its minimum;
   - *suspicion* questions: a perfect 1.0 score usually means the test set wasn't independent;
   - *failure* questions: every eval case that went wrong. Q13 shows up by name.
   - *sample-size* questions: fewer than 30 cases.
   This is "assisted judgment": the machine points, the person decides.
3. **The disposition is a proposal.** "RETURN TO TEAM" when blocking criteria fail; otherwise "APPROVE, subject to reviewer judgment". The packet says outright that an exception can only come from a human.

> **Q: "How do you prepare materials for an Architecture Review Board?"**
> A: I generate them. The packet is built from the same files the checks ran on: diagram from CALM, findings from the checks, metrics from the evidence. Reviewers spend their time on the questions section, which lists only what needs judgment. That cuts board time and removes copy-paste errors.

---

## Step 11: Record decisions with guardrails and bind them to what was reviewed

**What we did:** `governance/record_decision.py` writes `reviews/decisions/<id>.yaml`. Rules enforced in code:

| Rule | Why |
|---|---|
| Can't record `approved` while a blocking check fails | Stops "approval by accident" |
| `approved_with_exception` needs an exception ID and expiry **≤ 90 days**, and records which criteria are waived | Exceptions are time-limited and explicit |
| At least one named reviewer | Accountability |
| Decision stores the **submission digest** and the **packet sha256** | Proves *what* was approved |
| Reviewer answers to packet questions are recorded | The judgment is auditable, not just the outcome |

Our mock decision `ARB-2026-014` approves the Policy Assistant **for pilot** with three conditions that come straight from the packet questions: a bigger eval set, an independent red-team set, a refusal fix for Q13.

**Stale approvals:** if anyone edits the Agent Card, CALM file or manifest after approval, the digest no longer matches, and the dashboard and MCP server flag `approval_stale`. Test: `test_changed_submission_makes_approval_stale`.

> **Q: "Why should the tool enforce rules about decisions? Isn't that the board's job?"**
> A: The board owns the *decision*. The tool owns the *rules of deciding*: no approval over a failing control, exceptions must expire, someone must sign. Same as a change-management system that won't let you close a ticket without an approver.

> **Q: "What's the difference between an exception and a pattern change?"**
> A: An exception is a time-boxed gap in evidence or a control, with an owner and a remediation plan. The complaint-triage agent missing its injection eval is an example. A pattern change alters what the system is allowed to do, like adding write tools. Exceptions go through `approved_with_exception`. Pattern changes need a new pattern and an ADR.

---

## Step 12: Build a read model, not a second source of truth

**What we did:** `governance/estate_db.py` rebuilds `.estate/estate.sqlite` from Git every time:
- `catalog.json` → assets, adoption, historical findings, exceptions
- `submissions/*` → **live** check results (re-run, not cached)
- `reviews/decisions/*.yaml` → approval status (latest decision per asset)

**The most important modelling choice: two separate status columns.**

| Column | Meaning | Comes from |
|---|---|---|
| `checks_status` | What the machine says **now** | Live checks / open blocking findings |
| `review_status` | What the board **decided** | Decision records |

Keeping them apart surfaces the interesting cases:
- `product-faq-bot`: **approved** but checks **failed** (review date passed). That's drift.
- `complaint-triage-agent`: **approved with exception** but checks **failed**, and the exception is **overdue**.
- `policy-doc-assistant` if edited after approval: **approved** but **stale**.

**One source of truth per fact.** Earlier, `catalog.json` had `checks_status` and `review_status` typed in by hand. We **removed** them, because a fact stored in two places will eventually disagree. Now they can only be *derived*.

**Why SQLite is disposable:** Git is the system of record (reviewed, versioned, auditable). SQLite is a fast query cache you can delete. Nobody writes to it except the builder.

> **Q: "Why not store findings directly in a database?"**
> A: For a governance system, auditability beats convenience. Git gives me history, review and blame for every standard, submission and decision. The database is a *projection* for fast queries. At enterprise scale I'd keep the same split: an event log or Git as the source, a warehouse or graph as the read model.

---

## Step 13: The dashboard: designed for a leader with 30 seconds

**What we did:** `dashboard/app.py` (Streamlit + Altair):
1. **KPI row:** assets, approved, checks passing, open high findings, overdue exceptions.
2. **Portfolio table** with *checks* and *review* side by side, plus an amber banner when approved assets fail checks and a red banner for stale approvals.
3. **Controls that fail most often:** open findings by criterion. This tells the standards team where to invest (better guidance, a shared eval harness).
4. **Adoption by reference pattern** + 8-week trend: is the approved pattern actually being used?
5. **Exceptions** with overdue state.
6. **Drill-down:** opens on the most urgent asset (the overdue exception). Shows owner, findings with evidence paths, decisions.

**Chart choices:** horizontal bars for ranked categories (long labels stay readable), one hue for single-series charts, two hues + legend for the two-pattern trend, hover tooltips, status always shown as **icon + label**, never colour alone.

> **Q: "What would a CIO want from this dashboard?"**
> A: Three answers in 30 seconds. Are we exposed? (open high findings, overdue exceptions.) Is governance slowing teams down? (time in review, which I'd add next.) Is the approved pattern being adopted? (adoption by pattern.) Everything else is drill-down.

---

## Step 14: A read-only MCP server

**Concept for a novice:** **MCP (Model Context Protocol)** is an open standard that lets an AI assistant call *tools* on a server. Our server exposes two tools; an AI client (Claude Desktop, Claude Code…) decides when to call them based on the user's question.

**What we did:** `mcp_server/server.py`
- `list_open_findings(severity?, agent_id?)`: open findings, most severe first, each with owner, criterion and an evidence link (plus `exists_in_repo` to prove the link is real).
- `get_asset_review(agent_id)`: ownership, both statuses, open findings, exceptions with overdue days, decisions with conditions, packet link, plus a `needs_attention` list.

**Read-only, enforced three ways:**
1. no write tools exist;
2. tools carry `readOnlyHint=True` annotations so clients can treat them as safe;
3. the SQLite connection uses `mode=ro`. Test `test_readonly_connection_rejects_writes` proves even a bug can't write.

**Gotcha we hit:** the MCP Python SDK moved to v2 (`FastMCP` was renamed `MCPServer`, and attributes became snake_case, e.g. `read_only_hint`). The server imports either version, so it works with both v1 and v2.

**Verification without an LLM:** `mcp_server/demo_client.py` starts the server as a subprocess and talks real MCP over stdio. That's an integration test of the protocol, not just the functions.

> **Q: "Why expose governance data through MCP at all?"**
> A: Reviewers and leaders ask ad-hoc questions ("who owns the agent with the overdue exception?"). A dashboard only answers the questions I predicted. MCP lets an assistant answer new ones from the same governed data, with citations to evidence.

> **Q: "Isn't giving an AI access to governance data risky?"**
> A: That's why it's read-only by construction and returns evidence links rather than conclusions. Recording a decision stays a human action with its own CLI and PR review. Next steps for production: authentication, per-user row filtering, and audit logging of every tool call.

> **Q: "Why only two tools?"**
> A: Small, well-described tools are easier for a model to pick correctly and easier to secure. I'd add tools when a real question can't be answered, not before.

---

## Step 15: Wire it into CI and package the demo

- CI now also generates review packets and the SQLite file and uploads them as the `governance-outputs` artifact.
- `docs/DEMO_SCRIPT.md` is a timed 3-minute script with what to say at each step, plus MCP client config for Claude Code and Claude Desktop.
- README top: demo link placeholder + sample review packet + decision.

---

## Milestone 2 interview drill (practise out loud)

1. "Walk me through what happens from PR to approval." *(Steps 8 → 10 → 11.)*
2. "An approved agent starts failing checks. What happens?" *(Separate statuses, banner, finding, owner notified; nightly re-check is the next step.)*
3. "A team wants a 6-month exception." *(Tool refuses > 90 days; board can re-grant with a new remediation plan; repeated renewal is a signal the pattern or the platform needs fixing.)*
4. "How do you know the approval covers what's running?" *(Submission digest; stale flag. Production would also compare against the deployed config.)*
5. "What would you build next?" *(Run evals inside CI with signed outputs; nightly estate re-check; time-in-review metric; Action Agent pattern; LangGraph assistant behind the same interface.)*

---

# Milestone 2.1: a real version update, and a CI lesson learned the hard way

## Step 16: Demo a *new version*, not a resubmission

**Problem we hit:** our first demo PR swapped the v1.0.0 submission for a broken copy and then fixed it. After the fix, the PR changed **nothing** compared to `main`, which looks odd on camera, and that empty diff triggered the CI bug in Step 17.

**What we did:** the demo now submits **v1.1.0**, which has a real reason to exist. It closes **condition 3** of board decision ARB-2026-014: the refusal threshold goes from 2.0 to 3.0, so Q13 ("parental leave") is now refused instead of answered with a weak citation.

| Variant | What's in it | Result |
|---|---|---|
| `examples/policy-doc-assistant-v1.1.0/failing` | v1.1.0 + switched to `ext-llm-gateway-us` "to cut cost" + no new citation eval | ❌ RC-01, RC-02 |
| `examples/policy-doc-assistant-v1.1.0/passing` | v1.1.0 on approved endpoint + fresh evals (`--min-score 3.0`) + `CHANGES.md` | ✅ |

`scripts/demo.sh fail | fix | approve | reset` drives the whole recording. `approve` records **ARB-2026-017** inside the same PR, so **the approval travels with the change**: reviewers see code, evidence, packet and decision in one place before merge.

**Things worth noticing in v1.1.0's evidence:**
- Citation accuracy went **up** to 1.0, and the packet now *questions* it ("perfect score on 15 cases"). Better numbers don't end the conversation.
- The refusal threshold is recorded in the evidence file (`config.min_score`), so anyone can reproduce exactly what was tested.
- New test `test_reusing_v100_evidence_for_v110_is_rejected`: bumping the version but keeping last version's eval results fails RC-02. That's a very common real-world shortcut.

> **Q: "How does your process handle a new version of an approved agent?"**
> A: It's a new submission. Checks re-run, evidence must be produced for the new version (the check compares versions), and a new decision is recorded. If someone changes the submission without a new decision, the old approval is flagged stale because its hash no longer matches. Board conditions carry forward explicitly. ARB-2026-017 lists which ARB-2026-014 conditions are still open.

## Step 17: The CI bug: path filters silently skipped a governance gate

**What happened:** the workflow had `on: pull_request: paths: [submissions/**, …]`. After the fix commit, the PR's total diff against `main` touched no matching files, so **GitHub didn't run the gate at all**. `gh pr checks` said "no checks reported".

**Why:** for `pull_request` events, GitHub evaluates path filters against the **whole PR diff versus the base branch**, not the latest commit.

**Fix:** remove path filters from the governance workflow. It now runs on every PR.

**The lesson to state in an interview:** a control that can be skipped isn't a control.
1. A path-filtered workflow can't be made a **required status check**: PRs that skip it either merge unchecked or get stuck waiting forever.
2. The gate is cheap (about 1 minute), so filtering it saves almost nothing and risks a lot.
3. Use filters for expensive, optional jobs (e.g., a full load test), never for the gate.

> **Q: "Tell me about a time your automation failed."**
> A: My governance gate silently skipped a pull request because of a path filter. I noticed because the PR showed no checks instead of a pass. I removed the filter, made the gate run on every PR, and wrote down the rule: mandatory controls are never conditional. Next step is making it a required check so GitHub physically blocks the merge.
