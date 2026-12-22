---
name: workflow-orchestrator
description: Coordinates the QA lifecycle, adaptive modes, safety/human gates, and checkpoint resumption.
---

# Skill: QA Workflow Orchestrator

## 1. Purpose & Inputs
* **Purpose:** Central lifecycle governor coordinating the 11 canonical skills, `.qa-state*.json` checkpoints, safety/human gates, and session resumption.
* **Inputs:** Module name, requirements/codebase context, mode (`quick`, `standard`, `critical`), and `.qa-state*.json`.

## 2. Adaptive Execution Modes
| Mode | Scope | Sequence | Deliverables |
| :--- | :--- | :--- | :--- |
| **`quick`** | Fast-Track QA Audit (≤ 60s) | Targeted AST → 5 friction groups → live repro/guard → flash report | Chat flash report + 2–3 annotated `evidence/` screenshots or runtime proof. **No 3-sheet Excel export, no external benchmark research.** |
| **`standard`** | Standard feature modules | Steps 0–5 → Human Gate 2 → Steps 6–7 (if automation approved) | `module-context.md`, `<module>-gaps.md` (with embedded `evidence/`), `<module>-testcases.xlsx`, Step 6 specs. |
| **`critical`** | Payments, billing, RBAC, PII | Full lifecycle + Dual-Track (3A UI & 3B API) + concurrency (≤ 5) + Production & Human Gates | Complete `<module>-gaps.md` (screenshots + HTTP proof), 3-sheet Excel (100% RTM), Step 6 specs. |

### 2.1. Hybrid UI Investigation Architecture (Step 3A) & Adaptive API Dispatch (Step 3B)
* **Primary Engine (White-Box / Grey-Box): Playwright CLI Execution** — Live DOM probing and 2–3 red-annotated `evidence/` screenshots via `npx playwright cli` or ephemeral Playwright script (deleted after capture), embedded directly in `<module>-gaps.md` (no Step 3 repro `.spec.ts` files or separate bug report).
* **Secondary / Fallback Engine (Black-Box / Obfuscated DOM): Playwright MCP Interactive Tools** — Fallback (`browser_navigate`, `browser_snapshot`, `browser_click`, `browser_evaluate`, `browser_take_screenshot`, `browser_console_messages`, `browser_network_requests`).
* **Step 3B API Dispatch:** `scripts/api_workload_manager.py` (`determine_api_investigation_strategy`) skips at 0 gaps, runs sequentially at 1–2 gaps, and delegates to `api-investigator` at 3+ gaps (or RBAC/concurrency).

## 3. Workflow State Machine (14 Canonical States)
```mermaid
stateDiagram-v2
    [*] --> INITIALIZED: Step 0 (module-intake)
    INITIALIZED --> CONTEXT_DISCOVERY: Step 1 (CodeGraph AST)
    INITIALIZED --> RUNTIME_INVESTIGATION: Step 3A (hotfix fallback)
    INITIALIZED --> API_INVESTIGATION: Step 3B (hotfix fallback)
    CONTEXT_DISCOVERY --> GAP_ANALYSIS: Step 2 (gaps & friction)
    CONTEXT_DISCOVERY --> DISCOVERY_INCOMPLETE: Ceiling / parser limit
    DISCOVERY_INCOMPLETE --> GAP_ANALYSIS: Partial quick analysis
    DISCOVERY_INCOMPLETE --> CONTEXT_DISCOVERY: Retry with adjusted ceilings
    GAP_ANALYSIS --> RUNTIME_INVESTIGATION: Step 3A (live UI)
    GAP_ANALYSIS --> API_INVESTIGATION: Step 3B (live API)
    GAP_ANALYSIS --> WAITING_FOR_REQUIREMENT_CLARIFICATION: Optional Gate 1
    RUNTIME_INVESTIGATION --> GAP_ANALYSIS: Guard verified -> GUARD-xxx in gaps report
    API_INVESTIGATION --> GAP_ANALYSIS: Guard verified -> GUARD-xxx in gaps report
    RUNTIME_INVESTIGATION --> COMPLETED: Quick mode flash report
    API_INVESTIGATION --> COMPLETED: Quick mode flash report
    RUNTIME_INVESTIGATION --> TESTCASE_GENERATION: Step 4
    API_INVESTIGATION --> TESTCASE_GENERATION: Step 4
    WAITING_FOR_REQUIREMENT_CLARIFICATION --> TESTCASE_GENERATION: Ambiguity resolved
    TESTCASE_GENERATION --> TESTCASE_REVIEW: Step 5 audit
    TESTCASE_REVIEW --> WAITING_FOR_APPROVED_TESTCASES: Core Human Gate 2 (Excel)
    WAITING_FOR_APPROVED_TESTCASES --> COMPLETED: Manual testing approved
    WAITING_FOR_APPROVED_TESTCASES --> TESTCASE_GENERATION: Revisions requested
    WAITING_FOR_APPROVED_TESTCASES --> AUTOMATION_IMPLEMENTATION: Automation approved (SHA-256)
    AUTOMATION_IMPLEMENTATION --> AUTOMATION_EXECUTION: Step 7 CLI run & repair
    AUTOMATION_EXECUTION --> COMPLETED: Exit 0 + evidence
    AUTOMATION_EXECUTION --> AUTOMATION_IMPLEMENTATION: Auto-repair (max 2)
    AUTOMATION_EXECUTION --> BLOCKED: Unresolvable env blocker
    COMPLETED --> [*]
```

