---
name: playwright-investigation
description: >-
  Verifies discovered requirement gaps directly on the live UI using a Hybrid Architecture
  (Playwright CLI primary for white-box/codebase, Playwright MCP fallback for black-box/exploration).
  Produces annotated visual evidence (evidence/ + <module>-bug-report.md), executable Playwright
  repro specs (tests/repro/<module>-gap-<id>.spec.ts) with --headed commands, and DevTools diagnostics.
---

# Skill: Playwright Live UI Verification & Reproduction (Step 3A)

## 1. Description & Trigger Conditions
* **Purpose:** Verify on the live UI whether Step 2 requirement gaps (`GAP-xxx`) actually occur. Produce **Dual Proof** for every confirmed observable gap — (1) **annotated step-by-step screenshots** in `evidence/` compiled into `<module-name>-bug-report.md` and (2) **standalone Playwright repro specs** (`tests/repro/<module>-gap-<id>.spec.ts`) with `--headed` CLI commands (never `--debug` Inspector pause mode) — using our Hybrid Architecture:
  * **Primary Engine (White-Box / Grey-Box): Playwright CLI Execution** — Interactive live DOM probing, screenshot capture, and deterministic spec verification via `npx playwright test` (~1.5s, zero token overhead).
  * **Secondary / Fallback Engine (Black-Box / Obfuscated DOM): Playwright MCP Interactive Tools** — Fallback (`browser_navigate`, `browser_snapshot`, `browser_click`, `browser_evaluate`, `browser_take_screenshot`, `browser_console_messages`, `browser_network_requests`) when shell CLI access is unavailable or DOM selectors are obfuscated.
* **Triggers:** State transitions from `GAP_ANALYSIS` $\rightarrow$ `RUNTIME_INVESTIGATION` (bypassing Step 3 directly to `TESTCASE_GENERATION` is strictly prohibited).
* **Shared Standards:** Follow `skills/gap-reproduction/SKILL.md` for Zero-Sleep (`waitForTimeout` prohibited), `page.on(...)` listener boilerplate, `package.json` shortcut registration, and Production Safety Gate rules.

## 2. Inputs & Prerequisites
* Target module URL (allowlisted `local`/`test`/`staging` only; HALT on Production per `workflow-orchestrator` Section 5), credentials from `.env.local` (never persisted in `.qa-state.json`).
* `module-context.md` (Step 1) and `<module-name>-gaps.md` (Step 2).

## 3. Step-by-Step UI Verification Sequence

### 3.1. Filter Observable UI Gaps & Production Safety Gate
* Isolate UI-observable gaps; mark backend-only rules as `[Verified via AST - No UI Rendering]`.
* Enforce Production Safety Gate: prefix mutating test data with `[QA-TEST]` or `qa_<timestamp>_<uuid>`, add teardown cleanup, and mask all credentials/tokens.

### 3.2. Live UI Inspection (Hybrid Engine + Anti-Loading-Screen Clearance)
1. **Navigate & Settle:** Open target route; enforce **Anti-Loading-Screen Clearance Protocol** (never capture snapshots or screenshots while spinners or skeleton loaders are active).
2. **Inspect & Reproduce:** Use Playwright CLI / `npx playwright test` (primary) or Playwright MCP (`browser_snapshot`, `browser_click`) as fallback to execute the suspected scenario faithfully.
3. **Resilient Precondition Seeding & Fault Injection:**
   * Seed prerequisite states via direct API/RPC in `beforeAll` instead of slow UI setup.
   * Use `page.route()` to deterministically inject rare edge cases (`429`, `500`, network timeout, duplicate flags) without polluting staging DB.

### 3.3. Mandatory DevTools Diagnostics Protocol (Console & Network Harvesting)
Every investigated UI gap MUST harvest runtime errors (Tri-Layer Evidence: UI State + Runtime Diagnostics + AST Code):
1. **Console Errors (`browser_console_messages` / `page.on('console'|'pageerror')`):** Capture only `level: "error"`, uncaught exceptions, and unhandled Promise rejections (top 1–3 distinct errors; or record `[CLEAN - Zero Console Errors]`).
2. **Network Failures (`browser_network_requests` / `page.on('response')`):** Retain only HTTP status `>= 400`, aborts, timeouts, or CORS blocks (discard `2xx/3xx` static assets; redact auth headers/tokens; or record `[CLEAN - All Network Requests 2xx/3xx]`).
3. **Silent Failures:** If UI stays static/unresponsive while DevTools captures a console exception or `500`, flag as **CRITICAL SILENT FAILURE**.
4. **Bounded Output:** Normalize/redact logs and save full diagnostics to `<module-name>-network-diagnostics.json` via `scripts/playwright_diagnostics.py` (`filter_diagnostics`, `save_diagnostic_artifact`, `format_chat_diagnostics_summary`); print only top distinct errors and artifact path in chat.

