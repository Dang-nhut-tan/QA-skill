# Bidirectional Requirement Traceability & Deduplication Guide

This reference document defines the non-negotiable traceability contracts, validation algorithms, and export blocking gates enforced by `scripts/traceability_validator.py` across **Step 4 (`testcase-design`)** and **Step 5 (`testcase-review-export`)**.

---

## 1. Core Verification Contracts

Bidirectional traceability guarantees 100% business coverage and eliminates ungrounded or redundant test cases through three strict gates:

### 1.1. Forward Coverage (Requirement Coverage)
- **Definition:** Every critical business rule, specification tag, and confirmed gap item identified in `module-context.md` must be covered by at least one test case in the suite.
- **Contract:** `len(orphan_requirements) == 0`.
- **Failure Impact:** A declared requirement with zero test cases indicates a coverage gap where code changes could cause undetected regressions.

### 1.2. Backward Grounding (Code / Spec Grounding)
- **Definition:** Every test case in the suite must explicitly trace back to a verified specification code (e.g., `SPEC-AU-01`, `BR§2.1`, `GAP-001`) or a verified source code AST symbol (e.g., `useSubmitOnce`, `src/features/auth.ts#L45`).
- **Contract:** `len(orphan_testcases) == 0`.
- **Anti-Hallucination Guard:** Prohibits AI agents from fabricating random, ungrounded tests that do not correspond to real system specifications or code paths.

### 1.3. Deduplication Check (Single-Pass Semantic Hashing)
- **Definition:** No two test cases in the suite may share identical objectives, preconditions, test actions, and expected results.
- **Contract:** `len(duplicate_groups) == 0`.
- **Efficiency Guarantee:** Evaluated in $O(N)$ single-pass hashing using normalized semantic tuples: `(module, preconditions, test_data, steps, expected_result)`.

---

## 2. Definitions: Orphans & Defect Types

| Term | Definition | Diagnostic Indicator |
| :--- | :--- | :--- |
| **Orphan Requirement** | A requirement tag present in `requirements` list that has no corresponding test case in `testcases`. | `orphan_requirements: ["REQ-003"]` |
| **Orphan Test Case** | A test case whose `Requirement Reference` column is missing, empty, or set to placeholders (`N/A`, `none`, `null`, `-`, `unspecified`, `chưa có`). | `orphan_testcases: [{"id": "TC-004", "reason": "Missing Requirement Reference"}]` |
| **Duplicate Group** | Two or more test cases that share the exact same normalized step sequence and expected result, needlessly inflating execution time. | `duplicate_groups: [{"hash": "...", "testcase_ids": ["TC-001", "TC-002"]}]` |

---

## 3. Reference Delimiter & Context-Aware Splitting

When test cases cover multiple requirements or cite specific code files, references must be parsed with context awareness:

- **Delimiters:** Comma (`,`), Semicolon (`;`), Pipe (`|`), or Slash with surrounding spaces (` / `).
- **Code Path Preservation:** Paths containing file extensions or line numbers (e.g. `src/features/auth.ts#L45`, `pages/checkout.page.js`) are preserved as single intact tokens and not split across slashes.
- **Paired Requirement IDs:** Paired tokens without spaces (e.g. `REQ-01/REQ-02` or `GAP-001/GAP-002`) are safely split into individual IDs (`REQ-01` and `REQ-02`).

---

## 4. Failure Criteria & Export Gate Blocking

`scripts/traceability_validator.py` validates the payload before any spreadsheet or artifact export:

```python
is_valid = (
    len(orphan_testcases) == 0 and
    len(orphan_requirements) == 0 and
    len(duplicate_groups) == 0
)
```

### Gate Rules:
1. **Blocking Policy:** If `is_valid` is `False`:
   - Validator exits with non-zero code (`sys.exit(1)`).
   - `testcase-review-export` (Step 5) is **STRICTLY BLOCKED** from generating `<module>-testcases.xlsx`.
   - Execution state cannot transition to `WAITING_FOR_APPROVED_TESTCASES`.
2. **Remediation Loop:**
   - The validation errors are reported with exact orphan IDs and duplicate groups.
   - The workflow routes back to `testcase-design` (Step 4) to add missing coverage, remove duplicate cases, or supply grounded spec references.

---

## 5. Responsibilities by Skill

- **Step 4 (`testcase-design`):** Generates test case datasets satisfying 100% Forward Coverage, 100% Backward Grounding, and zero duplication, standardizing the `Requirement Reference` column.
- **Step 5 (`testcase-review-export`):** Executes programmatic validation via `python scripts/traceability_validator.py <payload.json>`, blocking export and halting the pipeline if any contract gate fails.
