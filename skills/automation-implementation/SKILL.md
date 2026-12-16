---
name: automation-implementation
description: Enforces Gate 2 SHA-256 approval, reuses POMs via CodeGraph, and writes Quality-Gate-clean Playwright specs.
---

# Skill: Automation Implementation (Step 6)

## 1. Trigger & Inputs
* **Trigger:** Approved Excel at `WAITING_FOR_APPROVED_TESTCASES` (or state already `AUTOMATION_IMPLEMENTATION` via `automation-readiness`).
* **Inputs:** Approved `<module>-testcases.xlsx`, `.qa-state*.json` with Gate 2 SHA-256 approval, source/test directories.

## 2. Phase 6.1 — Gate 2 & Readiness Guard
* Follow `automation-readiness` to enforce Gate 2 (`qa-agent state approve --workbook <file.xlsx> --by human`), transition via `qa-agent state transition AUTOMATION_IMPLEMENTATION --approval-token <user_token>`, and extract `Automation Ready = Yes` via `qa-agent read-approved <file.xlsx> --ready-only -o approved-ready.json --compact`.
* Never flip `No` → `Yes` and never alter user-approved `Expected Result`. Report total / ready / skipped breakdown.

## 3. Phase 6.2 — Framework & POM Reuse
1. Inspect existing config (`playwright.config.*`, `cypress.config.*`, `pytest.ini`) and match project language/layout — never add a new framework without user approval.
2. Query reusable methods via `qa-agent discover "<action_name>" --repo "<repo_path>"`:
   * **DIRECT_REUSE:** Call existing POM/helper directly.
   * **CONDITIONAL_REUSE:** Wrap or extend parameters without re-implementing.
   * **NOT_FOUND / NOT_REUSABLE:** Author new POM method only when confirmed absent.

## 4. Phase 6.3 — Authoring Standards (C1–C6 & Senior POM)
### 4.1. Six Zero-Tolerance Constraints (C1–C6)
1. **C1 (Anti-Over-Mocking):** Never mock 100% of network traffic; include ≥ 1–2 real backend mutation tests.
2. **C2 (Dynamic Isolation):** Never hardcode static IDs; generate `const uniqueId = 'qa_' + Date.now() + '_' + (process.env.TEST_WORKER_INDEX || '0');`.
3. **C3 (Multi-Viewport):** Cover both Desktop (`1920x1080`) and Mobile viewports for responsive web apps/dashboards.
4. **C4 (Concurrency Safety):** Use `StateFileLock` (PID + TTL stale recovery) for multi-process state locks.
5. **C5 (Zero Floating Promises):** Every async Playwright action and `expect(...)` MUST be `await`-ed.
6. **C6 (Production Safety & Teardown):** Auto-mutate only `local`/`test`/`staging` (HALT on Production); prefix data `[QA-TEST]`/`qa_<ts>_<uuid>`; clean up via per-test `test.extend()` `try/finally` fixtures; mask credentials; cap concurrency ≤ 5.

### 4.2. Senior Playwright POM & Layered Architecture
* **Standard QA Layout** *(match existing repo layout if already established)*:
  * `tests/ui/<module>/*.spec.ts` — UI specs (`expect()` assertions + `await test.step(...)`)
  * `tests/api/<module>/*.spec.ts` — API contract & validation specs
  * `tests/authorization/*.spec.ts` — RBAC & unauthenticated access specs
  * `tests/setup/auth.setup.ts` — one-time login → `playwright/.auth/<role>.json` (gitignored); use `browser.newContext({ storageState })` for multi-role RBAC
  * `pages/<module>.page.ts` — Page Objects (`readonly Locator`, user actions only; no `expect()`)
  * `api/<module>.client.ts` — typed API request helpers (seeding, teardown, API assertions)
  * `fixtures/<module>.fixture.ts` — `test.extend()` injecting POMs, API clients, and `try/finally` cleanup
  * `data/factories/<module>.factory.ts` & `data/models/<module>.model.ts` — `[QA-TEST]`/`qa_<ts>` payload builders & TS interfaces
  * `utils/random-generator.ts` & `utils/environment-validator.ts` — dynamic IDs & non-production URL guard
* **Readable, Scoped & Anti-Flake:** Map Excel steps to `await test.step(...)`; use `expect.soft()` and `expect.poll()` (never `waitForTimeout`, `networkidle`, or `waitForSelector`). Prioritize semantic locators (`getByRole` → `getByLabel` → `getByPlaceholder` → `getByText` → `getByTestId`).
* **Zero Positional Locators (`PW-007`):** In `pages/*.page.ts` and `tests/**/*.spec.ts`, **NEVER** use `.first()`, `.last()`, or `.nth(...)` to select elements by position; use container scoping (`modal.getByRole(...)`, `row.getByRole(...)`) or `.filter({ hasText: ... })` instead.
* **No-Comments Opt-In (`PW-006`):** If `qa-workspace.json` sets `quality_gate.no_comments: true`, omit `//` and `/* */` comments in `.spec.*`/`.page.*` files.

### 4.3. Minimal Contrastive Patterns (DO vs. DON'T)
```typescript
// C1 — Real backend mutation vs. over-mocking
// ❌ await page.route('**/api/orders/**', r => r.fulfill({ status: 200, json: { id: 101 } }));
// ✅
const res = await request.post('/api/orders', { data: dynamicOrderPayload });
expect(res.status()).toBe(201);

// PW-002 / PW-005 — Awaited semantic locator vs. floating brittle assertion
// ❌ expect(page.locator('.alert')).toBeVisible();
// ✅
await expect(page.getByRole('alert')).toBeVisible();
```

## 5. Verification, Quality Gate & Handoff
1. **Syntax & Quality Gate:** Run `node --check <file>` (or `tsc --noEmit`) and `qa-agent quality-gate <modified_files>` (enforces all **18 Rules**, `0 BLOCK`; ref: `qa-agent path references/quality-gate-rules.md`).
2. **Auto-Fix Loop:** `Generate -> Quality Gate -> Fix root cause -> Re-run Gate -> Smoke test`. Max **2 retries** per error class; never add suppression comments (`eslint-disable`, `# noqa`, `@ts-ignore`) or weaken assertions.
3. **Mandatory Smoke Run:** Execute `npx playwright test <spec_file> --project=chromium-desktop` and confirm 0 syntax/harness/locator errors before delivery.
4. **Compact Self-Audit Receipt:** Emit a concise receipt confirming: `C1` (real mutation TC ID), `C2` (dynamic ID), `C3` (Desktop + Mobile viewports), `C4–C6` (locks, 0 floating promises, allowlist + teardown), `Senior POM` (`storageState` + fixtures), `Quality Gate (18 Rules): 0 BLOCK`, and smoke run exit `0`.
5. **Transition State:** `qa-agent state transition AUTOMATION_EXECUTION "Automation scripts generated and verified via Quality Gate"`.
