---
name: playwright-investigation
description: Verifies UI gaps via Playwright CLI/MCP, capturing DevTools logs and 2-3 annotated screenshots in <module>-gaps.md.
---

# Skill: Playwright Live UI Verification & Visual Proof (Step 3A)

## 1. Purpose, Hybrid Engine & Triggers
* **Purpose:** Verify Step 2 UI gaps (`GAP-xxx`) live and embed **2–3 red-annotated step-by-step screenshots** (`evidence/`) plus DevTools diagnostics **directly inside `<module-name>-gaps.md`**. Do **NOT** create a separate bug report file, Step 3 repro `.spec.ts` files, or `--headed`/`--debug` commands (official automation specs are authored at Step 6 after Human Gate 2).
* **Hybrid Architecture:**
  * **Primary Engine (White-Box / Grey-Box): Playwright CLI Execution** — Live probing and screenshot capture via `npx playwright test` or an ephemeral Playwright Node script (deleted right after capture).
  * **Secondary / Fallback Engine (Black-Box / Obfuscated DOM): Playwright MCP Interactive Tools** — Fallback (`browser_navigate`, `browser_snapshot`, `browser_click`, `browser_evaluate`, `browser_take_screenshot`, `browser_console_messages`, `browser_network_requests`) when CLI is unavailable or DOM selectors are obfuscated.
* **Trigger:** `GAP_ANALYSIS` → `RUNTIME_INVESTIGATION` (never bypass Step 3 directly to `TESTCASE_GENERATION`).
* **Self-Contained Runtime Rules:** Zero-Sleep (`waitForTimeout` / `networkidle` prohibited; wait on `expect(locator).toBeVisible()`, `waitForResponse`, `waitForURL`, or `page.waitForRequest(req => req.url().includes('/api/'), { timeout: 1500 }).then(() => true).catch(() => false)` to prove a silent drop). Allowlist `local`/`test`/`staging` only (HALT on Production); prefix mutating test data `[QA-TEST]`, clean up after probing, and mask credentials.

## 2. Inputs
* Target URL + credentials from `.env.local` (never persisted in `.qa-state*.json`), `reports/<module>/module-context.md` (Step 1), `reports/<module>/<module>-gaps.md` (Step 2).

## 3. Verification Sequence
1. **Filter Observable UI Gaps:** Mark backend-only rules `[Verified via AST - No UI Rendering]`. Seed preconditions via API where possible; use `page.route()` only for rare fault injection (`429`/`500`/timeout).
2. **Navigate & Anti-Loading-Screen Clearance:** Wait for settled UI state — never snapshot or screenshot active spinners or skeleton loaders.
3. **Mandatory DevTools Diagnostics Protocol:**
   * **Console (`browser_console_messages` / `page.on('console'|'pageerror')`):** Keep only `level: "error"`, uncaught exceptions, and unhandled rejections (top 1–3 distinct, or `[CLEAN - Zero Console Errors]`).
   * **Network (`browser_network_requests` / `page.on('response')`):** Keep only HTTP `>= 400`, aborts, timeouts, or CORS failures; discard `2xx/3xx` static assets; redact auth headers/tokens (or `[CLEAN - All Network Requests 2xx/3xx]`).
   * **Silent Failure:** Static/unresponsive UI + console error or `500` → flag **CRITICAL SILENT FAILURE**.
   * **Bounded Output:** Save sanitized diagnostics to `reports/<module>/<module>-network-diagnostics.json` via `scripts/playwright_diagnostics.py` (`filter_diagnostics`, `save_diagnostic_artifact`, `format_chat_diagnostics_summary`).
4. **Negative Testing & Security Guard Verification (Anti-Fabrication, Anti-False-Alarm & Guard Rollback):**
   * Never invert assertions or fabricate bugs when the app behaves safely.
   * When restricted actions are properly blocked (`disabled` button / warning banner) → record `[PASS - GUARD ACTIVE: Security guard functioning correctly]`, move the item out of `GAP-xxx` into `## 2. Verified Security Guards (GUARD-xxx, PASS)`, and delete any temporary probe script.
5. **Capture & Embed 2–3 Annotated Screenshots (`reports/<module>/evidence/`):**
   * Capture **2–3 settled screenshots** per confirmed UI gap (`reports/<module>/evidence/gap-001-step1-input.png`, `step2-action.png`, `step3-error.png`) annotated via `templates/playwright-annotate-helper.js` (`qa-agent path templates/playwright-annotate-helper.js`; `#dc2626` red border for trigger/defect, `#b45309` orange for intermediate state) and remove the overlay cleanly.
   * Embed directly under each `GAP-xxx` in `reports/<module>/<module>-gaps.md` (`qa-agent path references/requirement-gaps-template.md`) and verify 100% image integrity via:
     `qa-agent verify-images reports/<module>/<module>-gaps.md` *(runs `verify_and_embed_images.py`)*
6. **Epistemic Restriction & Advance State:**
   * Report observed behavior neutrally (business policy rests with BA/PO). If app is unreachable, tag `[UNABLE_TO_VERIFY_UI]` with AST proof + manual steps.
   * Advance state (transition to `API_INVESTIGATION` first if backend/API gaps remain, otherwise advance to `TESTCASE_GENERATION`):
     `qa-agent state step-complete TESTCASE_GENERATION --artifact gap_analysis=reports/<module>/<module>-gaps.md "Verified UI gaps with 2-3 annotated screenshots and DevTools diagnostics embedded in gaps report."`
