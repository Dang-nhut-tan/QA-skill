---
name: api-investigation
description: Verifies backend/API gaps via direct HTTP calls and embeds sanitized request/response proof in <module>-gaps.md.
---

# Skill: Direct API & Backend Verification (Step 3B)

## 1. Purpose, Triggers & Dispatch
* **Purpose:** Verify Step 2 `[Category: Backend / Security / Data Integrity]` gaps (`GAP_ANALYSIS -> API_INVESTIGATION`) directly via deterministic HTTP/RPC calls (<500ms, zero browser overhead) and embed sanitized request/response proof directly under each `GAP-xxx` in `<module>-gaps.md` (do NOT author standalone Step 3 `.spec.ts` files).
* **Adaptive Workload (`scripts/api_workload_manager.py`):** Use `determine_api_investigation_strategy` and `format_api_chat_summary`.
  * **0 Gaps:** Skip Step 3B completely.
  * **1–2 Simple Gaps:** Execute sequentially on main thread; save full body to `scratch/api-response-<id>.json`; limit chat output to status, redacted endpoint, latency (ms), and artifact path.
  * **3+ Gaps (or 1–2 with Multi-Role RBAC, Concurrency/Idempotency, Chained Endpoints, or Large Payloads):** Delegate to `api-investigator` (`agents/api-investigator.md`) if multi-agent execution is supported.
* **Host Platform Execution Branches:**
  * **Branch A: Dedicated Subagent Delegation (`api-investigator`):** Dispatch via `invoke_subagent`, collect sanitized proof (`scratch/api-response-<id>.json`), embed into `<module>-gaps.md`, and kill subagent via `manage_subagents(Action="kill", ConversationIds=[subagent_id])`.
  * **Branch B: Sequential Main Thread Execution (Single-Agent Fallback):** Primary agent calls Node.js `fetch`, `curl`, or Playwright `request` directly and records proof in `<module>-gaps.md` (never claim a subagent was spawned without tool-call evidence).
* **Universal Evidence Guarantee:** Both branches produce identical verified HTTP proof in `reports/<module>/<module>-gaps.md` + `scratch/api-response-<id>.json`, update `.qa-state.json`, and enforce the safety & cleanup rules below.

## 2. Inputs & Prerequisites
* API endpoints/routes from `reports/<module>/module-context.md`, `GAP-xxx` list from Step 2, auth headers (`.env.local` / test fixtures; zero plaintext secrets in state), reachable Dev/Staging API, Node.js, and `@playwright/test`.

## 3. Core API Defect Taxonomy
| Defect Code | Category | Root Cause & Failure Signature |
| :--- | :--- | :--- |
| **`API-DEF-01`** | **UI Bypass (Missing Server Validation)** | UI blocks invalid input, but direct API call persists malformed payload (`200 OK`). |
| **`API-DEF-02`** | **Silent API Failure** | Backend returns `400 / 422 / 500` or unhandled exception; UI swallows error silently. |
| **`API-DEF-03`** | **RBAC / Privilege Escalation** | Low-privilege role accesses privileged endpoint without `401` / `403`. |
| **`API-DEF-04`** | **Race Condition & Idempotency Failure** | 2–5 concurrent identical requests create duplicate mutations / double-billing. |
| **`API-DEF-05`** | **Contract & Schema Inconsistency** | Returns `200 OK` with error JSON payload or unexpected types breaking client parser. |
| **`API-DEF-06`** | **Partial Update State Clobbering & Validation Drift** | `PATCH`/`PUT` omitting status/flags overwrites existing state (e.g., `hide` → `show`) or skips `POST` validation. |
| **`API-DEF-07`** | **IDOR / Cross-Scope Object Access** | Direct `:id` access/mutation bypasses ownership/tenant/role filter enforced on list endpoints. |

## 4. Production Safety Gate, Execution & Cleanup
1. **Production Safety Gate:** Auto-mutate ONLY allowlisted environments (`localhost`, `127.0.0.1`, `*.test`, `*.local`, `dev.*`, `staging.*`, `uat.*`); **HALT** and request confirmation for Production. Cap concurrency at **≤ 5 concurrent requests**. Prefix test entities with `[QA-TEST]` or `qa_<timestamp>_<uuid>`. Mask credentials (`Bearer [REDACTED]`, cookies, PII) in all logs/reports.
2. **Execute Live Probe & Record Proof:** For each `GAP-xxx`, run direct HTTP probe (`fetch` / `curl` / ephemeral Playwright `APIRequestContext` deleted right after — no standalone Step 3 repro `.spec.ts`). Save full sanitized JSON to `scratch/api-response-<id>.json` and embed method, redacted endpoint, payload, status, latency (ms), and key snippet under `### N. GAP-xxx` in `<module>-gaps.md` (attach 2–3 Step 3A `evidence/` screenshots if UI-visible). Never fabricate responses.
3. **Teardown & Probe Cleanup:** Delete every `[QA-TEST]` record via cleanup/rollback and remove temporary probe scripts after capturing sanitized proof.
4. **False Alarm Rollback Protocol:** When a live probe proves the backend rejects invalid/unauthorized requests (`400`/`401`/`403`/`409`/`422`): clean up temp probes, remove the suspected `GAP-xxx`, document it under `## 2. Verified Security Guards (GUARD-API-xxx, PASS)` in `<module>-gaps.md` with HTTP status + sanitized proof, and sync `.qa-state.json`.

## 5. State Transition
*(If UI gaps still require Step 3A verification, transition via `qa-agent state transition RUNTIME_INVESTIGATION`; otherwise advance to testcase design:)*
```bash
qa-agent state step-complete TESTCASE_GENERATION --artifact gap_analysis=reports/<module>/<module>-gaps.md "API gaps verified with live HTTP proof embedded in gaps report. Advancing to testcase design."
```