## 4. Human Gates, Safety & Discovery Invariants
* **Gate 1 (`WAITING_FOR_REQUIREMENT_CLARIFICATION`):** Optional; pause only for blocking spec contradictions.
* **Gate 2 (`WAITING_FOR_APPROVED_TESTCASES`):** Mandatory; deliver `<module>-testcases.xlsx` and ask *"Bạn có hài lòng với bộ testcase hiện tại không?"*. Advancing to `AUTOMATION_IMPLEMENTATION` requires `approved_by == "human"`, explicit `--approval-token`, and on-disk SHA-256 match.
* **Production Safety Gate:** Auto-mutate ONLY `local` (`localhost`/`127.0.0.1`), `test` (`*.test`/`dev.*`/`sandbox.*`), or `staging` (`staging.*`/`uat.*`). HALT on Production/unverified targets. Prefix data `[QA-TEST]`/`qa_<ts>_<uuid>`, run teardown, redact tokens (`***REDACTED***`), cap concurrency ≤ 5.
* **Controlled Discovery & Zero-Bypass Step 3:** Traverse bounded by `max_depth`/`max_nodes`/timeout; transition to `DISCOVERY_INCOMPLETE` if truncated. Never skip Step 3 in `standard`/`critical` modes.
* **Industry Benchmark Triaging (Advisory vs. Defect) & Guard Recording:** External benchmark deltas default to Advisory (`Improvement Opportunity`, `BA Clarification Request`, `Residual Architectural Risk`). **Defect Promotion Rule:** promote to `GAP-xxx` only on business rule, written spec, internal logic contradiction, or live runtime failure. Verified safe defenses roll back from `GAP-xxx` into `## 2. Verified Security Guards (GUARD-xxx, PASS)` in `<module>-gaps.md`.
* **Quality Gate:** Run `qa-agent quality-gate --compact <files>` (`PW-001..007`, `SEC-001..003`, `PY-001..003`, `ARCH-001..002`, `QA-001..006`; `0 BLOCK`; ref `qa-agent path references/quality-gate-rules.md`).

## 5. Checkpoint Resumption, Continuous Learning & Completion
1. Run `qa-agent state validate` to inspect the 7-line Atomic Resumption Card (`VALID`, `MODULE`, `MODE`, `STATE`, `NEXT_SKILL`, `NEXT_ACTION`, `BLOCKER`).
2. If `VALID: yes`, load `NEXT_SKILL`; if `VALID: no` (exit 1), resolve `BLOCKER` first.
3. **Continuous Learning (`/learn` / Recurring Fixes):** When the same root-cause failure occurs ≥ 2 times, an auth/mocking quirk is resolved, a notable Step 7 fix completes, or `/learn` is requested:
   * Propose: `qa-agent learn propose "<Title>" "<Recurring Error>" "<Root Cause>" "<Optimal Fix>" "<target_skill>"` (creates `LRN-xxx` in `PENDING_APPROVAL`).
   * Ask user for `Approve / Reject / Edit` (never approve silently), then run `qa-agent learn approve <PROPOSAL_ID>` or `qa-agent learn reject <PROPOSAL_ID>`.
   * Query at runtime via `qa-agent learn query --skill <target_skill> --module <module_name>` (persists to `references/project-learnings.json` or workspace-local `.qa-learnings.json`; never mutates static `SKILL.md`).
4. **Completed when:** State reaches `COMPLETED` with verified artifacts recorded on disk.
