#!/usr/bin/env bash
# Demo helper for the 3-minute recording. Run from the repo root on a PR branch.
#
#   scripts/demo.sh fail     -> submit v1.1.0 with an unapproved US endpoint and no citation eval (CI goes red)
#   scripts/demo.sh fix      -> v1.1.0 on the approved Canada Central endpoint, citation eval attached (CI goes green)
#   scripts/demo.sh approve  -> record mock board decision ARB-2026-017 for v1.1.0 (adds packet + decision file)
#   scripts/demo.sh reset    -> put v1.0.0 back and remove the v1.1.0 packet/decision (to re-record from scratch)
#
# Legacy v1.0.0 variants (used by the unit tests): fail-v1 | fix-v1
set -euo pipefail
SUB=submissions/policy-doc-assistant
V11=examples/policy-doc-assistant-v1.1.0
V10=examples/policy-doc-assistant

copy() { rm -rf "$SUB"; cp -r "$1" "$SUB"; echo "$SUB now matches $1"; }

case "${1:-}" in
  fail)    copy "$V11/failing" ;;
  fix)     copy "$V11/passing" ;;
  fail-v1) copy "$V10/failing" ;;
  fix-v1)  copy "$V10/passing" ;;
  approve)
    python -m governance.record_decision "$SUB" \
      --decision approved --decision-id ARB-2026-017 \
      --reviewer "Morgan Lee (AI Architecture, mock reviewer)" \
      --rationale "v1.1.0 closes ARB-2026-014 condition 3: out-of-scope questions are now refused (Q13). All blocking criteria pass on the approved Canada Central endpoint. Remains pilot." \
      --condition "ARB-2026-014 condition 1 still open: expand citation eval to at least 50 questions sampled from real helpdesk tickets before production." \
      --condition "ARB-2026-014 condition 2 still open: replace the author-written injection set with the shared red-team set at the 6-month review." \
      --answer "Perfect citation score on 15 cases: accepted for pilot only; this is why condition 1 stays open." \
      --answer "Owner and executive unchanged since ARB-2026-014; accountability re-confirmed (mock)."
    ;;
  reset)
    copy "$V10/passing"
    rm -f reviews/decisions/ARB-2026-017.yaml reviews/packets/policy-doc-assistant-v1.1.0.md
    echo "removed v1.1.0 decision and packet"
    ;;
  *) echo "usage: $0 fail|fix|approve|reset"; exit 2 ;;
esac
