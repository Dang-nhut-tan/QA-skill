---
name: workflow-orchestrator
description: Coordinates the end-to-end QA lifecycle, adaptive modes, safety and human gates, and checkpoint resumption across all 13 QA skills.
---

# Skill: QA Workflow Orchestrator

## 1. Description & Trigger Conditions
* **Purpose:** Central governor of the QA Agent System. Manages sequential lifecycle transitions across the 13 canonical skills, monitors checkpoint persistence in `.qa-state.json`, enforces mandatory human gates, and resumes interrupted sessions seamlessly.
* **Triggers:** Master QA workflow execution, checkpoint response resumption, or direct orchestration dispatch from `AGENTS.md`.

## 2. Inputs & Context
* Target module name, user requirements, codebase context, and execution mode (`standard`, `quick`, `critical`).
* Persistent state in `.qa-state.json` (or `.qa-state-<module>.json`).

---

## 3. Adaptive Execution Modes

| Mode | Scope | Lifecycle Sequence | Deliverables Required |
| :--- | :--- | :--- | :--- |
| **`quick`** | Fast-Track QA Audit (hotfix, single flow, rapid defect triage) | Step 1 Targeted Code Discovery (depth 1–3) $\rightarrow$ Step 2 Flash Friction Audit (5 Groups) $\rightarrow$ Step 3 Empirical Verification $\rightarrow$ Step 4 Executive QA Flash Report | Executive QA Flash Report (chat markdown) + 2–3 annotated `evidence/` screenshots or runtime proof. **No 3-sheet Excel export, no external benchmark research.** Target budget: $\le 60s$. |
| **`standard`** | Standard business feature modules | Step 0 Intake $\rightarrow$ Step 1 CodeGraph $\rightarrow$ Step 2 Gap Analysis $\rightarrow$ Step 3 Verification $\rightarrow$ Step 4/5 Testcase Design & Excel $\rightarrow$ Human Gate $\rightarrow$ Step 6/7 Automation | `module-context.md`, `<module>-gaps.md` (with embedded 2–3 annotated `evidence/` screenshots), `<module>-testcases.xlsx`, automated specs (Step 6 only). |
| **`critical`** | Financial checkout, billing, RBAC, sensitive data | Full Lifecycle + Dual-Track (Step 3A UI & Step 3B API) + Idempotency/Concurrency check + **Production Safety Gate** + Human Gate | Complete audit trail in `<module>-gaps.md` (annotated screenshots + HTTP proof), 3-sheet Excel with 100% bidirectional traceability, automated specs & guards (Step 6). |

### 3.1. Hybrid UI Investigation Architecture (CLI Primary + MCP Fallback)
During Step 3A (`RUNTIME_INVESTIGATION`):
* **Primary Engine (White-Box / Grey-Box): Playwright CLI Execution**
  When repository source code, Page Objects, or local fixtures are available, probe live DOM and capture 2–3 red-annotated `evidence/` screenshots via Playwright CLI (`npx playwright cli` or ephemeral Playwright runner, deleted after capture) and embed them directly in `<module>-gaps.md` (no Step 3 repro `.spec.ts` files or separate bug report file).
* **Secondary / Fallback Engine (Black-Box / Obfuscated DOM): Playwright MCP Interactive Tools**
  When targeting external systems without shell access, dynamic selectors are obfuscated, or interactive exploratory probing is needed: use Playwright MCP interactive tools (`browser_navigate`, `browser_snapshot`, `browser_click`, `browser_evaluate`, `browser_take_screenshot`, `browser_console_messages`, `browser_network_requests`).

### 3.2. Adaptive Step 3B API Dispatch (`scripts/api_workload_manager.py`)
During Step 3B (`API_INVESTIGATION`), invoke `determine_api_investigation_strategy(gaps, host_supports_subagent)` to decide between skipping, sequential execution, or subagent delegation to `api-investigator`, and format bounded chat summaries with `format_api_chat_summary`.

---

## 4. Workflow State Machine & Lifecycle Graph

