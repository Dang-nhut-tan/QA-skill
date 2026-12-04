---
name: gap-reproduction
description: Verifies Step 2 gaps live via Playwright Hybrid and embeds 2-3 annotated evidence/ screenshots directly in <module>-gaps.md at Step 3.
---

# Skill: Gap Reproduction Engineering Standards (Step 3 Shared Capability)

## 1. Description & Trigger Conditions
* **Purpose:** Serves as the dedicated runtime verification bridge between **Step 2 (Requirement Gap Analysis)** and **Step 4 (Test Case Design)**. Takes suspected discrepancy items (`GAP-xxx`), physically tests them on live web UI and API endpoints using the **Hybrid Architecture** (Playwright CLI primary for white-box/codebase, Playwright MCP fallback for black-box/exploration), eliminates false alarms (Anti-False-Alarm Protocol), captures **2–3 step-by-step annotated screenshots** (red frame + concise callout text) into `evidence/`, and embeds the screenshots plus DevTools/API runtime proof **directly under each numbered `GAP-xxx` item in `<module>-gaps.md`**. **Do NOT author standalone Step 3 repro `.spec.ts` files, do NOT output `--headed` or `--debug` commands, and do NOT create a separate bug report file.** Official Playwright automation code is authored only at Step 6 (`automation-implementation`) after Human Gate 2 approval.
* **Triggers:**
  * Completed Step 2 (`requirement-gap-analysis`) with identified gaps.
  * Workflow state is `RUNTIME_INVESTIGATION` or `API_INVESTIGATION`.
  * Direct user request to reproduce or verify reported requirement gaps.

## 2. Inputs
* `<module>-gaps.md` containing the numbered list of suspected gaps (`### 1. GAP-001`, `### 2. GAP-002`...).
* `module-context.md` from Step 1.
* Staging or local dev application URL (e.g., `baseURL: 'http://localhost:3000'` or configured staging URL).
* Test credentials from `.env.local` or configured environment variables (never hardcoded).

## 3. Step-by-Step Execution Sequence

### Phase 1: Live Verification via Hybrid Engine (Empirical Verification)
1. **Engine Selection:**
   - **Primary Live Verification (`npx playwright cli` / ephemeral Node+Playwright runner):** Use Playwright CLI (`open`, `snapshot`, `click`, `fill`) or a temporary verification script (deleted immediately after capturing screenshots) to inspect live DOM elements, collect diagnostics, and capture annotated screenshots without leaving throwaway spec files behind.
   - **Fallback (Playwright MCP Interactive Tools):** Activate Playwright MCP interactive tools (`browser_navigate`, `browser_snapshot`, `browser_click`, `browser_evaluate`, `browser_take_screenshot`, `browser_console_messages`, `browser_network_requests`) when direct shell CLI access is unavailable or DOM selectors are obfuscated.
2. **Navigate & Await Settlement (`npx playwright cli open`):**
   - Open target page: `npx playwright cli open <url>`.
   - Await page ready state (`document.readyState === 'complete'`) and ensure loading spinners are settled.
3. **Inspect Accessibility Snapshot & Deterministic Ref IDs (`npx playwright cli snapshot`):**
   - Capture live DOM tree: `npx playwright cli snapshot`.
   - Extract real button roles, inputs, placeholders, and container refs (`e1`, `e2`, `e3`...).
4. **Execute Interaction & Capture Step-by-Step Evidence:**
   - Faithfully execute the suspected scenario (`npx playwright cli fill e1 "data"`, `npx playwright cli click e2`, or equivalent MCP / ephemeral Playwright calls) and pause only on settled states (never spinners) to capture 2–3 annotated screenshots.
5. **Harvest Runtime Diagnostics & Clean Up Session:**
   - Extract console errors: `npx playwright cli console error`.
   - Extract failed network requests: `npx playwright cli requests`.
   - Close browser session: `npx playwright cli close`.
   - Attach in-process Playwright event listeners in the generated spec for CI execution:
     ```javascript
     const consoleErrors = [];
     const failedResponses = [];

     page.on('console', message => {
       if (message.type() === 'error') consoleErrors.push(message.text());
     });

     page.on('pageerror', error => {
       consoleErrors.push(error.message);
     });

     page.on('response', response => {
       if (response.status() >= 400) {
         failedResponses.push({
           method: response.request().method(),
           url: response.url(),
           status: response.status(),
         });
       }
     });
     ```
   - Retain only `error`/`pageerror` and responses with status $\ge 400$; discard static `2xx/3xx` assets.
   - Redact sensitive query tokens and authorization headers.
   - Save full evidence to an artifact (`<module>-network-diagnostics.json`) via `scripts/playwright_diagnostics.py` (`filter_diagnostics`, `save_diagnostic_artifact`, `format_chat_diagnostics_summary`). Chat receives only top distinct errors and artifact path.
   - Retain tri-layer evidence: UI state, runtime diagnostic, and AST grounding.
