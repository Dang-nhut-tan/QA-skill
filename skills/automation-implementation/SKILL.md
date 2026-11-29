---
name: automation-implementation
description: >-
  Inspects the approved Excel workbook, enforces Human Approval Gate 2, filters for 'Automation Ready = Yes',
  reuses established Page Objects and fixtures via CodeGraph, and writes clean, robust automation test scripts
  strictly mapped to approved Excel Test Case IDs (non-destructive, zero sleeps, collision-resistant, web-first).
---

# Skill: Automation Implementation & Readiness Filter (Step 6)

## 1. Description & Trigger Conditions
* **Purpose:** Unified Step 6 automation engine:
  1. **Phase 6.1 (Automation Readiness Filter):** Ingests the user-approved Excel workbook (`.xlsx`), enforces Human Approval Gate 2 (verifying the SHA-256 artifact hash on disk), and filters strictly for test cases marked `Automation Ready = Yes` with zero tampering of approved expected results.
  2. **Phase 6.2 (Framework Inspection & Method Reuse):** Inspects the host project's testing infrastructure (Playwright/Jest/PyTest, Page Object Models, fixtures) via CodeGraph and strictly reuses existing methods.
  3. **Phase 6.3 (POM Test Authoring & Quality Gate):** Generates clean, robust automation test scripts strictly mapped to approved Excel Test Case IDs, adhering to 6 critical constraints (anti-over-mocking, collision-resistant data, multi-viewport, process locks, zero floating promises, production safety gate) and verified by `scripts/quality_gate.py`.
* **Triggers:**
  * User approves test cases at Step 5 (`WAITING_FOR_APPROVED_TESTCASES`) and provides approval.
  * Direct request to implement test automation for approved test cases.

## 2. Inputs
* **Required:**
  * Path to user-approved Excel workbook (e.g. `<module-name>-testcases.xlsx`).
  * `.qa-state.json` with valid Human Gate 2 approval metadata and SHA-256 hash.
  * Project source code and existing `tests/` directory.

## 3. Prerequisites
* Valid `.xlsx` workbook available locally.
* Project repository contains or supports a test framework (e.g., Playwright, Cypress, PyTest, Jest).

## 4. Step-by-step Execution Instructions

### Phase 6.1 — Automation Readiness Filter & Human Gate 2 Verification:
1. **Mandatory Human Gate 2 Check & SHA-256 Binding:**
   - Verify approval in `.qa-state.json` contains:
     ```json
     {
       "approval": {
         "approved": true,
         "approved_at": "<ISO-8601>",
         "approved_by": "human",
         "artifact_hash": "<SHA-256 workbook>"
       }
     }
     ```
   - Transition to implementation:
     `python scripts/state_manager.py transition AUTOMATION_IMPLEMENTATION --approval-token <user_token>`
   - State manager strictly validates the real SHA-256 hash of the workbook on disk against `artifact_hash`. Any mismatch immediately blocks transition.
2. **Workbook Inspection & Column Validation:**
   - Execute: python scripts/read_approved_testcases.py <approved_workbook.xlsx> --ready-only -o approved-ready.json
   - Verify sheet `Test Cases` contains all required columns: `Test Case ID`, `Module`, `Test Case Name`, `Preconditions`, `Test Data`, `Test Steps`, `Expected Result`, `Severity`, `Automation Ready`.
3. **Filter Automation-Ready Test Cases:**
   - Extract ONLY rows where `Automation Ready` column equals `Yes` (case-insensitive / bilingual `Có`, `Yes`, `True`, `1`).
   - Strictly do NOT convert `No` or empty values to `Yes`.
   - Strictly do NOT alter or overwrite user-approved `Expected Result` text.
4. **Report Intake Breakdown:**
   - Total test cases in workbook.
   - Count of `Automation Ready = Yes` selected for implementation.
   - Count of skipped cases with listed blockers.

### Phase 6.2 — Inspect Existing Framework & Reusable Components:
1. **Analyze Framework Conventions:**
   * Scan project root for config files: `playwright.config.*`, `cypress.config.*`, `pytest.ini`, etc.
   * Determine test runner, language (TypeScript, JavaScript, Python), and directory conventions (`tests/specs/`, `e2e/`, etc.).
2. **Discover Reusable Assets & Prioritize Existing Methods:**
   * Query CodeGraph and fallback Page Object directories for reusable methods:
     `python scripts/codegraph_discovery.py "<action_name>" --repo "<repo_path>"`
   * **Mandatory Reuse Policy (Prevent Duplicate Code):**
     - **DIRECT_REUSE:** Call existing methods directly (e.g., `await loginPage.clickLogin()`). Do NOT write duplicate locators or inline actions.
     - **CONDITIONAL_REUSE:** Adapt call parameters or wrap the method (e.g., passing optional options). Do NOT re-implement from scratch.
     - **NOT_FOUND / NOT_REUSABLE:** Only implement a new POM method or step when confirmed missing from both CodeGraph and Page Object directories.
   * *Rule:* Never introduce a new testing framework if the project already has one, unless the user explicitly approves.
   * *Rule:* Do not force complex POM structures if the repository follows a simpler functional test pattern. Respect the surrounding style.

