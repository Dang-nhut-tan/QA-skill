---
name: playwright-investigation
description: Verifies UI gaps live via Playwright CLI/MCP, captures DevTools diagnostics and 2-3 annotated screenshots embedded directly in <module>-gaps.md at Step 3A.
---

# Skill: Playwright Live UI Verification & Reproduction (Step 3A)

## 1. Description & Trigger Conditions
* **Purpose:** Verify on the live UI whether Step 2 requirement gaps (`GAP-xxx`) actually occur. For every confirmed observable gap, produce **Visual & Runtime Proof directly inside `<module-name>-gaps.md`** — **2–3 step-by-step annotated screenshots** (red border + callout text) in `evidence/` plus DevTools console/network diagnostics. **Do NOT create a separate bug report file and do NOT author Step 3 Playwright repro `.spec.ts` files or `--headed`/`--debug` commands** (official Playwright automation specs are authored at Step 6 after Human Gate 2 approval) — using our Hybrid Architecture:
  * **Primary Engine (White-Box / Grey-Box): Playwright CLI Execution** — Interactive live DOM probing and annotated screenshot capture via `npx playwright cli` or ephemeral Playwright runner (cleaned up immediately after capture).
  * **Secondary / Fallback Engine (Black-Box / Obfuscated DOM): Playwright MCP Interactive Tools** — Fallback (`browser_navigate`, `browser_snapshot`, `browser_click`, `browser_evaluate`, `browser_take_screenshot`, `browser_console_messages`, `browser_network_requests`) when shell CLI access is unavailable or DOM selectors are obfuscated.
* **Triggers:** State transitions from `GAP_ANALYSIS` $\rightarrow$ `RUNTIME_INVESTIGATION` (bypassing Step 3 directly to `TESTCASE_GENERATION` is strictly prohibited).
* **Shared Standards:** Follow `skills/gap-reproduction/SKILL.md` for Zero-Sleep (`waitForTimeout` prohibited), `page.on(...)` listener boilerplate, 2–3 annotated screenshot rules, and Production Safety Gate rules.

## 2. Inputs & Prerequisites
* Target module URL (allowlisted `local`/`test`/`staging` only; HALT on Production per `workflow-orchestrator` Section 5), credentials from `.env.local` (never persisted in `.qa-state.json`).
* `module-context.md` (Step 1) and `<module-name>-gaps.md` (Step 2).

## 3. Step-by-Step UI Verification Sequence

### 3.1. Filter Observable UI Gaps & Production Safety Gate
* Isolate UI-observable gaps; mark backend-only rules as `[Verified via AST - No UI Rendering]`.
* Enforce Production Safety Gate: prefix mutating test data with `[QA-TEST]` or `qa_<timestamp>_<uuid>`, add teardown cleanup, and mask all credentials/tokens.

### 3.2. Live UI Inspection (Hybrid Engine + Anti-Loading-Screen Clearance)
1. **Navigate & Settle:** Open target route; enforce **Anti-Loading-Screen Clearance Protocol** (never capture snapshots or screenshots while spinners or skeleton loaders are active).
2. **Inspect & Reproduce:** Use Playwright CLI / ephemeral Playwright script (primary) or Playwright MCP (`browser_snapshot`, `browser_click`) as fallback to execute the suspected scenario faithfully and capture screenshots.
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
* **Guard Rollback:** When live verification proves a defensive guard holds:
  1. Remove the suspected item from the active `GAP-xxx` list in `<module-name>-gaps.md` and record it under `## 2. Verified Security Guards (GUARD-xxx, PASS)` with observed live evidence.
  2. Delete any temporary probe script so no stale Step 3 spec files remain.

### 3.5. Annotated Visual Proof Embedded Directly in `<module-name>-gaps.md` (Single File)
1. **Capture 2–3 Annotated Step-by-Step Screenshots (`evidence/`):**
   * Capture **2–3 settled step-by-step screenshots** per confirmed UI gap into `evidence/` (e.g., `evidence/gap-001-step1-input.png`, `evidence/gap-001-step2-action.png`, `evidence/gap-001-step3-error.png`).
   * Highlight the exact defective element via `templates/playwright-annotate-helper.js` (resolve via `qa-agent path templates/playwright-annotate-helper.js`; `captureAnnotatedScreenshot`, or `page.evaluate` / `browser_evaluate` fallback) with `#dc2626` red border + concise callout text badge (Step 1 / defect state) and `#b45309` orange border (Step 2 / intermediate state), then remove the overlay cleanly.
2. **Embed Directly Under Each `GAP-xxx` in `<module-name>-gaps.md` (NO Separate Bug Report & NO Step 3 Repro Specs):**
   * Embed the 2–3 annotated screenshots (`![Bước 1: ...](evidence/gap-001-step1.png)` ...), step captions, and DevTools console/network diagnostics directly under each numbered `GAP-xxx` in `<module-name>-gaps.md` (`references/requirement-gaps-template.md` — resolve via `qa-agent path references/requirement-gaps-template.md`).
   * Do **NOT** create a separate bug report file and do **NOT** author Step 3 Playwright repro `.spec.ts` files or `--headed`/`--debug` commands.
   * Verify 100% image existence via:
     `qa-agent verify-images <module-name>-gaps.md` *(runs `verify_and_embed_images.py`)*

### 3.6. Epistemic Restriction & Seamless State Transition
* Live observation records **what the app currently does**, not whether it is correct business policy (subject to BA/PO review).
* Save artifacts and advance in one command:
  `qa-agent state step-complete TESTCASE_GENERATION --artifact gap_analysis=<module-name>-gaps.md "Verified UI gaps with 2-3 annotated screenshots and DevTools diagnostics embedded in gaps report."`

## 4. Expected Outputs & Completion Criteria
* `evidence/gap-xxx-step*.png` (2–3 red-annotated screenshots per confirmed UI gap) embedded directly inside `<module-name>-gaps.md` (100% verified via `qa-agent verify-images` / `verify_and_embed_images.py`).
* Updated `<module-name>-gaps.md` (including Verified Security Guards `GUARD-xxx`) + `<module-name>-network-diagnostics.json`; state transitioned to `TESTCASE_GENERATION`.
* **Failure Handling:** If app is unreachable, tag `[UNABLE_TO_VERIFY_UI]` in `<module-name>-gaps.md`, preserve AST evidence, and document exact manual verification steps.
