# ADR-0001: The internal RAG reference pattern permits document retrieval but excludes write access

- **Status:** Accepted (mock AI Architecture Review Board, ARB-2026-014)
- **Date:** 2026-11-30
- **Scope:** `rag-internal-assistant` v1.0.0 (Northbridge Bank, fictional)

## Context

Teams want one approved pattern they can build against without a full bespoke review. The first and most common request is an assistant that answers employee questions from internal documents. Several teams also asked for "small" write actions: filing a ticket, updating a FAQ, emailing a summary.

A model's output is probabilistic and can be steered by text inside retrieved documents (indirect prompt injection). When the assistant can only **read**, a bad output is a wrong answer that a human sees and can ignore. When it can **write**, a bad output becomes an action in a system of record, possibly triggered by a planted instruction in a document.

## Decision

The pattern allows:
- read-only similarity search over an approved, classified document corpus;
- sending retrieved passages to an approved model endpoint whose classification ceiling covers the corpus;
- returning an answer with citations to the employee.

The pattern does **not** allow any tool or data relationship with write permission. This is enforced twice:
1. the CALM pattern requires `access-mode: read` on the orchestrator → vector-store relationship;
2. review criterion RC-03 fails any Agent Card tool whose `permission` is not `read`.

## Consequences

- ✅ Teams with read-only use cases get a fast path: pass the automated checks, then a light human review.
- ✅ The risk analysis for the pattern stays small and reusable, since one threat model covers every instance.
- ⚠️ Teams that need actions must wait for a separate *Action Agent* pattern (human-in-the-loop confirmation, scoped credentials, audit log, rollback) or request a bespoke review.
- ⚠️ Pressure to grant exceptions for "harmless" writes is expected. The board's position: an exception to RC-03 is a pattern change, not an exception, so it is not granted under this pattern.

## Alternatives considered

1. **Allow writes behind a confirmation button.** Rejected for v1: it is the right answer for the Action Agent pattern, but it adds UI, identity and audit requirements that most read-only teams don't need.
2. **Allow an allowlist of low-risk writes.** Rejected: "low-risk" is context-dependent and would turn every review into a debate. That defeats the point of a reusable pattern.