### Phase 6.3 — Implement Test Automation:

#### 1. [CRITICAL_FORBIDDEN - ZERO TOLERANCE]
Any AI agent implementing test automation MUST strictly adhere to the following 6 engineering constraints (C1–C6):
1. **C1 (Anti-Over-Mocking Guard):** STRICTLY PROHIBIT 100% network mocking (`page.route`) across the entire test suite. MUST include at least 1-2 real backend mutation tests (real DB / API mutation) to verify that frontend, backend services, and persistence layers interact correctly.
2. **C2 (Collision-Resistant Dynamic Isolation):** STRICTLY PROHIBIT hardcoding static entity/user identifiers (e.g., `'TEST_USER_STATIC'`, `'USER_01'`). MUST generate dynamic, collision-resistant identifiers for parallel execution:
   `const uniqueUserId = 'user_auto_' + Date.now() + '_' + (process.env.TEST_WORKER_INDEX || '0');`
3. **C3 (Multi-Viewport Matrix):** STRICTLY PROHIBIT testing exclusively on a single viewport (e.g., mobile-only). For administration panels, dashboards, and responsive web apps, MUST verify both Desktop (1920x1080) and Mobile responsive viewports.
4. **C4 (Process & State Concurrency):** Prevent race conditions and deadlocks when managing multi-process file locks. Utilize `StateFileLock` with automatic stale lock recovery (process liveness check + TTL timeout).
5. **C5 (Zero Floating Promises):** STRICTLY PROHIBIT un-awaited asynchronous assertions (web-first assertions such as `toBeVisible`, `toHaveText`, `toHaveURL`). Every async expectation must be preceded by `await` to prevent silent false positives.
6. **C6 (Production Safety Gate & Allowlist Verification):**
   - Verify target environment tier before executing any real state mutation (`POST`, `PUT`, `DELETE`).
   - Automatically execute ONLY on allowlisted environments (`localhost`, `127.0.0.1`, `*.test`, `dev.*`, `staging.*`). If the target is **Production** or unverified, HALT and require explicit human confirmation.
   - All mutation test data MUST carry the prefix `[QA-TEST]` or `qa_<timestamp>_<uuid>` for traceability and safe purging.
   - Prefer **per-test `test.extend()` fixture `try/finally` auto-teardown** (safer than `afterAll` under `fullyParallel: true`) to delete or clean up created entities.
   - Prohibit unmasked token/credential logging; mask all authorization headers.
   - Concurrency bursts capped at a maximum of **5 concurrent requests**.

#### 1.5. Senior Playwright POM & Authentication Architecture (MANDATORY)
* **Auth State Reuse (`storageState`):** NEVER repeat UI login in every test. Use a Playwright `setup` project (`tests/setup/auth.setup.ts`) that authenticates once and saves role states to `playwright/.auth/<role>.json` (gitignored), wired via `dependencies: ['setup']`.
* **Multi-Role RBAC Contexts:** For cross-role tests (e.g., Partner creates $\rightarrow$ Student accepts), open isolated contexts via `browser.newContext({ storageState: 'playwright/.auth/student.json' })` instead of logging out/in mid-test.
* **Custom Fixtures (`test.extend()`):** Inject Page Objects (`BasePage` subclasses with `readonly Locator`) and API-seeded test entities with `try/finally` teardown via `tests/fixtures/index.ts` instead of manual `new Page(page)` in every spec.
* **Component Objects & Action/Assertion Boundary:** Extract shared UI widgets (Header, Modal, Toast, Table) into `tests/components/`. Keep **actions & locators inside `pages/` / `components/`** and **`expect()` assertions inside `specs/`**.
* **Readable Reports & Anti-Flake Assertions:** Map Excel `Test Steps` into `await test.step('...', async () => { ... })`, use `expect.soft()` for multi-field form checks, and use `expect.poll()` / `toPass()` for async eventual consistency (NEVER `waitForLoadState('networkidle')` or deprecated `waitForSelector`).

#### 2. Contrastive Code Patterns (DO vs. DON'T)

