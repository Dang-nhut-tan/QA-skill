---
name: automation-implementation
description: Enforces Gate 2 SHA-256 approval, reuses POMs via CodeGraph, and writes Quality-Gate-clean Playwright specs.
---

# Automation Implementation (Step 6)

## 1. Gate 2 SHA-256 Approval & Readiness Filter
```powershell
qa-agent read-approved <approved_workbook.xlsx> --ready-only -o approved-ready.json --compact --approve-and-transition --approval-token <user_token>
```
* Hash mismatch blocks transition. Select ONLY `Automation Ready = Yes` rows; never flip `No`/empty or alter approved `Expected Result`. Halt on missing columns, unreadable `.xlsx`, or `0` ready cases.

## 2. Framework & POM Reuse
1. Match existing config/layout (`playwright.config.*`, `cypress.config.*`, `pytest.ini`); never introduce a new framework unasked.
2. Batch-discover reuse: `qa-agent discover --actions "a1,a2,a3" --repo "<repo_path>" --compact` (`DIRECT_REUSE` / `CONDITIONAL_REUSE` / `NOT_FOUND`).

## 3. Authoring Standards (C1–C6 & Senior POM)
* **C1–C6:** (C1) >= 1–2 real backend mutation tests (no 100% mocking). (C2) Dynamic IDs (`'qa_' + Date.now() + '_' + (process.env.TEST_WORKER_INDEX || '0')`). (C3) Desktop (`1920x1080`) + Mobile viewports for responsive apps. (C4) `StateFileLock` for multi-process state. (C5) `await` every async Playwright action/`expect`. (C6) `local`/`test`/`staging` only, `[QA-TEST]` prefix, `try/finally` teardown, masked creds, concurrency <= 5.
* **Layered Layout:** `tests/ui/<mod>/*.spec.ts`, `tests/api/<mod>/*.spec.ts`, `tests/authorization/*.spec.ts`, `tests/setup/auth.setup.ts` (`storageState` -> `playwright/.auth/<role>.json`, `browser.newContext({ storageState })` for RBAC), `pages/<mod>.page.ts` (actions only, no `expect()`), `api/<mod>.client.ts`, `fixtures/<mod>.fixture.ts` (`test.extend()` + cleanup), `data/factories|models/`, `utils/`.
* **Locators & Anti-Flake (Hook-enforced `PW-001..007`, `SEC-001`):** Use `await test.step(...)`, `expect.soft()`, `expect.poll()`, semantic locators (`getByRole` -> `getByLabel` -> `getByPlaceholder` -> `getByText` -> `getByTestId`). Inspect L4 JSX in `source_root` before authoring POMs; filter rows by full `uniqueId`. **NO `.first()`/`.last()`/`.nth()` (`PW-007`)**, NO `waitForTimeout`/`networkidle`, NO secrets; omit comments when `quality_gate.no_comments: true` (`PW-006`).

## 4. Verification, Quality Gate & Handoff
1. Run `npx --no-install tsc --noEmit` (when `tsconfig.json` exists) + `qa-agent quality-gate --compact <modified_files>` (`0 BLOCK`; ref `qa-agent path references/quality-gate-rules.md`). Never add suppression comments or weaken assertions (max 2 auto-fix retries/error class).
2. Smoke run: `npx playwright test <spec_file> --project=chromium-desktop` (exit `0`).
3. Emit compact self-audit receipt (`C1–C6`, Senior POM, Quality Gate `0 BLOCK`, smoke exit `0`), then run `qa-agent state transition AUTOMATION_EXECUTION "Automation scripts generated and verified"`.
