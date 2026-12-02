# 3-minute demo script (record this for the README)

Setup before recording: repo pushed to GitHub, `pip install -r requirements.txt && npm ci`, the MCP server connected to your AI client (see bottom), dashboard running (`streamlit run dashboard/app.py`). Start the recording on the GitHub repo page.

## 0:00–0:20  Frame it

> "This is an architecture-as-code governance workbench for a fictional bank. Teams submit AI agents as pull requests. Standards become automated checks, a human board makes the judgment calls, and leaders see the whole AI estate. Everything here is synthetic."

## 0:20–1:10  1. Submit an agent (it fails)

```bash
git checkout -b submit-policy-assistant
scripts/demo.sh fail
git add submissions && git commit -m "Submit policy-doc-assistant v1.0.0" && git push -u origin HEAD
```
Open the PR, then the red check, then the job summary.

> "The CALM file is structurally valid. It matches the approved RAG pattern. But the policy checks caught two things. **RC-01**: documents marked *internal* go to `ext-llm-gateway-us`, which isn't on the approved endpoint list. **RC-02**: there's no citation evaluation. Every finding links to the exact file and line."

## 1:10–2:00  2. Remediate and review

```bash
scripts/demo.sh fix
git add submissions && git commit -m "Use approved Canada Central endpoint; attach citation eval" && git push
```
Green check. Point at the summary line: **"CHECKS PASSED: awaiting human review (not yet approved)"**.

Open `reviews/packets/policy-doc-assistant-v1.0.0.md` (the diagram renders on GitHub).

> "Green doesn't mean approved. The packet turns the evidence into questions for the reviewer. For example, case Q13 should have been refused and wasn't. The pipeline raises it; a human decides if it's acceptable."

Show `reviews/decisions/ARB-2026-014.yaml`.

> "The board approved it for pilot with three conditions. The decision is bound to a hash of exactly what was reviewed. If the team changes the submission later, the approval shows as stale. And the tool refuses to record 'approved' while any blocking check fails."

On the dashboard, show the portfolio table: the **checks** column and the **review** column are separate.

## 2:00–2:50  3. Portfolio view + MCP

On the dashboard, show the KPIs, the amber banner ("2 approved assets now fail checks"), *Controls that fail most often*, and the overdue exception.

In your AI client (Claude with the MCP server connected), ask:
> "Which agents have open high-severity findings?"
then
> "Show me the review for complaint-triage-agent. Who owns it, which control does it violate, and where's the evidence?"

> "This server is read-only three ways: there are only query tools, they're annotated read-only, and the database connection is opened read-only. It answers with links to the evidence. Sofia Chen owns it, RC-02 prompt-injection evidence is missing, and exception EX-0007 expired 47 days ago."

## 2:50–3:00  Close

> "The design decision I care about most is where automation stops. The pipeline verifies declared data flows, allowlists and evidence integrity. People decide adequacy and exceptions."

---

### Connecting the MCP server

**Claude Code:**
```bash
claude mcp add ai-governance -- python -m mcp_server.server --rebuild
```
(run from the repo root)

**Claude Desktop** (`claude_desktop_config.json`):
```json
{
  "mcpServers": {
    "ai-governance": {
      "command": "python",
      "args": ["-m", "mcp_server.server", "--rebuild"],
      "cwd": "/absolute/path/to/ai-arch-review-workbench",
      "env": { "WORKBENCH_REPO_URL": "https://github.com/<you>/ai-arch-review-workbench/blob/main" }
    }
  }
}
```

No AI client handy? `python -m mcp_server.demo_client` speaks MCP over stdio and asks the same two questions.
