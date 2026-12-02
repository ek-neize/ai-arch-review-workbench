# 3-minute demo script (record this for the README)

**Story:** the Policy Assistant v1.0.0 is already approved for pilot (ARB-2026-014) with three conditions. The team now submits **v1.1.0** to close condition 3 (refuse out-of-scope questions like Q13). On the way, they also switched to a cheaper US model gateway and forgot to re-run the citation eval.

**Before recording:**
- `main` is green and holds v1.0.0. If you recorded before, run `scripts/demo.sh reset` on `main`, then commit and push.
- The dashboard is running: `streamlit run dashboard/app.py`.
- The MCP server is connected to your AI client (see the bottom of this file).
- Start the recording on the GitHub repo page.

## 0:00–0:20  Frame it

> "This is an architecture-as-code governance workbench for a fictional bank. Teams submit AI agents as pull requests. Standards become automated checks, a human board makes the judgment calls, and leaders see the whole AI estate. Everything here is synthetic."

## 0:20–1:05  1. Submit a new version (it fails)

```bash
git checkout -b policy-assistant-v1.1.0
scripts/demo.sh fail
git add submissions && git commit -m "policy-doc-assistant v1.1.0: refuse out-of-scope questions"
git push -u origin HEAD
gh pr create --fill && gh pr checks --watch
```
Open the PR, then the **Files changed** tab (show the version bump and endpoint change), then the red check's summary.

> "The team is closing a board condition, but CI blocks it for two reasons. **RC-01**: internal documents would now go to `ext-llm-gateway-us`, which isn't on the approved endpoint list. **RC-02**: there's no citation evaluation for v1.1.0. Every finding links to the exact file. CALM itself passed, because the *shape* is fine. It's the policy check against the approved catalog that catches the endpoint."

## 1:05–2:00  2. Remediate, review, approve

```bash
scripts/demo.sh fix
git add submissions && git commit -m "Use approved Canada Central endpoint; attach v1.1.0 citation eval"
git push && gh pr checks --watch
```
Green. Point at **"CHECKS PASSED: awaiting human review (not yet approved)"**.

> "Green isn't approval. Watch what happens if I try to approve a red submission…" *(optional: on camera, run `scripts/demo.sh fail` then `scripts/demo.sh approve` to show `REFUSED`, then `scripts/demo.sh fix`)*

```bash
scripts/demo.sh approve
git add reviews && git commit -m "ARB-2026-017: approve policy-doc-assistant v1.1.0 for pilot"
git push
```
Open `reviews/packets/policy-doc-assistant-v1.1.0.md` (the diagram renders on GitHub), then `reviews/decisions/ARB-2026-017.yaml`.

> "The packet now asks about a *perfect* citation score on only 15 cases. That's suspicious, not reassuring. The board approves v1.1.0 for pilot but keeps the production conditions open. The decision is bound to a hash of exactly what was reviewed, and it travels in the same PR as the change."

Merge the PR: `gh pr merge --squash --delete-branch`.

## 2:00–2:50  3. Portfolio view + MCP

Dashboard → **↻ Rebuild from Git**. Show the KPIs, the amber banner ("2 approved assets now fail checks"), *Controls that fail most often*, and the overdue exception.

In your AI client, ask:
> "Which agents have open high-severity findings?"
then
> "Show me the review for complaint-triage-agent. Who owns it, which control does it violate, and where's the evidence?"

> "The server is read-only three ways: there are only query tools, they're annotated read-only, and the database opens read-only. Sofia Chen owns it, RC-02 prompt-injection evidence is missing, and exception EX-0007 expired weeks ago. Here's the file."

## 2:50–3:00  Close

> "The design decision I care about most is where automation stops. The pipeline verifies declared data flows, allowlists and evidence integrity. People decide whether evidence is adequate and whether an exception is justified."

---

### Re-recording

```bash
git checkout main && git pull
scripts/demo.sh reset
git add submissions reviews && git commit -m "Reset demo to v1.0.0" && git push
```

### Connecting the MCP server

**Claude Code** (run from the repo root):
```bash
claude mcp add ai-governance -- python -m mcp_server.server --rebuild
```

**Claude Desktop** (`claude_desktop_config.json`):
```json
{
  "mcpServers": {
    "ai-governance": {
      "command": "/absolute/path/to/ai-arch-review-workbench/.venv/bin/python",
      "args": ["-m", "mcp_server.server", "--rebuild"],
      "cwd": "/absolute/path/to/ai-arch-review-workbench",
      "env": { "WORKBENCH_REPO_URL": "https://github.com/<you>/ai-arch-review-workbench/blob/main" }
    }
  }
}
```
Point `command` at the virtual-environment Python so the client finds the installed packages.

No AI client handy? `python -m mcp_server.demo_client` speaks MCP over stdio and asks the same two questions.
