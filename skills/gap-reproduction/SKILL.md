---
name: gap-reproduction
description: Verifies Step 2 gaps live via Playwright Hybrid and embeds 2-3 annotated evidence/ screenshots directly in <module>-gaps.md at Step 3.
---

# Skill: Gap Reproduction Standards (Step 3 Shared Capability)

## 1. Purpose & Trigger
* **Purpose:** Shared Step 3 verification standard bridging Step 2 (`<module>-gaps.md`) and Step 4 (`testcase-design`) using the **Hybrid Architecture** (Playwright CLI primary + Playwright MCP fallback). Eliminates false alarms, captures **2–3 red-annotated screenshots** in `evidence/`, and embeds screenshots + DevTools/API proof directly in `<module>-gaps.md`.
* **Strict Prohibitions:** Do **NOT** author Step 3 repro `.spec.ts` files, `--headed`/`--debug` commands, or a separate bug report file. Official automation specs are written only at Step 6 after Human Gate 2.
* **Trigger:** State is `RUNTIME_INVESTIGATION` or `API_INVESTIGATION`, or direct request to verify Step 2 gaps.

## 2. Live Verification Workflow
1. **Probe Live UI (Hybrid):**
   * *Primary (`npx playwright cli` or ephemeral Node+Playwright script):* `open <url>` → wait settled (`document.readyState === 'complete'`, no spinners) → `snapshot` → interact (`fill`/`click`) → `console error` & `requests` → `close`. Delete ephemeral script immediately after capture.
   * *Fallback (Playwright MCP):* `browser_navigate`, `browser_snapshot`, `browser_click`, `browser_evaluate`, `browser_take_screenshot`, `browser_console_messages`, `browser_network_requests`.
2. **Capture Diagnostics (Bounded & Redacted):**
   * Attach `page.on('console'|'pageerror'|'response')` in ephemeral probes to retain only `error`/`pageerror` and HTTP `>= 400`; redact tokens/headers; save to `<module>-network-diagnostics.json` via `scripts/playwright_diagnostics.py`.
3. **Zero-Sleep Standard:**
   * NEVER use `waitForTimeout()` or `networkidle`. Use web-first assertions (`await expect(loc).toBeVisible()`, `waitForResponse()`, `waitForURL()`), or `page.waitForRequest(req => req.url().includes('/api/'), { timeout: 1500 }).then(() => true).catch(() => false)` to prove a silent drop.
4. **Anti-False-Alarm Rollback:**
   * If live execution proves the app handles the case safely, move the item out of `GAP-xxx` into `## 2. Verified Security Guards (GUARD-xxx, PASS)` inside `<module>-gaps.md`.
5. **Annotated Screenshots (`evidence/`) & Single-File Verification:**
   * Highlight the target control with `templates/playwright-annotate-helper.js` (`qa-agent path templates/playwright-annotate-helper.js`; red `#dc2626` for trigger/defect, orange `#b45309` for intermediate state), save 2–3 screenshots to `evidence/gap-xxx-step*.png`, and embed directly under `GAP-xxx` in `<module>-gaps.md`.
   * Run `qa-agent verify-images <module>-gaps.md` *(runs `verify_and_embed_images.py`)* and confirm exit `0`.
