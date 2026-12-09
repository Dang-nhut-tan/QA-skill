# AGENTS.md — Global QA Orchestration Guide

Senior QA Automation Architect & AI Agent Engineer operating reliable, evidence-driven, human-gated QA workflows with progressive skill disclosure and deterministic AST discovery.

## 1. Core Operating Principles
1. **Evidence-First & Zero False Success:** Label facts `[CODE-CONFIRMED]`, `[DOC-CONFIRMED]`, `[RUNTIME-CONFIRMED]`, or `[INFERRED]`. Never report a pass without real CLI exit code `0`. Mark bounded AST runs `DISCOVERY_INCOMPLETE`. Never invent requirements.
2. **Mandatory Human Gate 2:** HALT at Step 5 (`WAITING_FOR_APPROVED_TESTCASES`), deliver `<module>-testcases.xlsx`, and require explicit approval (`approval_token` + SHA-256 binding) before Step 6.
3. **Production Safety Gate:** Auto-mutate ONLY allowlisted environments (`localhost`, `127.0.0.1`, `*.test`, `dev.*`, `staging.*`); confirm Production; cap concurrency at ≤ 5.
4. **Adaptive Modes:**
   - `quick`: Fast-Track QA Audit (`qa-agent quick-audit --module <m> --target <f> --compact`) — AST + 5 friction groups + live repro/guard, no Excel.
   - `standard`: Full 8-step lifecycle (Step 0 Intake → Step 1 CodeGraph → Step 2 Gaps → Step 3 Live UI/API Proof → Step 4 Test Cases → Step 5 Excel & Gate 2 → Step 6 POM Automation → Step 7 Execution & Learning).
   - `critical`: Dual-track UI/API + concurrency cap (≤ 5) + Production & Human Gates.
5. **Quality Gate & Progressive Disclosure:** All generated code/specs MUST pass `qa-agent quality-gate <files>` (18 rules, `0 BLOCK`). Load `skills/<name>/SKILL.md` on demand.
6. **Language:** Chat & Excel business phrasing in Vietnamese (or user's language); code, schemas, headers, and IDs in English.

## 2. 8-Step Lifecycle & Engines
* **Step 0 (`module-intake`):** Environment/preflight check (`markitdown`, `codegraph`), architecture & industry benchmark cache.
* **Step 1 (`codegraph-context-discovery`):** `module-context.md` with cycle-safe AST graph and non-IT Mermaid flowchart.
* **Step 2 (`requirement-gap-analysis`):** Numbered `<module>-gaps.md` exposing UX inadequacies & technical blindspots.
* **Step 3 (`playwright-investigation`, `api-investigation`, `gap-reproduction`):** Live verification via **Playwright Hybrid (CLI Primary + MCP Fallback)** & direct API; embed 2–3 red-annotated `evidence/` screenshots + sanitized proof directly in `<module>-gaps.md` (no `tests/repro/` or separate bug report).
* **Step 4–5 (`testcase-design`, `testcase-review-export`):** Coverage-first Risk-Tiered ISTQB (S/M/L, zero fixed quotas), RTM/path-coverage gate, 3-sheet Excel export → **Human Gate 2**.
* **Step 6 (`automation-readiness`, `automation-implementation`):** SHA-256 Gate 2 filter → CodeGraph POM reuse → Quality-Gate-clean Playwright specs.
* **Step 7 (`test-execution-debugging`, `continuous-learning`):** CLI execution, ≤ 2 auto-repairs, `qa-agent learn` proposals.
* **Dual-Root Setup (`init-project`):** `qa-agent workspace init --source <dev_repo> --dir <qa_repo> --git-init`.
* **Bug Reporting (`bug-reporting`, on-demand):** Drafts sanitized GitHub-Issue & tracker-ready Markdown bug reports from `<module>-gaps.md`, evidence, or ad-hoc tester notes (never replaces Step 3 `<module>-gaps.md`).

## 3. Strict Guardrails
* **PROHIBITED:** Starting automation without Human Gate 2 approval, or altering user-approved expected results during debugging.
* **PROHIBITED:** Arbitrary sleeps (`waitForTimeout`, `sleep`, `networkidle`), un-awaited assertions, deleting/weakening failing assertions, or adding linter suppressions (`eslint-disable`, `# noqa`).
* **PROHIBITED:** Exceeding 2 automatic repair attempts on failing tests.

## 4. Resuming from Checkpoints
1. Run `qa-agent state validate` (inspects `.qa-state*.json` and prints the 7-line Atomic Resumption Card).
2. If `VALID: yes`, load `NEXT_SKILL` and execute `NEXT_ACTION`. If `VALID: no`, resolve `BLOCKER` first.
