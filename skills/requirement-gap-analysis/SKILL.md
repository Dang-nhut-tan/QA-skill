---
name: requirement-gap-analysis
description: Audits code AST against specs and benchmarks for UX/technical risks into numbered <module>-gaps.md.
---

# Skill: Requirement Gap Analysis (Step 2)

## 1. Purpose, Triggers & Inputs
* **Purpose:** Audit CodeGraph AST against specifications and benchmarks, assess dual-dimension impact (UX + technical risk), compile the numbered gap catalogue (`<module>-gaps.md`), and hand over suspected gaps to **Step 3 (`playwright-investigation` / `api-investigation`)** for live verification and annotated visual/API proof.
* **Triggers:** Entering `GAP_ANALYSIS` after Step 1, or direct request to audit requirement gaps.
* **Inputs:** `reports/<module>/module-context.md` (Step 1), `industry-benchmark-flows.md` / `system-architecture-flows.md` (Step 0), specs (if any), `.qa-state*.json`.

## 2. Analytical Protocol
0. **Zero-Token Static Hotspot Pre-Scan:** Run `qa-agent scan-bugs <module_paths> --compact` first to pinpoint `BUG-PAT-01..07` (truthy/coercion traps, partial-update clobbering, IDOR asymmetry, ignored filters/unallowlisted sort, early-return loading locks, Unicode slug/CSV traps, `.find()` null-deref) and inspect targeted L4 slices (`<= 60` lines) instead of reading whole files blindly.
1. **Six Discrepancy Categories:**
   * `Requirement Ambiguity`, `Potential Implementation Defect`, `Missing Documentation`, `Environment / Test Data Limitation`, `Architectural / Cross-System Inconsistency` (cross-referencing `system-architecture-flows.md`), and `Industry Benchmark Discrepancy & Domain Blindspot` (điểm bất cập / điểm mù cross-referencing `industry-benchmark-flows.md`).
2. **Benchmark Triaging & Grounding:**
   * Benchmark differences default to Advisory (`Improvement Opportunity`, `BA Clarification Request`, `Residual Architectural Risk`).
   * Promote to active `GAP-xxx` ONLY if backed by: (1) **Explicit Business Rule Violation**, (2) **Written Specification Contradiction**, (3) **Internal Code Logic Contradiction**, or (4) **Empirical Runtime Failure**.
3. **Strict Falsification & Negative Testing Rule (Anti-False-Alarm Protocol):**
   * **Verified Security Guards (`GUARD-xxx`, PASS):** Intended access blocks, disabled controls, or validation constraints enforced in AST belong in `## 2. Verified Security Guards` — never label them as defects.
   * **True Suspected Gaps (`GAP-xxx`):** Record only real contradictions, missing validations, data-loss risks, or crashes.
4. **Mandatory Dual-Dimension Impact Assessment (Every `GAP-xxx`):**
   * **UX Impact:** Operational friction, misleading/missing errors, behavioral traps (silent drop, double submit), trust degradation.
   * **Future Technical Risk:** Data corruption/orphans/desync, concurrency race conditions, cascading downstream failures, security liabilities.

## 3. Deliverable Format & Step 3 Handover
1. **Compile `reports/<module>/<module>-gaps.md`** (template: `qa-agent path references/requirement-gaps-template.md`) using numbered cards (`### 1. GAP-001`, `### 2. GAP-002`...) with: ID/Title, Category, Flow, Severity (`Critical`/`Major`/`Minor`), AST file+lines, UX Impact, Future Technical Risk, and neutral BA/PO options.
2. **Transition & Handover:**
   * Run `qa-agent state transition RUNTIME_INVESTIGATION "Gap analysis completed; handing over to Step 3 live verification."` *(or `API_INVESTIGATION` if only backend/API gaps remain; Step 3A ↔ Step 3B transition bidirectionally before `TESTCASE_GENERATION`)*.
   * Hand `reports/<module>/<module>-gaps.md` to **Step 3A (`playwright-investigation`)** for UI gaps (2–3 red-annotated `evidence/` screenshots embedded directly in `reports/<module>/<module>-gaps.md`) and **Step 3B (`api-investigation`)** for backend/API proof (`qa-agent verify-images reports/<module>/<module>-gaps.md`, zero sleeps, zero `--headed`/`--debug`, zero separate bug report).
