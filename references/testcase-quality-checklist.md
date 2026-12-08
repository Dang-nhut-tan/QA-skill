# Test Case Quality Checklist

Verify every designed test case against this checklist before Excel export:

1. **ID & Clarity:** Unique stable ID (`TC-<MOD>-001`); action-oriented user-facing title; business Vietnamese phrasing per `references/business-terminology-guide.md` (no raw jargon like `web_anon`, `call RPC`, `DB row`); one primary verification objective per case.
2. **Preconditions & Data:** Explicit starting state (account, role, flags) and concrete input values (lengths, boundaries, mock IDs).
3. **Test Steps:** Chronologically numbered (`1., 2., 3.`), executable on screen by non-technical testers; actions only (no assertions mixed into steps).
4. **Expected Result:** Measurable and verifiable (exact UI feedback/message/redirect + Tier 2 persisted state); reflects agreed spec rather than buggy current behavior.
5. **Severity:** Standard values (`Critical`/`Blocker`, `Major`, `Minor`) per `references/severity-guidelines.md`, strictly separate from Risk Priority (`P0`/`P1`/`P2`).
6. **Automation Readiness:** `Yes` only when expected result is unambiguous, code-assertable (DOM/API/URL/DB), free of insurmountable blockers (3rd-party CAPTCHA, unmockable physical SMS/biometrics), and cleanly isolated. If `No`, fill `Automation Blocker`.
7. **Coverage-First & ISTQB Tiers (Option C):** **Zero Fixed Count Quotas** — activate EP + BVA (Tier S), + State Transition & Negative Validation (Tier M), + **Decision Table** & Concurrency/RBAC (Tier L) per `references/risk-based-coverage-matrix.md`. Group by sub-flow if > ~40 cases without dropping coverage.
8. **Execution Status (Column M):** Valid values `Pass`, `Fail`, `Pending`, `Skip`. Always export as `Pending`; mark `Pass`/`Fail`/`Skip` only after live execution.
9. **Traceability & Deduplication:** `orphan_requirements == 0`, `orphan_testcases == 0` (every case cites a verified spec/gap/AST symbol), `duplicate_groups == 0`.
