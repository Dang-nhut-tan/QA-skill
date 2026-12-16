---
name: testcase-review-export
description: Audits traceability/path coverage, exports 3-sheet Excel workbook, and halts at Human Gate 2 for approval.
---

# Skill: Test Case Review & Excel Export (Step 5)

## 1. Purpose & Trigger
* **Trigger:** `testcase-design` complete; `.qa-state*.json` is `TESTCASE_REVIEW` (Python 3 + `openpyxl` required).
* **References** *(reuse guides loaded in Step 4; only resolve missing files via `qa-agent path <rel-path>`)*: `references/testcase-quality-checklist.md`, `references/traceability-guide.md`, `references/business-terminology-guide.md`.

## 2. Quality, Traceability & Path Coverage Audit
1. **Programmatic Traceability Gate:** Run `qa-agent traceability <payload.json> --compact` to verify `references/traceability-guide.md`:
   * **Forward Coverage:** `orphan_requirements_count == 0`.
   * **Backward Grounding:** `orphan_testcases_count == 0` (no ungrounded tests).
   * **Deduplication:** `duplicate_groups_count == 0`.
2. **Grey-Box Independent Path Coverage Gate:** If `reports/<module>/module-context.md` contains Mermaid flowcharts, run `qa-agent path-coverage reports/<module>/module-context.md <payload.json> --compact` (100% feasible `PATH-01..N`, zero White-Box/Black-Box duplicates, `total_unique_testcases > white_box_baseline_count`, plus explicit Black-Box ISTQB contribution).
3. **Mandatory Export Blocker:** If `traceability` or `path-coverage` fails (`is_valid == False`), **HALT** and route back to `testcase-design` before exporting.
4. **Mandatory Vietnamese Content Gate:** Audit against `references/business-terminology-guide.md` and `references/testcase-quality-checklist.md`:
   * 100% human-readable cells across all 3 Excel sheets (`Module`, `Test Case Name`, `Preconditions`, `Test Data`, `Test Steps`, `Expected Result`, `Automation Blocker`, `Notes`, `Requirement Gaps` descriptions, `Coverage Summary` narratives) MUST be natural **Vietnamese (tiếng Việt nghiệp vụ)** using user-observable terms (sequential `1. Mở màn hình... 2. Nhập... 3. Bấm... 4. Quan sát...`), keeping only column headers, IDs (`TC-xxx`, `GAP-xxx`), code/spec refs, and dropdown enums (`Yes`/`No`, `Pass`/`Fail`/`Pending`/`Skip`) in English schema format.

## 3. Export Standardized Excel Workbook
1. Inspect JSON contract with `qa-agent export-testcases --schema --compact` (do NOT read full `export_testcases.py` source).
2. Run `qa-agent export-testcases <payload.json> reports/<module>/<module>-testcases.xlsx` *(if `openpyxl` write fails, check permissions/disk space or close running Excel locks)*.
3. Verify 3 sheets: `Test Cases` (13 columns incl. `Status` dropdown `Pass, Fail, Pending, Skip` default `Pending`), `Requirement Gaps` (`UX Impact` & `Future Technical Risk`), and `Coverage Summary` (metrics, RTM, covered flows, residual risks).

## 4. Mandatory Human Gate 2 (HALT & Review Checkpoint)
> [!IMPORTANT]
> **PERSIST STATE & STOP WORKFLOW HERE:**
> ```bash
> qa-agent state transition WAITING_FOR_APPROVED_TESTCASES "Delivered Excel file to user. Waiting for review and approval"
> ```
> Record `reports/<module>/<module>-testcases.xlsx` in `artifacts.excel_testcases`, deliver its clickable link + executive summary in chat, and ask:
> **"Bạn có hài lòng với bộ testcase hiện tại không?"** *(Are you satisfied with the current test cases?)*
> * **Branch A — Satisfied ("Có" / "Hài lòng" / "OK" / "Được rồi"):** Stop cleanly for manual testing; if automation is also requested, user confirms or sets `Automation Ready = Yes` in Excel -> transition to `AUTOMATION_IMPLEMENTATION`.
> * **Branch B — Revisions Requested ("Không" / "Chưa hài lòng" / "Cần sửa..."):** Collect specific feedback, run `qa-agent state transition TESTCASE_GENERATION "User requested test case revisions: <feedback>"`, refine, and re-export until approved.
