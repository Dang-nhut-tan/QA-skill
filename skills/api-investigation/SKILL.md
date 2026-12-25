---
name: api-investigation
description: Verifies backend/API gaps via direct HTTP calls and embeds sanitized request/response proof in <module>-gaps.md.
---

# Direct API & Backend Verification (Step 3B)

Verify backend/security/data gaps (`GAP_ANALYSIS -> API_INVESTIGATION`) via direct HTTP calls (<500ms, zero browser overhead) and embed sanitized proof in `<module>-gaps.md` (no Step 3 `.spec.ts`).

## 1. Adaptive Workload Dispatch (`api_workload_manager.py`)
* **0 Gaps:** Skip Step 3B. **1–2 Simple Gaps:** Run sequentially on main thread. **3+ Gaps (or RBAC/concurrency/chained):** Delegate to `api-investigator` (`agents/api-investigator.md`).
* **Branch A: Dedicated Subagent Delegation (`api-investigator`):** `invoke_subagent` -> collect `scratch/api-response-<id>.json` -> embed in `<module>-gaps.md` -> `manage_subagents(Action="kill", ...)`.
* **Branch B: Sequential Main Thread Execution:** Call `fetch`, `curl`, or Playwright `request` directly (never claim subagent dispatch without tool evidence).
* **Universal Evidence Guarantee:** Both branches produce identical proof in `<module>-gaps.md` + `scratch/api-response-<id>.json` and update `.qa-state*.json`.

## 2. Core API Defect Taxonomy
| Code | Category | Failure Signature |
| :--- | :--- | :--- |
| **`API-DEF-01`** | UI Bypass | UI blocks invalid input, direct API persists (`200 OK`). |
| **`API-DEF-02`** | Silent API Failure | Backend returns `400/422/500`; UI swallows error silently. |
| **`API-DEF-03`** | RBAC / Privilege Escalation | Wrong role accesses privileged endpoint without `401`/`403`. |
| **`API-DEF-04`** | Race / Idempotency | 2–5 concurrent identical requests create duplicates/double-billing. |
| **`API-DEF-05`** | Contract / Schema Drift | `200 OK` with error JSON or unexpected types. |
| **`API-DEF-06`** | Partial Update Clobbering | `PATCH`/`PUT` omitting flags overwrites state or skips `POST` validation. |
| **`API-DEF-07`** | IDOR / Scope Bypass | Direct `:id` access bypasses owner/tenant filter on list endpoint. |

## 3. Execution, Safety & Guard Rollback
1. **Safety (`rules/AGENTS.md`):** Mutate only `local`/`test`/`staging` (HALT on Production); concurrency <= 5; `[QA-TEST]` prefix + teardown; redact tokens/PII (`Bearer [REDACTED]`).
2. **Probe & Embed:** Save full sanitized JSON to `scratch/api-response-<id>.json`; embed method, redacted endpoint, payload, status, latency (ms), and key snippet under `### N. GAP-xxx` in `<module>-gaps.md`. Delete temp probes.
3. **False Alarm Rollback Protocol:** When backend properly rejects invalid/unauthorized requests (`400`/`401`/`403`/`409`/`422`), remove from `GAP-xxx` and record under `## 2. Verified Security Guards (GUARD-API-xxx, PASS)` with HTTP status + sanitized proof.
4. **Transition:** Move to `RUNTIME_INVESTIGATION` if UI gaps remain, else `qa-agent state step-complete TESTCASE_GENERATION --artifact gap_analysis=reports/<module>/<module>-gaps.md "API gaps verified with HTTP proof"`.
