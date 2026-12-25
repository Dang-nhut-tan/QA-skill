---
name: workflow-orchestrator
description: Coordinates the QA lifecycle, adaptive modes, safety/human gates, and checkpoint resumption.
---

# QA Workflow Orchestrator

Coordinates the 11 canonical skills, `.qa-state*.json`, safety/human gates, and resumption.

## 1. Adaptive Modes
| Mode | Scope | Sequence & Deliverables |
| :--- | :--- | :--- |
| **`quick`** | Fast-Track (<= 60s) | Targeted AST -> 5 friction groups -> live repro/guard -> chat flash report + 2–3 annotated `evidence/` screenshots. **No 3-sheet Excel export, no external benchmark research.** |
| **`standard`** | Feature modules | Steps 0–5 -> Human Gate 2 -> Steps 6–7 (`module-context.md`, `<module>-gaps.md`, `<module>-testcases.xlsx`, specs). |
| **`critical`** | Payments, RBAC, PII | Full lifecycle + Dual-Track (3A UI & 3B API) + concurrency <= 5 + Production & Human Gates. |

* **Hybrid UI Investigation Architecture (Step 3A):**
  * **Primary Engine (White-Box / Grey-Box): Playwright CLI Execution** (`npx playwright test` or ephemeral probe deleted after capture) embedding 2–3 annotated `evidence/` screenshots in `<module>-gaps.md` (no Step 3 repro `.spec.ts` or separate bug report).
  * **Fallback Engine:** Playwright MCP (`browser_*`) only when CLI cannot probe obfuscated DOM.
* **Step 3B API Dispatch (`api_workload_manager.py`):** 0 gaps -> skip; 1–2 -> sequential; 3+ (or RBAC/concurrency) -> `api-investigator`.

## 2. Workflow State Machine (14 Canonical States)
| State | Trigger / Next |
| :--- | :--- |
| `INITIALIZED` | Step 0 (`module-intake`) -> `CONTEXT_DISCOVERY` (or `RUNTIME_INVESTIGATION` / `API_INVESTIGATION` hotfix) |
| `CONTEXT_DISCOVERY` | Step 1 -> `GAP_ANALYSIS`, or `DISCOVERY_INCOMPLETE` (ceiling/timeout -> retry or partial analysis) |
| `DISCOVERY_INCOMPLETE` | Partial analysis -> `GAP_ANALYSIS`, or retry `CONTEXT_DISCOVERY` |
| `GAP_ANALYSIS` | Step 2 -> `RUNTIME_INVESTIGATION` / `API_INVESTIGATION`, or optional `WAITING_FOR_REQUIREMENT_CLARIFICATION` |
| `RUNTIME_INVESTIGATION` | Step 3A UI -> `API_INVESTIGATION`, `GAP_ANALYSIS` (guard rollback), `TESTCASE_GENERATION`, or `COMPLETED` (`quick`) |
| `API_INVESTIGATION` | Step 3B API -> `RUNTIME_INVESTIGATION`, `GAP_ANALYSIS` (guard rollback), `TESTCASE_GENERATION`, or `COMPLETED` (`quick`) |
| `WAITING_FOR_REQUIREMENT_CLARIFICATION` | Optional Gate 1 resolved -> `TESTCASE_GENERATION` |
| `TESTCASE_GENERATION` | Step 4 -> `TESTCASE_REVIEW` |
| `TESTCASE_REVIEW` | Step 5 audit -> `WAITING_FOR_APPROVED_TESTCASES` |
| `WAITING_FOR_APPROVED_TESTCASES` | Human Gate 2 -> `COMPLETED` (manual), `TESTCASE_GENERATION` (revise), or `AUTOMATION_IMPLEMENTATION` (SHA-256) |
| `AUTOMATION_IMPLEMENTATION` | Step 6 -> `AUTOMATION_EXECUTION` |
| `AUTOMATION_EXECUTION` | Step 7 -> `COMPLETED` (exit 0), `AUTOMATION_IMPLEMENTATION` (<= 2 repairs), or `BLOCKED` |
| `BLOCKED` / `COMPLETED` | Unresolvable env blocker / terminal verified state |

## 3. Gates & Invariants *(Hook-enforced where mechanical; see `rules/AGENTS.md`)*
* **Gate 1:** Pause only for blocking spec contradictions. **Gate 2:** Mandatory Excel review (*"Bạn có hài lòng với bộ testcase hiện tại không?"*); advancing to `AUTOMATION_IMPLEMENTATION` requires `approved_by == "human"`, `--approval-token`, and SHA-256 match.
* **Safety:** Mutate only `local`/`test`/`staging` (HALT on Production); `[QA-TEST]` prefix + teardown; mask secrets; concurrency <= 5; never skip Step 3 in `standard`/`critical`.
* **Industry Benchmark Triaging (Advisory vs. Defect):** Benchmark deltas default to Advisory (`Improvement Opportunity`, `BA Clarification Request`, `Residual Architectural Risk`). **Defect Promotion Rule:** promote to `GAP-xxx` only on business rule violation, spec/logic contradiction, or live runtime failure. Verified defenses roll back to `## 2. Verified Security Guards (GUARD-xxx, PASS)`.
* **Quality Gate:** `qa-agent quality-gate --compact <files>` (`0 BLOCK`; ref `qa-agent path references/quality-gate-rules.md`).

## 4. Resumption & Continuous Learning (`/learn`)
1. Run `qa-agent state validate` (7-line card): if `VALID: yes`, load `NEXT_SKILL`; else fix `BLOCKER`.
2. When a root-cause failure recurs >= 2 times or `/learn` is requested: `qa-agent learn propose "<Title>" "<Error>" "<Root Cause>" "<Fix>" "<skill>"`, ask user `Approve / Reject / Edit`, then `qa-agent learn approve|reject <ID>`. Query at runtime via `qa-agent learn query --skill <skill> --module <mod>` (never edit static `SKILL.md`).
