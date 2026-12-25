---
name: test-execution-debugging
description: Runs Playwright suites via CLI, classifies failures, runs up to 2 auto-repairs, and writes automation-summary.md.
---

# Test Execution, Diagnosis & Debugging (Step 7)

Run generated suites when `.qa-state*.json` is `AUTOMATION_EXECUTION`.

## 1. Execute, Classify & Repair
1. **Run CLI:** Standard `npx playwright test <spec-file> --reporter=list`; flake check `npx playwright test <spec-file> --project=chromium-desktop --retries=0 --repeat-each=3`. On total env downtime, transition to `BLOCKED` and halt.
2. **Classify Failures:** `[LOCATOR_DEFECT]` | `[SYNCHRONIZATION_ISSUE]` | `[TEST_DATA_ISSUE]` | `[ENVIRONMENT_ISSUE]` | `[SUSPECTED_APP_DEFECT]` | `[CONFIRMED_APP_DEFECT]`.
3. **Auto-Repair (Max 2 Reruns):** Fix only semantic locators, web-first waits, or collision-free test data. After 2 failed reruns on the same issue, stop and log as unresolved defect.
   * **Hard Bans:** Never weaken approved Expected Results, delete/comment assertions, claim Pass without exit `0`, or edit app source code unasked.

## 2. Summary & Complete
Write `reports/<module>/automation-summary.md` (Executive Summary Table, Excel `TC-xxx` -> Spec -> Result RTM, Defect Log with stack trace/screenshot/classification), then run:
```bash
qa-agent state step-complete COMPLETED --artifact automation_summary=reports/<module>/automation-summary.md "Workflow execution completed successfully"
```
