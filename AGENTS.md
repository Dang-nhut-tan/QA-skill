# AGENTS.md — Global QA Orchestration Guide

Core invariants live in `rules/AGENTS.md`; load `skills/<name>/SKILL.md` on demand for detailed step workflows and AST discovery (`DISCOVERY_INCOMPLETE` when bounded).

## 1. Adaptive Modes
* **`quick`:** `qa-agent quick-audit --module <m> --target <f> --compact` (AST + 5 friction groups + live repro/guard, no Excel).
* **`standard`:** Full 8-step lifecycle (Step 0 Intake -> Step 7 Execution & Learning) gated by Human Gate 2 (`approval_token` + SHA-256) at Step 5.
* **`critical`:** Dual-track UI/API + concurrency cap (<= 5) + Production & Human Gates.

## 2. 8-Step Lifecycle & On-Demand Skills
* **Step 0 (`module-intake`):** Preflight & architecture/benchmark cache (`qa-agent preflight`).
* **Step 1 (`codegraph-context-discovery`):** `module-context.md` with cycle-safe AST graph & non-IT Mermaid flowchart.
* **Step 2 (`requirement-gap-analysis`):** Numbered `<module>-gaps.md` for UX & technical risks.
* **Step 3 (`playwright-investigation`, `api-investigation`):** Live verification via **Playwright Hybrid (CLI Primary + MCP Fallback)** & direct API; embed 2–3 red-annotated `evidence/` screenshots + proof directly in `<module>-gaps.md`.
* **Step 4–5 (`testcase-design`, `testcase-review-export`):** Risk-tiered ISTQB (S/M/L, zero fixed quotas), traceability/path-coverage gate, 3-sheet Excel -> **Human Gate 2**.
* **Step 6 (`automation-readiness`, `automation-implementation`):** `read-approved --ready-only -o` -> CodeGraph POM reuse -> `quality-gate --compact`.
* **Step 7 (`test-execution-debugging`, `continuous-learning`):** CLI test run, <= 2 auto-repairs, `qa-agent learn`.
* **Utilities:** `init-project` (dual-root `qa-agent workspace init`) | `bug-reporting` (tracker-ready Markdown from `<module>-gaps.md`).

## 3. Resuming from Checkpoints
1. Run `qa-agent state validate` (prints the 7-line Atomic Resumption Card without raw secrets/history).
2. If `VALID: yes`, load `NEXT_SKILL` and run `NEXT_ACTION`; if `VALID: no`, resolve `BLOCKER` first. Never weaken failing assertions, bypass Gate 2, or add sleeps/suppressions.
