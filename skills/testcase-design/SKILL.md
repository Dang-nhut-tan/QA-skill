---
name: testcase-design
description: Designs coverage-first ISTQB test cases (EP, BVA, State, Decision Table) in business Vietnamese with 100% traceability.
---

# Skill: Coverage-First & Risk-Tiered Test Case Design (Step 4)

## 1. Purpose, Triggers & References
* **Purpose:** Derive high-leverage test cases organically from verified requirements, AST branches, and Step 3 findings using **Coverage-First, Risk-Tiered ISTQB Techniques (Option C — zero fixed count quotas)** in accessible business Vietnamese.
* **Triggers:** Entering `TESTCASE_GENERATION` after Step 3 (or Gate 1 resolution).
* **Inputs:** `reports/<module>/module-context.md`, `reports/<module>/<module>-gaps.md`, `.qa-state*.json`.
* **References** *(resolve via `qa-agent path <rel-path>`)*: `references/risk-based-coverage-matrix.md`, `references/severity-guidelines.md`, `references/testcase-quality-checklist.md`, `references/business-terminology-guide.md`, `references/traceability-guide.md`.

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
* **Exact 13-Column JSON Schema:** Inspect canonical Vietnamese field examples via `qa-agent export-testcases --schema` (includes `path_ref`).

## 4. Grey-Box Path Coverage, Traceability & Transition
1. **Basis Paths:** Run `qa-agent path-coverage --analyze reports/<module>/module-context.md` to compute $V(G)$ and enumerate `PATH-01`, `PATH-02`... Cover every feasible path (justify impossible branches in `infeasible_paths`). Merge overlapping White-Box and Black-Box flows into ONE case carrying both refs, and add distinct Black-Box BVA/EP/Decision Table cases so `total_unique_testcases > white_box_baseline_count`.
2. **Bidirectional Traceability (`references/traceability-guide.md`):** Enforce `orphan_requirements == 0`, `orphan_testcases == 0` (every case cites a verified spec/gap/AST symbol), and `duplicate_groups == 0` (validated at Step 5 via `qa-agent traceability` & `qa-agent path-coverage`).
3. **Transition State:** `qa-agent state transition TESTCASE_REVIEW "Generated coverage-first Vietnamese test suite with 100% traceability"`. If severe spec ambiguity blocks design, route back to Step 2.