```mermaid
stateDiagram-v2
    [*] --> INITIALIZED: Step 0 (module-intake: repo context & benchmark flows)
    INITIALIZED --> CONTEXT_DISCOVERY: Step 1 (standard/critical mode full AST, quick mode targeted JIT)
    INITIALIZED --> RUNTIME_INVESTIGATION: Step 3A (hotfix direct repro fallback)
    INITIALIZED --> API_INVESTIGATION: Step 3B (hotfix direct repro fallback)
    
    CONTEXT_DISCOVERY --> GAP_ANALYSIS: Step 2 (standard/critical: benchmark gaps, quick: 5 friction groups)
    CONTEXT_DISCOVERY --> DISCOVERY_INCOMPLETE: Ceiling Reached / Missing Source
    DISCOVERY_INCOMPLETE --> GAP_ANALYSIS: Quick Mode partial analysis
    DISCOVERY_INCOMPLETE --> CONTEXT_DISCOVERY: Retry / Adjust Ceilings
    
    GAP_ANALYSIS --> RUNTIME_INVESTIGATION: Step 3A (live UI verification: Playwright CLI / MCP)
    GAP_ANALYSIS --> API_INVESTIGATION: Step 3B (api-investigation: direct API/RPC verification)
    GAP_ANALYSIS --> WAITING_FOR_REQUIREMENT_CLARIFICATION: Spec Ambiguity Gate (optional)
    
    RUNTIME_INVESTIGATION --> GAP_ANALYSIS: Safe defense observed -> Migrate to tests/guards/
    API_INVESTIGATION --> GAP_ANALYSIS: Safe defense observed -> Migrate to tests/guards/
    RUNTIME_INVESTIGATION --> COMPLETED: Quick mode verified -> Executive QA Flash Report
    API_INVESTIGATION --> COMPLETED: Quick mode verified -> Executive QA Flash Report
    
    RUNTIME_INVESTIGATION --> TESTCASE_GENERATION: Confirmed UI gaps verified -> Step 4 (testcase-design)
    API_INVESTIGATION --> TESTCASE_GENERATION: Confirmed API gaps verified -> Step 4 (testcase-design)
    WAITING_FOR_REQUIREMENT_CLARIFICATION --> TESTCASE_GENERATION: User resolved ambiguities
    
    TESTCASE_GENERATION --> TESTCASE_REVIEW: Step 4 -> Step 5 (testcase-design to export)
    TESTCASE_REVIEW --> WAITING_FOR_APPROVED_TESTCASES: Step 5 [CORE HUMAN GATE: Deliver Excel]
    
    WAITING_FOR_APPROVED_TESTCASES --> COMPLETED: User approves manual testing
    WAITING_FOR_APPROVED_TESTCASES --> TESTCASE_GENERATION: User requests revisions (feedback loop)
    WAITING_FOR_APPROVED_TESTCASES --> AUTOMATION_IMPLEMENTATION: User approves automation implementation
    
    AUTOMATION_IMPLEMENTATION --> AUTOMATION_EXECUTION: Step 6 -> Step 7 (CLI Run & Repair)
    AUTOMATION_EXECUTION --> COMPLETED: Green tests & evidence registered
    AUTOMATION_EXECUTION --> AUTOMATION_IMPLEMENTATION: Auto-repair loop (max 2 retries)
    AUTOMATION_EXECUTION --> BLOCKED: Unresolvable Environment Blocker
    COMPLETED --> [*]
```

### 4.1. Core Human Decision Gates
1. **Gate 1: Specification Ambiguity Clarification (`WAITING_FOR_REQUIREMENT_CLARIFICATION`):**
   - Pauses workflow when requirement contradictions cannot be resolved from code.
2. **Gate 2: Human Satisfaction & Approval Gate (`WAITING_FOR_APPROVED_TESTCASES`):**
   - Delivers `<module-name>-testcases.xlsx` and asks: **"Bạn có hài lòng với bộ testcase hiện tại không?"**
   - **Branch A (Satisfied):** Pauses for manual testing, or proceeds to automation if requested (`Automation Ready = Yes`).
   - **Branch B (Revisions Requested):** Transitions back to `TESTCASE_GENERATION` for feedback iteration.
   - **Enforcement:** Advancing to `AUTOMATION_IMPLEMENTATION` strictly requires a verified SHA-256 disk hash match on the approved workbook. Agent self-approval is strictly prohibited (`approved_by == "human"` required). Control fields (`current_state`, `approval`, `quality_gates`, `environment.tier`) are protected from tampering.

---

## 5. Production Safety Gate (Pre-Execution Protection)
Prior to executing any state-mutating HTTP requests (`POST`, `PUT`, `DELETE`, `PATCH`), database seeding, or concurrency testing:
1. **Target Environment Classification:**
   - Execute only against allowlisted tiers: `local` (`localhost`, `127.0.0.1`), `test` (`*.test`, `dev.*`, `sandbox.*`), or `staging` (`staging.*`, `uat.*`).
   - If target is **Production** or unverified: **HALT IMMEDIATELY**. Require explicit user confirmation before executing any state-mutating requests.
