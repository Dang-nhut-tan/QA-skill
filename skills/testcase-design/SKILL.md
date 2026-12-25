---
name: testcase-design
description: Designs coverage-first Vietnamese ISTQB test cases, audits traceability/path coverage, exports 3-sheet Excel, and halts at Gate 2.
---

# Test Case Design, Review & Excel Export (Steps 4–5)

Derive test cases organically from requirements, AST branches, and Step 3 proof using **Coverage-First, Risk-Tiered ISTQB Techniques (zero fixed quotas)** in business Vietnamese. *(Consult `references/risk-based-coverage-matrix.md`, `severity-guidelines.md`, `testcase-quality-checklist.md`, `business-terminology-guide.md`, `traceability-guide.md` only on demand.)*

## 1. ISTQB Complexity Tiers
* **Tier S (Simple):** Happy Path + **Equivalence Partitioning (EP)** + **Boundary Value Analysis (BVA)** (`min-1`, `min`, `max`, `max+1`).
* **Tier M (Standard):** Tier S + **State Transition Testing** + **Error Guessing / Negative Validation**.
* **Tier L (Complex / Core):** Tier M + **Decision Table Testing** (`Role x State x Rule`) + **Concurrency / RBAC Boundaries**.
* Group by sub-flow if > ~40 cases (never drop coverage). Keep `Severity` (`Critical`/`Major`/`Minor`) separate from `Risk Priority` (`P0`/`P1`/`P2`).

## 2. Business Vietnamese & JSON Schema
* **Mandatory Vietnamese Content Gate:** Write ALL human-readable cells across 3 sheets (`Test Cases`, `Requirement Gaps`, `Coverage Summary`) in natural **tiếng Việt nghiệp vụ** (ban raw jargon like `web_anon`, `RPC`, `DB row`, `silent drop`, `insufficient_privilege`). Keep only headers, IDs (`TC-xxx`/`GAP-xxx`), code refs, and enums (`Critical`/`Major`/`Minor`, `Yes`/`No`, `Pass`/`Fail`/`Pending`/`Skip` — default `Pending`) in English schema format.
* Format steps chronologically (`1. Mở... 2. Nhập... 3. Bấm...`) and expected results in 2 tiers (**Tầng 1** UI feedback + **Tầng 2** persisted state).
* **Schema & Grey-Box Tagging (`GATE_4`):** Run `qa-agent export-testcases --schema --compact` -> save draft to `scratch/<module>-testcases.json`. Put `"path_ref": "PATH-01"` on basis-path cases and **`"layer": "black-box"`** + **`"technique": "BVA"|"EP"|"DECISION_TABLE"|"STATE_TRANSITION"|"ERROR_GUESSING"`** on Black-Box cases.

## 3. Grey-Box Path Analysis, 1-Turn Export & Gate 2
1. Run `qa-agent path-coverage --analyze reports/<module>/module-context.md --compact` for $V(G)$ and `PATH-01..N`. Cover every feasible path (justify impossibles in `infeasible_paths`), merge overlapping White-Box/Black-Box flows, and keep `total_unique_testcases > white_box_baseline_count`.
2. **1-Turn Verified Export & Gate 2 Halt:**
   ```powershell
   qa-agent export-testcases scratch/<module>-testcases.json reports/<module>/<module>-testcases.xlsx --verify-all --module-context reports/<module>/module-context.md --halt-gate2 --compact
   ```
   *(Validates `orphan_requirements == 0`, `orphan_testcases == 0`, `duplicate_groups == 0`, Grey-Box path coverage, and jargon gate, exports 3-sheet Excel, and transitions to `WAITING_FOR_APPROVED_TESTCASES`. Fix any reported error before re-running; fallback standalone checks: `qa-agent traceability` / `qa-agent path-coverage --compact`.)*

> [!IMPORTANT]
> **Human Gate 2 (HALT):** Record `artifacts.excel_testcases`, deliver clickable link + executive summary in Vietnamese, and ask: **"Bạn có hài lòng với bộ testcase hiện tại không?"**
> * **Satisfied:** Stop for manual testing (or proceed to `AUTOMATION_IMPLEMENTATION` with approval token + SHA-256).
> * **Revisions:** `qa-agent state transition TESTCASE_GENERATION "<feedback>"`, refine, and re-export.
