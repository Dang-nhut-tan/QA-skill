---
name: testcase-design
description: >-
  Designs a coverage-first, risk-tiered test suite where Module Complexity Tiers (Tier S/M/L)
  activate structured ISTQB techniques (Equivalence Partitioning, Boundary Value Analysis,
  State Transition, Decision Table, Concurrency/RBAC) without fixed test count quotas. Employs
  accessible business wording in English, 100% bidirectional traceability, and separates Severity from Priority.
---

# Skill: Coverage-First & Risk-Tiered Test Case Design (Step 4)

## 1. Description & Trigger Conditions
* **Purpose:** Transform verified module context, gap resolutions, and live UI/API findings into a high-leverage test suite driven by **real coverage requirements and ISTQB test design techniques** rather than arbitrary test count quotas. Module Complexity Tiers (Tier S / M / L) control **which ISTQB techniques are activated**, while soft reviewability guardrails prevent unmanageable sprawl without ever cutting valid risk coverage. Employs user-centric business terminology so non-technical stakeholders can immediately understand and execute all steps.
* **Triggers:**
  * Completed Step 3 (`playwright-investigation` / `api-investigation`), or user resolved blocking ambiguities at optional Gate 1.
  * State is `TESTCASE_GENERATION`.

## 2. Inputs
* **Required:**
  * Updated `module-context.md` (containing confirmed rules and resolved gaps).
  * `.qa-state.json`.
* **References:**
  * `references/severity-guidelines.md`
  * `references/risk-based-coverage-matrix.md`
  * `references/testcase-quality-checklist.md`
  * `references/business-terminology-guide.md`

## 3. Prerequisites
* Module context, verified gaps/guards, and runtime evidence from Step 3 are available without unresolved blocking contradictions.
* If optional Gate 1 was triggered for blocking spec ambiguity, user clarification has been recorded.

## 4. Step-by-Step Execution Instructions

### 4.1. Coverage-First & Risk-Tiered ISTQB Technique Activation (Option C — Zero Fixed Quotas)
* > [!IMPORTANT]
* > **STRICT PROHIBITION ON FIXED TEST COUNT QUOTAS:** NEVER force or cap a module to an arbitrary test count range (e.g., do NOT pad a simple form to reach 10 cases, and do NOT truncate valid BVA/Decision Table cases on a rich multi-step flow just to stay under 18 cases).
* > Test suite volume scales organically from **100% Requirement Coverage + Confirmed Gaps + Activated ISTQB Techniques** following `references/risk-based-coverage-matrix.md`.
* **Identify Module Complexity Tier $\rightarrow$ Activate Mandatory ISTQB Techniques:**
  * **Tier S (Simple — 1-step forms, simple password changes, read-only lookup, basic profile edits):**
    - *Techniques Activated:* Happy Path + **Equivalence Partitioning (EP)** (valid & invalid input partitions) + **Boundary Value Analysis (BVA)** (`min-1`, `min`, `max`, `max+1` on numeric/length limits).
  * **Tier M (Standard — Multi-channel Auth, Multi-step Checkout/Campaign forms, Search & filtering, Resource booking, File upload, Rate-limiting):**
    - *Techniques Activated:* All Tier S techniques + **State Transition Testing** (valid & invalid transitions, reload/back-navigation resilience) + **Error Guessing / Negative Validation** (MIME/file-size limits, scientific notation/scroll wheel on number inputs, throttling).
  * **Tier L (Complex / Core — Payment gateways, Billing & invoice engines, Multi-tier approvals, Role/Consent workflows, Session security, Distributed sync):**
    - *Techniques Activated:* All Tier M techniques + **Decision Table Testing** (explicit multi-condition matrix, e.g., Role × Record State × Consent/Approval rules) + **Concurrency / Race Condition & RBAC Security Boundaries**.
* **Soft Reviewability Guardrail (Non-Blocking):**
  * If a single module legitimately exceeds **40 test cases** (e.g., a large multi-role workflow), **do NOT delete valid BVA/EP/Decision Table coverage**. Instead, group test cases cleanly by sub-flow or recommend splitting the workbook by sub-module at Human Gate 2, while relying on `Deduplication` to eliminate redundant cases.
* **Strict Role of Defect Severity (Column H):**
  * `Severity` reflects the **inherent damage of a bug if it occurs** (`Critical/Blocker` = Crash/Data Loss/Total Blockage; `Major` = Calculation/State Error/Validation Breach; `Minor` = Cosmetic/Typo/Minor UI Flaw), **NOT a production quota**.
* **Risk Priority (Execution Order):**
  * **P0 (Critical / Blocker):** Happy path core flows, security boundaries, financial accuracy, crash prevention.
  * **P1 (High):** Major BVA/EP conditions, Decision Table branches, complex validation rules, state transitions.
  * **P2 (Normal / Low):** Minor cosmetic edge cases, rare alternate paths.

