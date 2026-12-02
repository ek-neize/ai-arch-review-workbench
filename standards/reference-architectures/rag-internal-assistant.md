# Reference Pattern: Internal RAG Assistant (`rag-internal-assistant` v1.0.0)

> Northbridge Bank is fictional. This is an independent portfolio project and does not describe any real bank's standards.

| Field | Value |
|---|---|
| Status | Approved (mock ARB decision ARB-2026-014) |
| Owner | AI Architecture Governance & Insights (fictional) |
| Machine-readable pattern | [`standards/patterns/rag-internal-assistant.pattern.json`](../patterns/rag-internal-assistant.pattern.json) (FINOS CALM 1.2) |
| Review criteria | [`standards/review-criteria.yaml`](../review-criteria.yaml) |

## 1. When to use this pattern

Use it for an assistant that **answers employee questions from approved internal documents and cites its sources**. Examples: a policy Q&A bot, an IT runbook helper, a product FAQ assistant.

Do **not** use it when the assistant must:
- write, update, send, or approve anything (tickets, emails, payments) → needs the future *Action Agent* pattern (see ADR-0001);
- serve clients directly → needs the *Client-Facing Assistant* pattern;
- handle `restricted` data → needs an on-premises variant.

## 2. Shape of the system

```
 [employee] --uses--> [assistant-ui] --HTTPS--> [rag-orchestrator] --read--> [vector-store] <-- [document-corpus]
                                                       |
                                                       +--HTTPS (classification declared)--> [llm-endpoint]
 |-------------------- internal-zone (trust boundary) -------------------|   |-- model-hosting-zone --|
```

Every box and arrow above is a required node or relationship in the CALM pattern. The CALM CLI rejects an architecture that leaves one out, changes its type, or declares anything but `read` access to the vector store.

## 3. Mandatory controls

| ID | Control | Who decides |
|---|---|---|
| RC-01 | Model endpoint is on the approved catalog and cleared for the data classification sent | Pipeline |
| RC-02 | Citation and prompt-injection evaluations attached, intact, above the minimum bar | Pipeline + reviewer (adequacy) |
| RC-03 | All tools and data access are read-only | Pipeline |
| RC-04 | Agent Card matches the CALM file; data sources are approved | Pipeline |
| RC-05 | Named owner, accountable executive, review date ≤ 12 months | Pipeline + reviewer (confirms acceptance) |

## 4. What a team submits (license-to-build package)

One folder under `submissions/<agent-id>/` containing:

1. `architecture.calm.json`: the system in CALM, validated against this pattern.
2. `agent-card.yaml`: governance metadata, validated against `agent-card.schema.v1.json`.
3. `evidence-manifest.yaml`: list of evidence files with type, producer, date and sha256.
4. `evidence/`: the actual evaluation outputs.

## 5. What blocks approval vs. what needs a reviewer

- **Blocks automatically:** CALM pattern violation, schema violation, any failed blocking criterion.
- **Always needs a reviewer:** evidence adequacy, exceptions, residual-risk acceptance for `high` tier, any deviation from this pattern.
- **"Checks passed" is not "approved".** It means the submission is ready for a reviewer.
