---
name: api-investigation
description: >-
  Verifies discovered requirement gaps, backend vulnerabilities, and data contract discrepancies directly
  at the API/RPC/REST level using Playwright APIRequestContext or HTTP clients. Authors standalone executable
  Playwright API bug reproduction scripts (tests/repro/<module>-api-gap-<id>.spec.ts), provides 1-click terminal
  reproduction commands, detects silent API failures, bypasses of UI validation, and enforces immediate gap elimination
  and rollback when the API operates safely according to business rules.
---

# Skill: Direct API & Backend Service Verification & Reproduction (Step 3B)

## 1. Description & Trigger Conditions
* **Purpose:** Proactively verify requirement gaps, authorization boundaries, and data integrity constraints directly at the backend API, RPC, or REST endpoint level — completely bypassing the browser UI.
  * While `playwright-investigation` (Step 3A) verifies screen interactions and visual flows, `api-investigation` (Step 3B) exposes server-side defensive robustness:
    1. **Bypass of UI Validation:** Frontend disables submit button or enforces regex validation, but calling the raw API endpoint allows invalid, out-of-range, or malicious payloads to persist.
    2. **Silent API Failures:** Backend endpoint returns `400 / 422 / 500` or crashes with an unhandled exception, but frontend UI swallows the failure without displaying user feedback.
    3. **Data Contract & Security Flaws:** Leakage of sensitive PII fields, absence of idempotency keys causing duplicate records, or broken Role-Based Access Control (RBAC).
  * Authors standalone, deterministic, executable Playwright API reproduction specs (`tests/repro/<module>-api-gap-<id>.spec.ts`) without browser launch overhead (< 500ms execution).
* **Triggers:**
  * Identified API/Backend gap items from Step 2 (`requirement-gap-analysis`).
  * Gaps tagged with `[Category: Backend / Security / Data Integrity]`.
  * State transitions from `GAP_ANALYSIS` $\rightarrow$ `API_INVESTIGATION`.

### 1.1. Adaptive Workload Threshold & Capability-Aware Dispatch
*Use `scripts/api_workload_manager.py` (`determine_api_investigation_strategy`, `format_api_chat_summary`) to select dispatch mode automatically and redact sensitive URL params in chat.*
* **Workload Thresholds:**
  - **0 Gaps:** Skip API investigation completely.
  - **1–2 Independent API Gaps:** Primary agent executes sequentially. Full response bodies must be written to artifact/scratch (`scratch/api-response-<id>.json`). Chat output is strictly bounded to: HTTP status, redacted endpoint, latency (ms), and artifact path.
  - **3+ Gaps:** Delegate to dedicated ephemeral subagent `api-investigator` (`agents/api-investigator.md`) if host supports multi-agent execution.
  - **Early Subagent Delegation (1–2 Gaps):** Immediate subagent delegation is authorized regardless of gap count if any of the following complexity triggers are present:
    1. Multi-role / RBAC boundary verification.
    2. Concurrency, race condition, or idempotency testing.
    3. Chained multi-endpoint dependencies.
    4. Large payloads or responses that threaten context pollution.
* **Host Platform Execution Branches:**
  - **Branch A: Dedicated Subagent Delegation (`api-investigator`):**
    When running in an environment supporting native subagent spawning (`invoke_subagent`):
    * Dispatch investigation task to subagent `api-investigator` (`agents/api-investigator.md`).
    * Subagent operates strictly within HTTP network calls and `tests/repro/` spec authoring.
    * Upon completion, parent collects verified reproduction specs and terminates subagent session via `manage_subagents(Action="kill")`.
  - **Branch B: Sequential Main Thread Execution (Single-Agent Fallback):**
    When running in a standard single-agent environment (Claude Code, Cursor, standalone Playwright CLI):
    * The primary agent executes the API dispatch sequentially using Playwright `request` fixture or Node.js `fetch`.
    * Directly authors `tests/repro/<module>-api-gap-<id>.spec.ts` with explicit assertions replicating the bug.
    * Strictly prohibited from claiming a subagent was spawned without tool-call evidence.
