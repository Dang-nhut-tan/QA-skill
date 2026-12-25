---
name: playwright-investigation
description: Verifies UI gaps via Playwright CLI/MCP, capturing DevTools logs and 2-3 annotated screenshots in <module>-gaps.md.
---

# Playwright Live UI Verification (Step 3A)

Verify Step 2 UI gaps live and embed **2–3 red-annotated screenshots** (`evidence/`) + DevTools diagnostics inside `<module-name>-gaps.md` (no separate bug report, Step 3 repro `.spec.ts`, or `--headed`/`--debug`).

## 1. Hybrid Architecture & Runtime Rules
* **Primary Engine (White-Box / Grey-Box): Playwright CLI Execution** (`npx playwright test` or ephemeral probe deleted after capture).
* **Secondary / Fallback Engine (Black-Box / Obfuscated DOM): Playwright MCP Interactive Tools** (`browser_navigate`, `browser_snapshot`, `browser_click`, `browser_evaluate`, `browser_take_screenshot`, `browser_console_messages`, `browser_network_requests`) only when CLI cannot inspect DOM.
* **Rules (Hook-enforced; see `rules/AGENTS.md`):** Zero sleeps/`networkidle` (use `expect(loc).toBeVisible()`, `waitForResponse`, or `waitForRequest(..., { timeout: 1500 }).then(() => true).catch(() => false)` to prove silent drops); `local`/`test`/`staging` only; `[QA-TEST]` prefix + cleanup; read creds via dotenv from `.env.local` (never print).
* **Annotate Helper API (skip reading JS file):**
  ```js
  import { captureAnnotatedScreenshot, STEP_COLORS } from '<plugin>/templates/playwright-annotate-helper.js';
  await captureAnnotatedScreenshot(page, locator, outPath, { label, step, color: STEP_COLORS.step1, fullPage: false, placement: 'auto' });
  ```

## 2. Verification Sequence
1. **Filter & Prepare:** Tag backend-only rules `[Verified via AST - No UI Rendering]`; seed via API; use `page.route()` only for fault injection (`429`/`500`/timeout).
2. **Anti-Loading-Screen Clearance:** Wait for settled UI before snapshot/screenshot (never capture active spinners/skeletons).
3. **Mandatory DevTools Diagnostics Protocol:**
   * **Console (`browser_console_messages` / `page.on('console'|'pageerror')`):** Top 1–3 errors/uncaught exceptions (or `[CLEAN - Zero Console Errors]`).
   * **Network (`browser_network_requests` / `page.on('response')`):** Keep HTTP `>= 400`, aborts, timeouts, CORS; redact tokens (or `[CLEAN - All Network Requests 2xx/3xx]`).
   * Static UI + console error/`500` -> flag **CRITICAL SILENT FAILURE**. Persist via `scripts/playwright_diagnostics.py` to `reports/<module>/<module>-network-diagnostics.json`.
4. **Negative Testing & Security Guard Verification (Anti-Fabrication, Anti-False-Alarm & Guard Rollback):** Never invert assertions when the app blocks correctly. Record `[PASS - GUARD ACTIVE]`, move the item out of `GAP-xxx` into `## 2. Verified Security Guards (GUARD-xxx, PASS)` in `<module>-gaps.md`, and delete temp probes.
5. **Capture, Embed & Verify:** Save 2–3 settled screenshots per UI gap (`reports/<module>/evidence/gap-001-step1-input.png`, `step2-action.png`, `step3-error.png`) with `playwright-annotate-helper.js`, embed directly in `<module>-gaps.md`, and run `qa-agent verify-images reports/<module>/<module>-gaps.md --compact` (`verify_and_embed_images.py`).
6. **Advance:** Report neutrally (tag `[UNABLE_TO_VERIFY_UI]` if unreachable). Transition to `API_INVESTIGATION` if API gaps remain, else:
   `qa-agent state step-complete TESTCASE_GENERATION --artifact gap_analysis=reports/<module>/<module>-gaps.md "Verified UI gaps with annotated screenshots"`
