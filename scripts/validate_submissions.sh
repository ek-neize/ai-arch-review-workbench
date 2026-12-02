#!/usr/bin/env bash
# Runs both gates for every submission folder given (default: all under submissions/).
#   Gate 1: FINOS CALM CLI  -> is the architecture a valid instance of the approved pattern?
#   Gate 2: Python checks   -> do the five review criteria pass?
set -uo pipefail
CALM="${CALM:-calm}"                       # override with CALM="npx calm" locally
PATTERN=standards/patterns/rag-internal-assistant.pattern.json
MAPPING=calm-url-mapping.json
SUBS=("$@"); [ ${#SUBS[@]} -eq 0 ] && SUBS=(submissions/*/)
status=0
for s in "${SUBS[@]}"; do
  s="${s%/}"
  echo "=== CALM pattern validation: $s"
  if ! $CALM validate -p "$PATTERN" -a "$s/architecture.calm.json" -u "$MAPPING" -f pretty; then
    status=1
  fi
done
echo "=== Python governance checks"
python -m governance.run_checks "${SUBS[@]%/}" --markdown governance-report.md --json governance-findings.json || status=1
exit $status