2. **Deterministic Test Data Prefix:** All generated entities MUST use prefix `[QA-TEST]` or `qa_<timestamp>_<uuid>`.
3. **Automated Teardown:** Every mutating script must register an automated cleanup hook (`afterAll`).
4. **Credential Redaction:** Prohibit logging unmasked tokens, passwords, or Authorization headers (`Bearer ***REDACTED***`).
5. **Concurrency Ceiling:** Concurrency tests are capped at a maximum of **5 concurrent requests**.

---

## 6. Controlled Discovery & DISCOVERY_INCOMPLETE Protocol
* **Context Efficiency Principle:** Optimize context consumption, not discovery coverage.
* CodeGraph traverses dependency trees bounded by operational ceilings (`max_depth`, `max_nodes`, timeout). Unconstrained or unbounded traversal is strictly prohibited.
* If ceilings, parser errors, or SQLite locks are reached, transition to `DISCOVERY_INCOMPLETE` and report untraversed node identifiers.
* **Mandatory Step 3 Gate (Zero-Bypass Enforcement):** In standard and critical modes, the orchestrator is strictly prohibited from bypassing Step 3 (`playwright-investigation` / `api-investigation`).

---

## 7. Industry Benchmark Triaging (Advisory vs. Defect) & Guard Retention
* **Advisory Triaging:** Differences from `industry-benchmark-flows.md` default to `Improvement Opportunity`, `BA Clarification Request`, or `Residual Architectural Risk`.
* **Defect Promotion Rule:** Promoted to defect (`GAP-xxx`) ONLY if backed by:
  1. Explicit Business Rule Violation
  2. Written Specification Contradiction
  3. Internal Code Logic Contradiction
  4. Empirical Runtime Failure (Crash / Unhandled 500 / Hang)
* **Valuable Guard Retention:** When live verification proves safe defensive validation (e.g. backend returns `400/403` or UI blocks action), migrate the spec to `tests/guards/<module>-guard-<id>.spec.ts` (`GUARD-xxx`) for permanent regression protection. Delete only syntactically broken or invalid scripts.

---

## 8. Compact Quality Gate Checklist
Execution skills enforce detailed C1–C6 constraints (Anti-Over-Mocking, Dynamic Data Isolation, Multi-Viewport, State Concurrency, Zero Floating Promises, Production Safety Gate) and run `qa-agent quality-gate <files>` (or `qa-agent quality-gate --git-diff`) before task completion:
* `PW-001` to `PW-005`: Zero arbitrary sleeps, zero floating promises, verified test IDs, no focused tests.
* `SEC-001` to `SEC-002`: Zero hardcoded credentials, masked authorization headers.
* `PY-001` to `PY-003`, `ARCH-001` to `ARCH-002`: AST checks against silent exceptions and import violations.
* `QA-001` to `QA-005`: No false completion, verified bug/guard evidence, Human Gate 2 SHA-256 compliance.
*(Full rule specification: `references/quality-gate-rules.md` — resolve from any repo via `qa-agent path references/quality-gate-rules.md`; execution mechanics: `skills/automation-implementation/SKILL.md`)*

---

## 9. Checkpoint Resumption Protocol (Atomic Resumption Card)
When starting or resuming a session:
1. Run validation to obtain the 7-line Atomic Resumption Card:
   ```bash
   qa-agent state validate
   ```
   Card output format:
   ```text
   VALID: yes
   MODULE: checkout
   MODE: standard
   STATE: RUNTIME_INVESTIGATION
   NEXT_SKILL: playwright-investigation
   NEXT_ACTION: verify pending runtime gaps
   BLOCKER: none
   ```
2. **Routing:** If `VALID: yes`, immediately load `NEXT_SKILL` and invoke `NEXT_ACTION`. If `VALID: no` (exit code 1), inspect `BLOCKER` and resolve before proceeding.
3. System never self-transitions states or fabricates false resumes; SHA-256 integrity and Human Decision Gates are strictly verified.

---

## 10. Completion Criteria
* Workflow reaches `COMPLETED` state.
* All intermediate artifacts (`module-context.md`, `<module>-gaps.md`, optional `<module>-runtime-investigation.md`, `<module>-testcases.xlsx`, test spec files, `automation-summary.md`) are verified and recorded.
