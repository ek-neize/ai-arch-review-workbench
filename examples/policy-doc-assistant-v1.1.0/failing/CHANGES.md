# policy-doc-assistant: change log

## 1.1.0 (submitted 2026-12-01)
- Raises the refusal threshold from 2.0 to 3.0 so out-of-scope questions are refused instead of
  answered with a weak citation. Addresses **condition 3** of board decision ARB-2026-014 (case Q13).
- Switched model endpoint to a lower-cost gateway.
- Re-ran prompt-injection evaluation.
- Still pilot. Conditions 1 (50-question eval) and 2 (independent red-team set) remain open for production.

## 1.0.0
- Initial submission. Approved for pilot by ARB-2026-014 with three conditions.
