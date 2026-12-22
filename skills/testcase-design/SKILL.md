---
name: testcase-design
description: Designs coverage-first Vietnamese ISTQB test cases, audits traceability/path coverage, exports 3-sheet Excel, and halts at Gate 2.
---

# Skill: Test Case Design, Review & Excel Export (Steps 4–5)

## 1. Purpose, Triggers & References
* **Purpose:** Derive high-leverage test cases organically from verified requirements, AST branches, and Step 3 findings using **Coverage-First, Risk-Tiered ISTQB Techniques (Option C — zero fixed count quotas)** in accessible business Vietnamese.
* **Triggers:** Entering `TESTCASE_GENERATION` after Step 3 (or Gate 1 resolution).
* **Inputs:** `reports/<module>/module-context.md`, `reports/<module>/<module>-gaps.md`, `.qa-state*.json`.
* **References** *(core rules are summarized below; consult `qa-agent path <rel-path>` only on demand, e.g., `references/business-terminology-guide.md` for unfamiliar jargon)*: `references/risk-based-coverage-matrix.md`, `references/severity-guidelines.md`, `references/testcase-quality-checklist.md`, `references/business-terminology-guide.md`, `references/traceability-guide.md`.

## 2. Coverage-First ISTQB Activation (Option C)
* **Zero Fixed Quotas:** Never pad simple modules and never truncate valid BVA/EP/Decision Table cases to hit an arbitrary number. If a module legitimately exceeds ~40 cases, group by sub-flow or suggest splitting at Gate 2 — never drop coverage.
* **Activate by Complexity Tier:**
  * **Tier S (Simple — 1-step forms, lookup, basic edit):** Happy Path + **Equivalence Partitioning (EP)** + **Boundary Value Analysis (BVA)** (`min-1`, `min`, `max`, `max+1`).
  * **Tier M (Standard — Multi-step forms, search/filter, booking, uploads, rate limits):** Tier S + **State Transition Testing** (valid/invalid, reload/back) + **Error Guessing / Negative Validation**.
  * **Tier L (Complex / Core — Payments, billing, multi-tier approval, RBAC/consent, distributed sync):** Tier M + **Decision Table Testing** (`Role × State × Rule`) + **Concurrency / Race & RBAC Boundaries**.
* **Severity vs. Priority:** `Severity` (`Critical`/`Major`/`Minor`) measures defect harm per `references/severity-guidelines.md` (never a quota). `Risk Priority` (`P0`/`P1`/`P2`) drives execution order.

## 3. Business Vietnamese Phrasing & Schema Standard
* **Vietnamese Business Language (MANDATORY — `references/business-terminology-guide.md`):** Draft all human-readable Excel cells (`Module`, `Test Case Name`, `Preconditions`, `Test Data`, `Test Steps`, `Expected Result`, `Automation Blocker`, `Notes`, Sheet 2 Gaps, Sheet 3 Summary) in clear, non-IT **tiếng Việt nghiệp vụ** (business Vietnamese). Keep only column headers, `Test Case ID`, `Requirement Reference` symbols, and schema dropdown enums (`Critical`/`Major`/`Minor`, `Yes`/`No`, `Pass`/`Fail`/`Pending`/`Skip` — default `Pending`) in schema format.
* **Ban Raw Dev Jargon:** Replace internal terms (*"flood brake"*, *"silent drop"*, *"web_anon"*, *"RPC"*, *"DB row not inserted"*, *"insufficient_privilege"*) with plain user/business outcomes.
* **Actionable Steps & Two-Tier Expected Results:** Number steps chronologically (`1. Mở màn hình...`, `2. Nhập...`, `3. Bấm...`). Specify **Tầng 1** (on-screen feedback) and **Tầng 2** (persisted state, if applicable).
* **Exact 13-Column JSON Schema:** Inspect canonical Vietnamese field examples via `qa-agent export-testcases --schema --compact` (includes `path_ref`); save draft JSON to `scratch/<module>-testcases.json`.