```typescript
// C1: Anti-Over-Mocking Guard (Real Mutation vs Network Mocking)
// ❌ WRONG:
await page.route('**/api/orders/**', route => route.fulfill({ status: 200, json: { id: 101 } }));
// ✅ CORRECT:
const response = await request.post('/api/orders', { data: dynamicOrderPayload });
expect(response.status()).toBe(201);

// C2: Dynamic Data Isolation (Prevents parallel worker collisions)
// ❌ WRONG:
const testUsername = 'testuser_qa_static';
// ✅ CORRECT:
const testUsername = `user_${Date.now()}_${process.env.TEST_WORKER_INDEX || '0'}`;

// Semantic Locators & Web-First Assertions (NEVER waitForSelector / networkidle / raw CSS)
// ❌ WRONG:
await page.waitForSelector('role="progressbar"');
expect(page.locator('.alert-success')).toBeVisible(); // floating promise + brittle CSS
// ✅ CORRECT:
await expect(page.getByRole('progressbar')).toBeHidden({ timeout: 5000 });
await expect(page.getByRole('alert')).toBeVisible();
```

#### 3. Review, Self-Correction & Mandatory AI Coding Quality Gate:

1. **Syntax Check:**
   * Run syntax check: `node --check <file>` or language compiler.

2. **Automated AI Coding Quality Gate (`scripts/quality_gate.py`):**
   * The AI agent MUST execute the Quality Gate before completing the task:
     ```powershell
     python scripts/quality_gate.py <modified_files>
     ```
   * Enforces all **17 Rules across 5 Groups** (`PW-001..005`, `SEC-001..002`, `PY-001..003`, `ARCH-001..002`, `QA-001..005`). Full rulebook & examples: `references/quality-gate-rules.md`.

3. **AI Auto-Fix Feedback Loop Protocol:**
   - **Vòng lặp:** `Tạo code -> Chạy Quality Gate -> Đọc lỗi -> Sửa đúng nguyên nhân -> Chạy lại Quality Gate -> Chạy test`.
   - **Quy tắc trần:** Tối đa 2 lần tự sửa cho cùng một nhóm lỗi. Nếu không sửa được, báo cáo lỗi còn tồn tại kèm bằng chứng và dừng lại.
   - **Hành vi nghiêm cấm:** CẤM thêm suppression comment (`/* eslint-disable */`, `# noqa`, `// @ts-ignore`), CẤM xóa hoặc làm yếu assertion, CẤM sửa linter rule để ép test xanh, CẤM sửa logic ngoài phạm vi nhiệm vụ.

4. **Technical Self-Audit Verification Card:**
   * At the conclusion of the code generation output, the AI agent MUST output the following audit card:
     ```markdown
     ### Technical Self-Audit Verification Card
     | # | Engineering Standard (C1-C6 & POM) | Status | Code Evidence / Verification Proof |
     |:--|:---|:---:|:---|
     | 1 | C1: Real Backend Mutation Test | PASS | Test ID: TC-XXX executes real mutation without route mocking |
     | 2 | C2: Dynamic Data Isolation | PASS | Line XX: Isolated via Date.now() / worker index |
     | 3 | C3: Multi-Viewport Matrix | PASS | Tested across Desktop (1920x1080) and Mobile viewports |
     | 4 | C4: State Concurrency Safe | PASS | StateFileLock with PID check & TTL recovery applied |
     | 5 | C5: 100% Awaited Assertions | PASS | Linter verified 0 floating promises |
     | 6 | C6: Production Safety & Teardown | PASS | Allowlisted tier, `[QA-TEST]` prefix, fixture teardown |
     | 7 | Senior POM & Auth Reuse | PASS | `storageState`, `test.extend()` DI, `test.step()`, 0 raw locators in spec |
     | 8 | Quality Gate (17 Rules) | PASS | python scripts/quality_gate.py: 0 BLOCK violations |
     ```

5. **Mandatory Pre-Delivery Smoke Execution Gate (Chạy thực tế trước khi bàn giao):**
   * The AI agent MUST execute a live dry-run of the authored test spec:
     `npx playwright test <spec_file> --project=chromium-desktop`
   * Confirm 0 syntax errors, 0 locator timeouts, and 0 harness crashes.
   * If any step fails due to locator changes or timing, auto-repair the script immediately and re-run.
   * STRICTLY PROHIBITED from handing over untested or broken test files to the user.

6. **Transition Workflow State:**
   * Update workflow state:
     `python scripts/state_manager.py transition AUTOMATION_EXECUTION "Automation scripts generated and verified via Quality Gate"`.

## 5. Expected Outputs
* Automated test spec files adhering to the project's native style and Senior Dev standards.
* Traceability mapping between spec functions and Excel Test Case IDs.
* Verified Technical Self-Audit Verification Card confirming C1-C5 and Quality Gate compliance.
* Updated `.qa-state.json` transitioning to `AUTOMATION_EXECUTION`.

## 6. Failure Handling
* If target framework is completely missing: propose the simplest native setup (e.g. Playwright) and seek user approval before creating root configuration files.

## 7. Human Approval Requirements
* Required only if proposing a new test framework not currently in the repo.

## 8. Completion Criteria
* All approved test cases are coded into executable test files.
* `python scripts/quality_gate.py` passes with 0 BLOCK violations.
* Technical Self-Audit Verification Card is provided in the final output.
* State is `AUTOMATION_EXECUTION`.
