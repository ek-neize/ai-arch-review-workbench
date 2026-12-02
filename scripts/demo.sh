#!/usr/bin/env bash
# Demo helper: put the Policy Assistant submission into its "before" or "after" state.
#   scripts/demo.sh fail   -> unapproved US endpoint + missing citation evidence (CI goes red)
#   scripts/demo.sh fix    -> approved Canadian endpoint + citation eval attached (CI goes green)
set -euo pipefail
case "${1:-}" in
  fail) SRC=examples/policy-doc-assistant/failing ;;
  fix)  SRC=examples/policy-doc-assistant/passing ;;
  *) echo "usage: $0 fail|fix"; exit 2 ;;
esac
rm -rf submissions/policy-doc-assistant
cp -r "$SRC" submissions/policy-doc-assistant
echo "submissions/policy-doc-assistant now matches $SRC"