## 4. Grey-Box Path Coverage, Traceability & Transition
1. **Basis Paths:** Run `qa-agent path-coverage --analyze reports/<module>/module-context.md --compact` to compute $V(G)$ and enumerate `PATH-01`, `PATH-02`... Cover every feasible path (justify impossible branches in `infeasible_paths`). Merge overlapping White-Box and Black-Box flows into ONE case carrying both refs, and add distinct Black-Box BVA/EP/Decision Table cases so `total_unique_testcases > white_box_baseline_count`.
2. **Bidirectional Traceability (`references/traceability-guide.md`):** Enforce `orphan_requirements == 0`, `orphan_testcases == 0` (every case cites a verified spec/gap/AST symbol), and `duplicate_groups == 0` (validated at Step 5 via `qa-agent traceability` & `qa-agent path-coverage`).
3. **Transition State:** `qa-agent state transition TESTCASE_REVIEW "Generated coverage-first Vietnamese test suite with 100% traceability"`. If severe spec ambiguity blocks design, route back to Step 2.

## 5. Review Audit, 3-Sheet Excel Export & Mandatory Human Gate 2 (Step 5)
1. **Recommended 1-Turn Verified Export Pipeline:** Verify traceability + Grey-Box path coverage + business Vietnamese jargon + export 3-sheet Excel + halt at Gate 2 in one command:
   `qa-agent export-testcases scratch/<module>-testcases.json reports/<module>/<module>-testcases.xlsx --verify-all --module-context reports/<module>/module-context.md --halt-gate2 --compact`
2. **Audit Checks & Fallbacks:**
   * Traceability: `qa-agent traceability <payload.json> --compact` (`orphan_requirements_count == 0`, `orphan_testcases_count == 0`, `duplicate_groups_count == 0`).
   * Grey-Box Path Coverage (when `module-context.md` contains Mermaid flowcharts): `qa-agent path-coverage reports/<module>/module-context.md <payload.json> --compact` (100% feasible `PATH-01..N`, zero White-Box/Black-Box duplicates, `total_unique_testcases > white_box_baseline_count`).
   * If `traceability` or `path-coverage` fails (`is_valid == False`), **HALT** and fix before exporting.
   * Schema / lock fallback: `qa-agent export-testcases --schema --compact`; if `openpyxl` write fails, check permissions/disk space or close running Excel locks.
3. **Mandatory Vietnamese Content Gate:** Confirm 100% human-readable cells across all 3 sheets (`Test Cases`, `Requirement Gaps`, `Coverage Summary`) are natural **tiếng Việt nghiệp vụ** (keeping only column headers, IDs `TC-xxx`/`GAP-xxx`, code/spec refs, and dropdown enums in English schema format).
4. **Verify 3 Excel Sheets:** `Test Cases` (13 columns incl. `Status` dropdown `Pass, Fail, Pending, Skip` default `Pending`), `Requirement Gaps` (`UX Impact` & `Future Technical Risk`), and `Coverage Summary` (metrics, RTM, covered flows, residual risks).

> [!IMPORTANT]
> **Mandatory Human Gate 2 (HALT & Review Checkpoint):**
> ```bash
> qa-agent state transition WAITING_FOR_APPROVED_TESTCASES "Delivered Excel file to user. Waiting for review and approval"
> ```
> Record `reports/<module>/<module>-testcases.xlsx` in `artifacts.excel_testcases`, deliver its clickable link + executive summary in chat, and ask:
> **"Bạn có hài lòng với bộ testcase hiện tại không?"** *(Are you satisfied with the current test cases?)*
> * **Branch A — Satisfied ("Có" / "Hài lòng" / "OK" / "Được rồi"):** Stop cleanly for manual testing; if automation is also requested, user confirms or sets `Automation Ready = Yes` in Excel -> transition to `AUTOMATION_IMPLEMENTATION`.
> * **Branch B — Revisions Requested ("Không" / "Chưa hài lòng" / "Cần sửa..."):** Collect specific feedback, run `qa-agent state transition TESTCASE_GENERATION "User requested test case revisions: <feedback>"`, refine, and re-export until approved.
