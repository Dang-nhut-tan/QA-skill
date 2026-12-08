---
name: automation-readiness
description: Ingests approved Excel workbooks, validates schema, filters Automation Ready = Yes without altering expected results, and scopes Phase 6.1.
---

# Skill: Automation Readiness Assessment (Phase 6.1)

## 1. Trigger & Inputs
* **Trigger:** User approves Step 5 Excel (`WAITING_FOR_APPROVED_TESTCASES`) and requests automation.
* **Inputs:** Approved `<module>-testcases.xlsx` and `.qa-state*.json`.

## 2. Execution Steps
1. **Human Gate 2 SHA-256 Binding:**
   * Record approval bound to the workbook's on-disk SHA-256 hash:
     `qa-agent state approve --workbook <approved_workbook.xlsx> --by human`
   * Any post-approval workbook edit triggers a hash mismatch and blocks transition.
2. **Ingest & Validate Workbook:**
   * Run `qa-agent read-approved <approved_workbook.xlsx> --ready-only -o approved-ready.json` (writes full ready cases to disk and prints a bounded summary; use `--id <TC_ID>` to inspect one case).
   * Verify `Test Cases` sheet has required columns (`Test Case ID`, `Module`, `Test Case Name`, `Preconditions`, `Test Data`, `Test Steps`, `Expected Result`, `Severity`, `Automation Ready`).
3. **Strict Filter (Zero Tampering):**
   * Select ONLY rows with `Automation Ready = Yes` (or `Có`/`True`/`1`).
   * NEVER convert `No`/empty to `Yes` and NEVER edit user-approved `Expected Result`.
4. **Reusability Classification:**
   * For ready actions, run `qa-agent discover "<action_name>" --repo "<repo_path>"` and group into: **Direct Reuse**, **Conditional Reuse**, or **New Implementation Needed** (`NOT_FOUND`).
5. **Report & Transition:**
   * Report total cases, ready count (by reuse tier), and skipped count with blockers.
   * Transition with explicit token:
     `qa-agent state transition AUTOMATION_IMPLEMENTATION "Approved Excel loaded" --approval-token <user_token>`

## 3. Failure Handling & Completion
* Missing columns / unreadable `.xlsx`: report exact error and ask user for a compliant workbook.
* `0` cases marked `Automation Ready = Yes`: halt and notify user.
* **Done when:** ≥ 1 validated ready case written to `approved-ready.json` and state is `AUTOMATION_IMPLEMENTATION`.