6. **Anti-False-Alarm & Security Guard Recording Protocol:**
   - If live interaction proves the app functions safely, displays a clear validation message, or does not crash:
     * **IMMEDIATELY ROLL BACK TO `<module>-gaps.md`:** Remove the suspected gap from the active defect list.
     * Reclassify as `Verified Security Guards (GUARD-xxx, PASS)` inside `<module>-gaps.md` with the observed live evidence (and clean up any temporary verification script).
     * **STOP:** Do NOT keep false-alarm gaps in the active defect list and do NOT author standalone Step 3 reproduction specs.

---

### Phase 2: Annotated Visual Evidence (2–3 Screenshots in `evidence/`) Embedded in `<module>-gaps.md`
For every confirmed genuine gap (`GAP-xxx`):
1. **Capture 2–3 Annotated Step-by-Step Screenshots (`evidence/`):**
   - While reproducing via **Playwright CLI** or **Playwright MCP**, capture **2–3 settled UI states** showing the exact failure sequence (e.g., `evidence/gap-001-step1-input.png`, `evidence/gap-001-step2-action.png`, `evidence/gap-001-step3-error.png`) — **never capture loading spinners**.
   - **Mandatory Visual Annotation (Red Frame + Callout Text):** Before capturing each screenshot, use the reusable zero-dependency helper `templates/playwright-annotate-helper.js` (resolve from any repo via `qa-agent path templates/playwright-annotate-helper.js`; `captureAnnotatedScreenshot`, or `page.evaluate` / `browser_evaluate` fallback) to highlight the exact defective control/state with a high-contrast border (red `#dc2626` for primary defect / Step 1 & final error state, amber-orange `#b45309` for intermediate state / Step 2) and a concise callout text badge in the user's language (e.g. Vietnamese), then remove the overlay cleanly.
   - **Single-File Delivery (`<module>-gaps.md` ONLY):** Embed the 2–3 annotated screenshots with clear step captions, DevTools console/network logs, and AST root cause **directly under `### N. GAP-xxx` inside `<module>-gaps.md`**. Do **NOT** create a separate bug report file.
   - **Verify Image Integrity:** Run `qa-agent verify-images <module>-gaps.md` *(runs `verify_and_embed_images.py`)* to confirm 100% of referenced images exist on disk and render cleanly.
2. **Strict Prohibitions at Step 3:**
   - **NO Step 3 Repro Specs:** Do **NOT** create standalone Step 3 `.spec.ts` reproduction files or register `package.json` shortcut commands; official Playwright automation specs are authored at Step 6 (`automation-implementation`) after Human Gate 2 approval.
   - **NO `--headed` or `--debug` Commands:** Do NOT emit `--headed` playback commands or `--debug` Inspector pause commands in `<module>-gaps.md`.
   - **Cleanup:** Delete any temporary probe/screenshot helper scripts immediately after images are verified on disk.
3. **Strict Zero Hardcoded Timeout Standard (Zero Sleep Policy):**
   > [!WARNING]
   > **STRICT PROHIBITION: NEVER USE ARBITRARY SLEEPS OR `waitForTimeout()`.**
   > Hardcoded sleeps cause flaky verification and artificial slowdowns. Use web-first asynchronous waits:
   > - **Verify Zero Request Triggered (Safe Silent Drop / Form Validation Guard):**
   >   ```typescript
   >   const requestPromise = page.waitForRequest(
   >     (req) => req.url().includes('/target-api/'),
   >     { timeout: 1500 }
   >   ).then(() => true).catch(() => false);
   >   await triggerButton.click();
   >   const wasDispatched = await requestPromise;
   >   expect(wasDispatched).toBe(false);
   >   ```
   > - **Network / API Settlement (NEVER use deprecated `networkidle`):** Use `await page.waitForResponse(res => res.url().includes('/api/') && res.ok())` or web-first UI readiness assertions.
   > - **Locator / Visual State Settlement:** Use `await expect(locator).toBeVisible({ timeout: 5000 })`, `toBeEnabled()`.
   > - **URL Transition Settlement:** Use `await page.waitForURL('**/expected/path**')`.

---

### Phase 3: Update `<module>-gaps.md` In-Place (Single Source of Truth)
Under each numbered gap item in `<module>-gaps.md` (`### 1. GAP-001`, `### 2. GAP-002`...):
- Mark verification status (`CONFIRMED` with runtime proof, or rolled back to `## 2. Verified Security Guards (GUARD-xxx, PASS)`).
- Embed **2–3 annotated step-by-step screenshots** (`![Bước 1: ...](evidence/gap-001-step1.png)` ...) plus concise reproduction steps, DevTools console/network diagnostics, and sanitized API evidence (when applicable).
- Run `qa-agent verify-images <module>-gaps.md` *(runs `verify_and_embed_images.py`)* and confirm exit code `0`.

## 4. Expected Outputs
* 2–3 annotated step-by-step screenshots per confirmed UI gap in `evidence/` (red frame + callout text).
* Updated `<module>-gaps.md` (single consolidated report containing Verified Security Guards `GUARD-xxx`, confirmed `GAP-xxx` with embedded annotated screenshots & runtime/API proof, and non-blocking advisories `ADV-xxx`), 100% verified via `qa-agent verify-images <module>-gaps.md` (`verify_and_embed_images.py`).
* `<module>-network-diagnostics.json` (when console/network errors were captured); zero throwaway Step 3 `.spec.ts` files left behind.
