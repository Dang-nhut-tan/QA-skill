---
name: testcase-review-export
description: Audits traceability and path coverage, exports the 3-sheet Excel workbook, and halts at Human Gate 2 for user approval; use at Step 5.
---

# Skill: Test Case Review & Excel Export (Step 5)

## 1. Description & Trigger Conditions
* **Purpose:** Audit the designed test suite against the quality checklist, generate a professional multi-sheet Excel file (`.xlsx`), deliver it to the user, and **halt execution until the user reviews and re-submits the approved workbook**.
* **Triggers:**
  * Completed `testcase-design`.
  * State is `TESTCASE_REVIEW`.

## 2. Inputs
* **Required:**
  * Designed test cases and gap items from Step 4.
  * `.qa-state.json`.
* **References** *(resolve plugin `references/*.md` from any workspace via `qa-agent path <rel-path>`)*:
  * `references/testcase-quality-checklist.md`
  * `references/traceability-guide.md`
  * `references/business-terminology-guide.md`
  * `scripts/traceability_validator.py`
  * `scripts/path_coverage_validator.py`
  * `scripts/export_testcases.py`

## 3. Prerequisites
* Python 3 with `openpyxl` available.

## 4. Step-by-step Execution Instructions
1. **Internal Quality Review & Traceability Validation Gate (Self-Audit):**
   * Execute programmatic validation: `qa-agent traceability <payload.json>`.
   * Enforce the 3 core Traceability Gates defined in `references/traceability-guide.md`:
     1. **Forward Coverage:** 100% of critical requirements covered (`orphan_requirements_count == 0`).
     2. **Backward Grounding:** 100% of test cases grounded in spec/AST code (`orphan_testcases_count == 0`). Strictly eliminate hallucinated tests.
     3. **Deduplication Check:** Zero duplicate test objectives or actions (`duplicate_groups_count == 0`).
   * **Grey-Box Independent Path Coverage Gate:**
     - When `module-context.md` contains a Mermaid flowchart, execute: `qa-agent path-coverage module-context.md <payload.json>`.
     - Enforces 100% feasible White-Box independent path coverage (`PATH-01..N`), **zero duplicates** across White-Box & Black-Box layers, **strict superset (`total_unique_testcases > white_box_baseline_count`)**, and explicit Black-Box ISTQB contribution.
   * **MANDATORY EXPORT BLOCKER:** If `traceability_validator` or `path_coverage_validator` reports any failure (`is_valid == False`), HALT execution immediately and BLOCK Excel export. Route discrepancies back to Step 4 (`testcase-design`) for correction.
   * **Business-Friendly Vietnamese Accessibility Audit (MANDATORY):**
     - Audit against `references/business-terminology-guide.md`.
     - **Mandatory Vietnamese Content Gate:** Verify 100% of human-readable cells across all 3 Excel sheets (`Module`, `Test Case Name`, `Preconditions`, `Test Data`, `Test Steps`, `Expected Result`, `Automation Blocker`, `Notes`, `Requirement Gaps` descriptions, and `Coverage Summary` narratives) are written in clear, natural **Vietnamese (tiếng Việt nghiệp vụ)** — zero untranslated English paragraphs. Keep only standard column headers, IDs (`TC-xxx`, `GAP-xxx`), code/spec refs, and dropdown enums (`Yes`/`No`, `Pass`/`Fail`/`Pending`/`Skip`) in schema format.
     - Eliminate raw developer/DB jargon in favor of natural user-observable terms.
     - Verify 100% of Test Steps follow sequential user perspective in Vietnamese (`1. Mở màn hình... 2. Nhập... 3. Bấm... 4. Quan sát...`).
   * Check quality criteria according to `references/testcase-quality-checklist.md`.
2. **Export to Standardized Excel Workbook:**
   * **Token-Lean Schema Lookup:** Run `qa-agent export-testcases --schema` to inspect the exact JSON payload schema (`module`, `testcases`, `gaps`, `summary`) — do NOT read the full `export_testcases.py` source file.
   * Prepare JSON payload containing: `testcases`, `gaps`, and `summary`.
   * Run: `qa-agent export-testcases <payload.json> <module-name>-testcases.xlsx`.
   * Verify workbook contains 3 sheets:
     * `Sheet 1 — Test Cases`: 13 columns (including rightmost column `Status` with dropdown `Pass, Fail, Pending, Skip`, default `Pending`), dropdown validations, frozen header, autofilter, and pastel priority badges.
     * `Sheet 2 — Requirement Gaps`: Open and resolved issues with dual-dimension impact (`UX Impact` and `Future Technical Risk`).
     * `Sheet 3 — Coverage Summary`: High-level metrics, Requirements Traceability Matrix (RTM) cross-check table, covered flows, and residual risks.
3. **Persist State Checkpoint:**
   * Record exported file path in `.qa-state.json` under `artifacts.excel_testcases`.
   * Update workflow state:
     `qa-agent state transition WAITING_FOR_APPROVED_TESTCASES "Delivered Excel file to user. Waiting for review and approval"`

## 5. Mandatory Human Satisfaction & Review Checkpoint (Core Human Gate)
> [!IMPORTANT]
> **YOU MUST STOP THE WORKFLOW HERE AND PRESENT THE SATISFACTION QUESTION:**
> 1. Deliver the clickable file link to `<module-name>-testcases.xlsx` and the executive test summary table in chat.
> 2. Present the direct, unambiguous review question to the user:
>    **"Bạn có hài lòng với bộ testcase hiện tại không?"** *(Are you satisfied with the current test cases?)*
>
> 3. **Handle User Response Branches:**
>    * **Branch A — User is Satisfied ("Có" / "Hài lòng" / "OK" / "Được rồi"):**
>      - **Stop & Wait for Manual Testing:** The AI agent stops cleanly and preserves the verified test suite so the QA engineer or tester can execute manual testing.
>      - **Automation Transition (Optional):** If the user additionally requests automated script execution, they confirm or set `Automation Ready = Yes` in the Excel file and instruct to proceed with automation $\rightarrow$ Transition to `AUTOMATION_IMPLEMENTATION`.
>    * **Branch B — User is NOT Satisfied / Requests Revisions ("Không" / "Chưa hài lòng" / "Cần sửa..."):**
>      - The AI agent actively gathers the user's specific feedback, edge cases, or adjustments.
>      - Transition state backward:
>        `qa-agent state transition TESTCASE_GENERATION "User requested test case revisions: <feedback>"`
>      - Regenerate, refine, and re-export the updated Excel workbook until the user is 100% satisfied.

## 6. Expected Outputs
* Real `.xlsx` workbook: `<module-name>-testcases.xlsx`.
* State file updated to `WAITING_FOR_APPROVED_TESTCASES`.
* Execution paused awaiting user approval.

## 7. Failure Handling
* If `openpyxl` fails to write: inspect permissions and disk space; ensure no running Excel process has locked the file.

## 8. Human Approval Requirements
* Mandatory user review and approval of the Excel file.

## 9. Completion Criteria
* Excel file successfully generated and verified.
* State is `WAITING_FOR_APPROVED_TESTCASES`.
* Workflow is paused.
