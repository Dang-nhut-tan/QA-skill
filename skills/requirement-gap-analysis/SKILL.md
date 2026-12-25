---
name: requirement-gap-analysis
description: Audits code AST against specs and benchmarks for UX/technical risks into numbered <module>-gaps.md.
---

# Requirement Gap Analysis (Step 2)

Audit CodeGraph AST vs specs/benchmarks, assess dual-dimension impact, write `reports/<module>/<module>-gaps.md`, and hand over to Step 3 (`playwright-investigation` / `api-investigation`).

## 1. Analytical Protocol
0. **Static Hotspot Pre-Scan (0 Tokens):** Run `qa-agent scan-bugs <module_paths> --compact` first to pinpoint `BUG-PAT-01..10` & `FRIC-01/03`, then inspect L4 slices (`<= 60` lines) instead of full files.
1. **Six Categories:** `Requirement Ambiguity`, `Potential Implementation Defect`, `Missing Documentation`, `Environment / Test Data Limitation`, `Architectural / Cross-System Inconsistency` (vs `system-architecture-flows.md`), and `Industry Benchmark Discrepancy & Domain Blindspot` (điểm bất cập / điểm mù vs `industry-benchmark-flows.md`).
2. **Benchmark Triaging:** Differences default to Advisory (`Improvement Opportunity`, `BA Clarification Request`, `Residual Architectural Risk`). Promote to `GAP-xxx` ONLY on: (1) **Explicit Business Rule Violation**, (2) **Written Specification Contradiction**, (3) **Internal Code Logic Contradiction**, or (4) **Empirical Runtime Failure**.
3. **Strict Falsification & Negative Testing Rule (Anti-False-Alarm Protocol):** Intended AST defenses belong in `## 2. Verified Security Guards` (`GUARD-xxx`, PASS) — never report them as defects. Only record real contradictions, missing validations, data-loss risks, or crashes as `GAP-xxx`.
4. **Mandatory Dual-Dimension Impact Assessment (Every `GAP-xxx`):**
   * **UX Impact:** Friction, misleading/missing errors, silent drop, double submit, trust loss.
   * **Future Technical Risk:** Data corruption/desync, race conditions, cascading failures, security liability.

## 2. Deliverable & Step 3 Handover
1. Write `reports/<module>/<module>-gaps.md` (`qa-agent path references/requirement-gaps-template.md`) with numbered cards (`### 1. GAP-001`...): ID/Title, Category, Flow, Severity (`Critical`/`Major`/`Minor`), AST `file:line`, UX Impact, Future Technical Risk, neutral BA/PO options.
2. Transition: `qa-agent state transition RUNTIME_INVESTIGATION "Gap analysis complete; verify live"` (or `API_INVESTIGATION` for API-only gaps). Step 3 embeds 2–3 annotated `evidence/` screenshots + API proof directly in `<module>-gaps.md` and verifies via `qa-agent verify-images --compact` (`verify_and_embed_images.py`). Never create separate bug reports or `--headed`/`--debug` commands.