* **Universal Evidence Guarantee:** Both branches produce the identical verified artifact `tests/repro/<module>-api-gap-<id>.spec.ts` and update `.qa-state.json`. Production Safety Gate, concurrency cap of 5, `[QA-TEST]` data prefix, mandatory teardown hooks, and pre-delivery CLI verification (`npx playwright test`) are strictly preserved.

---

## 2. Inputs & Prerequisites
* **Required Inputs:**
  * Target module API endpoints, RPC functions, or REST routes discovered in Step 1 (`module-context.md`).
  * List of identified `clarification_issues` (`GAP-xxx`) from Step 2.
  * Authentication headers / tokens (derived from `.env.local`, test fixtures, or login session).
* **Prerequisites:**
  * Staging / Dev server API reachable.
  * Node.js and `@playwright/test` installed.
  * Zero plaintext credentials in state files.

---

## 3. Core API Defect Taxonomy

| Defect Code | Category | Root Cause & Failure Signature |
| :--- | :--- | :--- |
| **`API-DEF-01`** | **UI Bypass (Missing Server-side Validation)** | UI blocks input (disabled button, client regex), but direct API call accepts malformed payload, returning `200 OK` and persisting dirty data. |
| **`API-DEF-02`** | **Silent API Failure (Swallowed Backend Error)** | Backend returns `400 / 422 / 500` or uncaught exception, but frontend displays no error toast or alert, leaving users stranded or assuming success. |
| **`API-DEF-03`** | **RBAC / Privilege Escalation** | Low-privilege role calls high-privilege administrative endpoint without receiving HTTP `401 Unauthorized` or `403 Forbidden`. |
| **`API-DEF-04`** | **Race Condition & Idempotency Failure** | 2-5 concurrent requests sent with identical idempotency token produce duplicate database records or double-billing mutations. |
| **`API-DEF-05`** | **Contract & Schema Inconsistency** | Endpoint returns HTTP `200 OK` but body contains `{ "error": true, "message": "Failed" }` (anti-pattern), or returns unexpected types causing frontend parser crash. |

---

## 4. Step-by-Step Execution Instructions

### 4.0. Production Safety Gate (Pre-Execution Protection)
Prior to dispatching any state-mutating HTTP requests (`POST`, `PUT`, `DELETE`, `PATCH`), database seeding, or concurrency tests:
1. **Target Environment Classification:**
   - Verify target base URL against allowlisted environments (`localhost`, `127.0.0.1`, `*.test`, `*.local`, `dev.*`, `staging.*`, `uat.*`).
   - If target domain is **Production** or unverified: **HALT EXECUTION IMMEDIATELY**. Ask for explicit user confirmation before proceeding with any mutation.
2. **Deterministic Test Data Prefix:**
   - All payload entities (e.g. usernames, invoice numbers, test titles) MUST include the prefix `[QA-TEST]` or `qa_<timestamp>_<uuid>` for collision resistance and safe bulk purging.
3. **Mandatory Teardown / Cleanup:**
   - Every mutation spec must include an automated cleanup routine (`afterAll` delete endpoint call) or document a rollback plan.
4. **Token & Credential Redaction:**
   - Prohibit printing raw tokens, authorization headers, or environment variables to console/logs. All logging must mask credentials (`Bearer [REDACTED]`).
5. **Concurrency Ceiling:**
   - Concurrency tests must be capped at a maximum of **5 concurrent requests** per batch to prevent system disruption.