### 3.4. Valuable Repro Guard Retention & Anti-Fabrication Protocol
* **Zero Fake Assertions:** Never invent fake mocks or inverted assertions to claim a bug when live execution proves the app handles the scenario safely.
* **Negative Testing & Security Guard Verification:** When verifying restricted access or validation rules, if the UI correctly renders a `disabled` button or explanatory warning banner $\rightarrow$ record `[PASS - GUARD ACTIVE: Security guard functioning correctly]`. Strictly prohibit reporting intended disabled/restricted controls as defects.
* **Valuable Guard Migration:** When live verification proves a defensive guard holds:
  1. Migrate valid defensive spec to `tests/guards/<module>-guard-<id>.spec.ts` (`GUARD-xxx`) and register via `python scripts/state_manager.py register-guard <id> <title> <spec_path>`. Delete only broken/defective scripts.
  2. Roll back from active `GAP-xxx` list in `<module-name>-gaps.md` into `## 2. Verified Security Guards (GUARD-xxx, PASS)`.

### 3.5. Dual Proof Deliverables (Confirmed Gaps Only — Never `--debug`)
1. **Annotated Visual Evidence (`evidence/` + `<module-name>-bug-report.md`):**
   * Capture settled step-by-step screenshots into `evidence/` (`evidence/bug-01-step1.png`, `evidence/bug-01-step2.png`).
   * Highlight the defective element via `templates/playwright-annotate-helper.js` (`captureAnnotatedScreenshot`, or `page.evaluate` / `browser_evaluate` fallback) with `#dc2626` red border + Vietnamese callout pill (Step 1) and `#b45309` orange border (Step 2), then remove overlay.
   * Compile confirmed `BUG-01..xx` into `<module-name>-bug-report.md` (`references/bug-report-template.md`) and verify 100% image existence via:
     `python scripts/verify_and_embed_images.py <module-name>-bug-report.md`
2. **Executable Repro Spec (`tests/repro/<module>-gap-<id>.spec.ts`) & Mandatory Pre-Delivery Gate:**
   * Author zero-sleep spec per `skills/gap-reproduction/SKILL.md` and run `npx playwright test tests/repro/<module>-gap-<id>.spec.ts --project=chromium-desktop` before delivery (auto-repair locator drift until harness is clean).
   * Embed 1-click `--headed` commands (`npx playwright test tests/repro/<module>-gap-<id>.spec.ts --project=chromium-desktop --headed` and `npm run <module>:gap:<id>`, never `--debug`) and `BUG-xx` cross-links in `<module-name>-gaps.md`.

### 3.6. Epistemic Restriction & Seamless State Transition
* Live observation records **what the app currently does**, not whether it is correct business policy (subject to BA/PO review).
* Save artifacts and advance in one command:
  `python scripts/state_manager.py step-complete TESTCASE_GENERATION --artifact gap_analysis=<module-name>-gaps.md --artifact bug_report=<module-name>-bug-report.md "Verified UI gaps with annotated bug report, repro specs, and DevTools diagnostics."`

## 4. Expected Outputs & Completion Criteria
* `evidence/bug-xx-step*.png` + `<module-name>-bug-report.md` (100% verified via `scripts/verify_and_embed_images.py`).
* `tests/repro/<module>-gap-<id>.spec.ts` (and `tests/guards/` for verified guards) with `--headed` commands (`npm run <module>:gap:<id>`).
* Updated `<module-name>-gaps.md` + `<module-name>-network-diagnostics.json`; state transitioned to `TESTCASE_GENERATION`.
* **Failure Handling:** If app is unreachable, tag `[UNABLE_TO_VERIFY_UI]`, preserve AST evidence, and provide repro spec for future execution.