### 4.2. Business-Friendly Phrasing Standard (MANDATORY)
> [!IMPORTANT]
> **COMPLIANCE REQUIRED: `references/business-terminology-guide.md`**  
> Test cases must be drafted in clear, professional **English** so that non-IT stakeholders (Manual Testers, BAs, Product Owners, Business Users) immediately understand the purpose and can follow each step on screen without technical friction.
* **Strict Prohibition of Raw Developer Jargon:**
  * Prohibit: *"flood brake"*, *"silent drop"*, *"web_anon"*, *"RPC"*, *"UI returns"*, *"DB row not inserted"*, *"insufficient_privilege"*, *"shoot payload"*.
  * Standard business replacements:
    - *"Rate limiting"* $\rightarrow$ *"Request limit exceeded / Prevent rapid continuous submissions"*
    - *"Silent drop"* $\rightarrow$ *"Display generic confirmation for security without creating duplicate records"*
    - *"UI returns error"* $\rightarrow$ *"Screen displays message: ..."*
    - *"DB row not inserted"* $\rightarrow$ *"System does not create a new persistence record"*
    - *"web_anon RPC call"* $\rightarrow$ *"Unauthenticated user performs action"*
    - *"insufficient_privilege"* $\rightarrow$ *"System denies access and displays authorization required notice"*
* **Actionable On-Screen Test Steps (Numbered):**
  * Write user-centric sequential steps: `1. Open screen...`, `2. Enter into [Field Name] value...`, `3. Click [Button Name]...`, `4. Observe...`.
* **Two-Tier Expected Results:**
  * *Tier 1 (UI Presentation):* What the user sees on screen (messages, button disabled state, modal).
  * *Tier 2 (Underlying Data State - if applicable):* Record status in management system.

### 4.3. Populate Required 13 Columns for Each Test Case:
* **Test Case ID:** Unique key (`TC-<MODULE>-001`).
* **Module:** Target module name (e.g., `Authentication`, `Shift Management`, `Orders`).
* **Test Case Name:** Clear, actionable description in business English.
* **Preconditions:** Explicit starting state, auth status, test account.
* **Test Data:** Exact inputs or boundary values.
* **Test Steps:** Numbered reproduction steps (`1. ...\n2. ...`).
* **Expected Result:** Clear, verifiable outcome in business English.
* **Severity:** Standardized label: `Critical` (or `Blocker`), `Major`, or `Minor`.
* **Automation Ready:** `Yes` or `No` (Mark `Yes` only if repeatable and objectively assertable).
* **Automation Blocker:** Reason if `Automation Ready = No`.
* **Requirement Reference:** Code symbol or spec ID (e.g., `SPEC-AU-01`, `useSubmitOnce`).
* **Notes:** Context notes or device assumptions.
* **Status:** Initial execution status (`Pass`, `Fail`, `Pending`, `Skip`). Default is always `Pending`.

### 4.4. Bidirectional Traceability & Grey-Box Independent Path Coverage Contract
* **Step 4.4.1 — Extract White-Box Independent Paths from `module-context.md`:**
  * Run `python scripts/path_coverage_validator.py --analyze module-context.md` to compute McCabe Cyclomatic Complexity $V(G) = E - N + 2P$ and enumerate basis independent paths (`PATH-01`, `PATH-02`...).
  * Every feasible `PATH-xx` MUST be covered by $\ge 1$ test case (referenced in `path_ref` or `requirement_ref`, e.g., `PATH-01 / SPEC-AU-01`). Any impossible branch MUST be explicitly justified in `infeasible_paths` with a concrete `reason`.
  * **Merge Overlaps (Zero Duplicates):** When a White-Box path (e.g., `PATH-01` happy path) overlaps with a Black-Box flow, merge them into **ONE** test case carrying both references — NEVER create two rows with identical steps & test data.
  * **Strict Grey-Box Superset Invariant:** Add distinct Black-Box test cases (BVA, EP, Decision Table, Negative/Error Guessing) targeting missing validations or boundary traps so that after deduplication: `total_unique_testcases > white_box_baseline_count`.
* **Step 4.4.2 — Bidirectional Traceability Contract Compliance:**
  * Authors the test suite to strictly satisfy the three verification gates defined in `references/traceability-guide.md`:
    1. **Forward Coverage:** 100% of declared and critical requirements in `module-context.md` have $\ge 1$ test case (`orphan_requirements_count == 0`).
    2. **Backward Grounding:** 100% of test cases ground their `Requirement Reference` in verified spec tags or AST code symbols (`orphan_testcases_count == 0`). Zero fabricated tests.
    3. **Deduplication:** Zero duplicate test cases with identical objectives and actions (`duplicate_groups_count == 0`).
  * Data authored in this step is validated by Step 5 (`testcase-review-export`) via both `scripts/traceability_validator.py` and `scripts/path_coverage_validator.py`, which enforce an export blocker if any gate fails.

### 4.5. Transition Workflow State
* Invoke: `python scripts/state_manager.py transition TESTCASE_REVIEW "Generated dynamic risk-based test cases with 100% Traceability and Business-Friendly Wording"`.

## 5. Expected Outputs
* Structured dataset conforming to the 13-column schema driven by Coverage-First + Risk-Tiered ISTQB Techniques (EP, BVA, State Transition, Decision Table as activated by Tier S/M/L, with zero fixed count quotas).
* Coverage summary metadata.
* Updated `.qa-state.json` transitioning to `TESTCASE_REVIEW`.

## 6. Failure Handling
* If test cases cannot be generated due to severe requirement uncertainty: return to Step 2 and formulate targeted gap questions.

## 7. Completion Criteria
* Full test case suite designed adhering to the 13-column schema, Risk-Based Coverage, and clear English business terminology.
* State transitioned to `TESTCASE_REVIEW`.
