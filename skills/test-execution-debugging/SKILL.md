---
name: test-execution-debugging
description: Runs Playwright suites via CLI, classifies failures, runs up to 2 auto-repairs, and writes automation-summary.md.
---

# Skill: Test Execution, Diagnosis & Debugging (Phase 6.4)

## 1. Purpose & Trigger
* **Trigger:** `automation-implementation` complete; `.qa-state*.json` is `AUTOMATION_EXECUTION` with project test runner CLI (`npx playwright test` / `pytest`) and target base URL ready.

## 2. Execution, Diagnosis & Controlled Auto-Repair
1. **Verify Runner & Run Tests:** Verify CLI (`npx playwright --version`), then execute targeted suite:
   * Standard run: `npx playwright test <spec-file> --reporter=list`.
   * Flakiness check (zero retry masking): `npx playwright test <spec_file> --project=chromium-desktop --retries=0 --repeat-each=3`.
   * If environment downtime blocks execution completely: transition `.qa-state.json` to `BLOCKED`, document the network/server blocker, and halt.
2. **Classify Failures:** Tag every failed test with one root cause:
   * `[LOCATOR_DEFECT]`: Selector changed, missing, or ambiguous.
   * `[SYNCHRONIZATION_ISSUE]`: Action fired before element/network readiness.
   * `[TEST_DATA_ISSUE]`: Stale/expired or colliding test data.
   * `[ENVIRONMENT_ISSUE]`: 502/503 or network timeout.
   * `[SUSPECTED_APP_DEFECT]`: Unexpected error with valid inputs.
   * `[CONFIRMED_APP_DEFECT]`: Log-verified requirement contradiction (immediately flag for developer review).
3. **Controlled Auto-Repair & Rerun Ceiling:**
   * **Allowed:** Semantic accessible locator fixes, web-first assertions / API waits, collision-resistant data generators.
   * **Rerun Limit:** Permit **at most TWO (2) verification reruns** per fix; if a test fails twice for the same issue, stop auto-repairing and log as an unresolved defect (distinguishing intermittent flakiness).
   > [!CAUTION]
   > - NEVER alter user-approved Expected Results to force a pass.
   > - NEVER delete or comment out failing assertions.
   > - NEVER claim Pass without a real green verification rerun (exit 0).
   > - NEVER modify application source code without user consent.

## 3. Deliverable & Completion
1. Write `reports/<module>/automation-summary.md` containing: Executive Summary Table (Total, Passed, Failed, Duration), Traceability Matrix (Excel `TC-xxx` -> Automated Test -> Result), and Defect Log (stack trace, screenshot link, classification).
2. Finalize workflow state in one call:
   ```bash
   qa-agent state step-complete COMPLETED --artifact automation_summary=reports/<module>/automation-summary.md "Workflow execution completed successfully"
   ```
