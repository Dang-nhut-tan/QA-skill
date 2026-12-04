---
name: api-investigation
description: Verifies backend/API gaps via direct HTTP calls and records sanitized request/response proof directly in <module>-gaps.md at Step 3B.
---

# Skill: Direct API & Backend Service Verification & Reproduction (Step 3B)

## 1. Description & Trigger Conditions
* **Purpose:** Proactively verify requirement gaps, authorization boundaries, and data integrity constraints directly at the backend API, RPC, or REST endpoint level — completely bypassing the browser UI.
  * While `playwright-investigation` (Step 3A) verifies screen interactions and visual flows, `api-investigation` (Step 3B) exposes server-side defensive robustness:
    1. **Bypass of UI Validation:** Frontend disables submit button or enforces regex validation, but calling the raw API endpoint allows invalid, out-of-range, or malicious payloads to persist.
    2. **Silent API Failures:** Backend endpoint returns `400 / 422 / 500` or crashes with an unhandled exception, but frontend UI swallows the failure without displaying user feedback.
    3. **Data Contract & Security Flaws:** Leakage of sensitive PII fields, absence of idempotency keys causing duplicate records, or broken Role-Based Access Control (RBAC).
  * Executes deterministic, direct HTTP/API verification (< 500ms per call, zero browser overhead) and embeds sanitized request/response proof directly under each `GAP-xxx` in `<module>-gaps.md` (no standalone Step 3 repro `.spec.ts` files).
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
    * Subagent operates strictly within live HTTP network calls and writes sanitized proof artifacts (`scratch/api-response-<id>.json`).
    * Upon completion, parent collects verified HTTP proof, embeds it into `<module>-gaps.md`, and terminates subagent session via `manage_subagents(Action="kill", ConversationIds=[subagent_id])`.
  - **Branch B: Sequential Main Thread Execution (Single-Agent Fallback):**
    When running in Single-thread fallback mode (without native subagent delegation):
    * The primary agent executes the API dispatch sequentially using Node.js `fetch`, `curl`, or Playwright `request`.
    * Directly records sanitized HTTP request/response proof under the corresponding `GAP-xxx` in `<module>-gaps.md`.
    * Strictly prohibited from claiming a subagent was spawned without tool-call evidence.
* **Universal Evidence Guarantee:** Both branches produce the identical verified HTTP evidence embedded in `<module>-gaps.md` (with full response payload saved to `scratch/api-response-<id>.json`) and update `.qa-state.json`. Production Safety Gate, concurrency cap of 5, `[QA-TEST]` data prefix, mandatory teardown cleanup, and credential redaction are strictly preserved.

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

### 4.1. Execute Direct Live API Verification & Capture Sanitized Proof
* For every identified API/backend gap (`GAP-xxx`), execute a direct live HTTP probe (Node.js `fetch`, `curl`, or an ephemeral Playwright `APIRequestContext` call deleted immediately afterward — **do NOT author standalone Step 3 repro `.spec.ts` files**):
  - Save full sanitized response bodies to `scratch/api-response-<id>.json` (mask `Authorization`, cookies, API keys, and PII).
  - Record exact method, redacted endpoint, request payload, HTTP status code, latency (ms), and key response snippet directly under `### N. GAP-xxx` in `<module>-gaps.md`.
  - If the backend defect also manifests in the UI (e.g., `API-DEF-02` silent failure), coordinate with Step 3A to embed 2–3 red-annotated `evidence/` screenshots alongside the HTTP proof in `<module>-gaps.md`.

### 4.2. Cleanup & Verification Integrity
> [!CRITICAL]
> **STRICT CLEANUP & EVIDENCE POLICY:**
> * Execute teardown cleanup for every `[QA-TEST]` record created during verification.
> * Delete any temporary probe script after saving sanitized evidence to `<module>-gaps.md` and `scratch/api-response-<id>.json`.
> * Never fabricate HTTP responses; every status code and body snippet must come from an observed live run.

---

### 4.3. Safe Backend Verification & False Alarm Rollback Protocol
> [!NOTE]
> **PROVEN BACKEND SAFETY -> ROLL BACK TO VERIFIED SECURITY GUARD IN `<module>-gaps.md`:**
> When calling the live API, if the backend operates securely (e.g. returns `400 Bad Request`, `403 Forbidden`, `422 Unprocessable Entity`, or strictly enforces business constraints):
> 1. **Clean Up Temporary Probes:** Delete any temporary probe scripts after capturing the verified HTTP rejection proof.
> 2. **Synchronize Gap Catalogue & State:**
>    * Remove the suspected gap from active `GAP-xxx` items in `<module>-gaps.md`.
>    * Document it under `## 2. Verified Security Guards (GUARD-API-xxx, PASS)` with exact HTTP status and sanitized response evidence.
>    * Synchronize `.qa-state.json` so zero false-alarm defects enter testcase design.

---

## 5. Deliverables & State Transition
1. **Report Update:** Embed sanitized HTTP request/response proof (status, redacted endpoint, payload, latency, and observed defect behavior) directly under each `GAP-xxx` in `<module-name>-gaps.md`.
2. **State Transition:**
   ```bash
   qa-agent state step-complete TESTCASE_GENERATION --artifact gap_analysis=<module-name>-gaps.md "API gaps verified with live HTTP proof embedded in gaps report. Advancing to testcase design."
   ```