### 4.1. Author Standalone Playwright API Reproduction Script
* Every identified API gap MUST have an isolated, standalone executable script under `tests/repro/`:
  - Path format: `tests/repro/<module>-api-gap-<id>.spec.ts`
  - Structure:
    ```typescript
    import { test, expect } from '@playwright/test';

    /**
     * Bug Reproduction Script: GAP-API-<id>
     * Title: <Short Title>
     * Category: UI Bypass / Silent Failure / RBAC Flaw
     *
     * 1-Click Reproduction:
     *   npx playwright test tests/repro/<module>-api-gap-<id>.spec.ts --project=chromium-desktop
     */
    test.describe('GAP-API-<id>: <Description>', () => {
      test('reproduces backend vulnerability when calling endpoint directly with invalid payload', async ({ request }) => {
        // 1. Prepare Target Endpoint & Headers
        const endpoint = '/api/v1/target-endpoint';
        const authHeaders = {
          'Authorization': `Bearer ${process.env.TEST_TOKEN || ''}`,
          'Content-Type': 'application/json',
        };

        // 2. Dispatch Direct API Call (Bypassing UI)
        const response = await request.post(endpoint, {
          headers: authHeaders,
          data: {
            // Fault payload or unauthorized parameters
            invalid_field: -999,
          },
        });

        // 3. Assert Bug Reproduction:
        // A vulnerable backend accepts invalid payload (status 200/201),
        // whereas a secure backend MUST reject with 400/422/403.
        const status = response.status();
        const body = await response.json().catch(() => ({}));
        
        console.log(`[API PROOF] Status: ${status}`, body);

        // Expectation: If bug exists, server wrongly returns 200 OK
        expect(status, 'GAP Confirmed: Backend accepted invalid payload without validation!').toBe(200);
      });
    });
    ```

### 4.2. Mandatory Pre-Delivery Execution Gate
> [!CRITICAL]
> **STRICT ZERO-BROKEN-CODE POLICY:**
> The AI agent MUST execute a live test run before presenting the script to the user:
> ```bash
> npx playwright test tests/repro/<module>-api-gap-<id>.spec.ts --project=chromium-desktop
> ```
> * Confirm: 0 syntax errors, 0 network host resolution crashes.
> * If the test script crashes due to harness defects, fix immediately before embedding into `<module>-gaps.md`.

---

### 4.3. Valuable Repro Guard Retention & False Alarm Elimination Protocol
> [!NOTE]
> **PROVEN BACKEND SAFETY -> RETAIN VALUABLE GUARD TEST IN `tests/guards/`:**
> When calling the live API, if the backend operates securely (e.g. returns `400 Bad Request`, `403 Forbidden`, `422 Unprocessable Entity`, or strictly enforces business constraints):
> 1. **Differentiate Script Quality:**
>    * **Defective / Broken Script:** If the script failed due to syntax errors, wrong endpoints, or broken mock setups $\rightarrow$ **DELETE immediately** to avoid test rot.
>    * **Valuable Security Guard Verification:** If the script accurately tested an attack or invalid payload and proved the backend successfully defended itself $\rightarrow$ **DO NOT DELETE!**
> 2. **Migrate to Permanent Regression Guards (`tests/guards/`):**
>    * Move spec file to `tests/guards/<module>-guard-<id>.spec.ts`.
>    * Rebrand Issue ID from `GAP-API-<id>` to `GUARD-API-<id>`.
>    * Update test assertion to verify guard success (e.g. `expect(status).toBe(400)`).
>    * Register guard: `python scripts/state_manager.py register-guard GUARD-API-<id> "<Title>" "tests/guards/<module>-guard-<id>.spec.ts"`.
> 3. **Synchronize Gap Catalogue & State:**
>    * Remove suspected gap from `Identified Gaps (GAP-xxx)` in `<module>-gaps.md`.
>    * Document under `## 2. Verified Security Guards (GUARD-API-xxx, PASS)`.
>    * Synchronize `.qa-state.json`, ensuring zero false alarm defects pass to testcase design while retaining permanent automated regression protection.

---

## 5. Deliverables & State Transition
1. **Report Update:** Embed 1-click execution commands and API status proof into `<module-name>-gaps.md`.
2. **Terminal Reproduction Commands:**
   ```bash
   # 1-Click Playwright API test execution:
   npx playwright test tests/repro/<module>-api-gap-<id>.spec.ts --project=chromium-desktop
   ```
3. **State Transition:**
   ```bash
   python scripts/state_manager.py transition TESTCASE_GENERATION "API gaps verified with standalone reproduction specs. Advancing to testcase design."
   ```
