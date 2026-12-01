---
name: gap-reproduction
description: >-
  Transforms identified requirement gaps from Step 2 into verified visual bug evidence (annotated
  screenshots in evidence/ + <module>-bug-report.md) and executable Playwright reproduction scripts
  (tests/repro/<module>-gap-<id>.spec.ts) with zero hardcoded timeouts, registers 1-click --headed
  CLI commands (npm run <module>:gap:<id> & npx playwright test ... --headed, never --debug), runs
  pre-delivery test clearance, and cross-links verified bugs & commands under each gap in <module>-gaps.md.
---

# Skill: Gap Reproduction Engineering Standards (Step 3 Shared Capability)

## 1. Description & Trigger Conditions
* **Purpose:** Serves as the dedicated runtime engineering bridge between **Step 2 (Requirement Gap Analysis)** and **Step 4 (Test Case Design)**. Takes suspected discrepancy items (`GAP-xxx`), physically tests them on live web UI and API endpoints using the **Hybrid Architecture** (Playwright CLI primary for white-box/codebase, Playwright MCP fallback for black-box/exploration), eliminates false alarms (Anti-False-Alarm Protocol), captures **annotated step-by-step screenshots** into `evidence/` for `<module>-bug-report.md`, authors clean standalone Playwright bug reproduction specs (`tests/repro/<module>-gap-<id>.spec.ts`) without hardcoded sleeps, executes a headless/headed pre-delivery verification run (strictly NO `--debug` inspector pause mode), and embeds dedicated 1-click `--headed` terminal commands and `BUG-xx` cross-links under each numbered gap item in `<module>-gaps.md`.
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
   - **Primary Live Verification & Code Authoring (`npx playwright cli`):** Use `npx playwright cli` (`open`, `snapshot`, `click`, `fill`, `recording-start` / `recording-stop`) to inspect DOM elements live and generate exact TypeScript code without guessing locators.
   - **Pre-Delivery Verification Run (`npx playwright test`):** Run the authored reproduction spec via Playwright Test Runner (`npx playwright test tests/repro/...`). Fast (~1.5s), token-lean, validates that the reproduction script runs cleanly.
   - **Fallback (Playwright MCP Interactive Tools):** Activate Playwright MCP interactive tools (`browser_navigate`, `browser_snapshot`, `browser_click`) if running in environments without direct shell CLI access.
2. **Navigate & Await Settlement (`npx playwright cli open`):**
   - Open target page: `npx playwright cli open <url>`.
   - Await page ready state (`document.readyState === 'complete'`) and ensure loading spinners are settled.
3. **Inspect Accessibility Snapshot & Deterministic Ref IDs (`npx playwright cli snapshot`):**
   - Capture live DOM tree: `npx playwright cli snapshot`.
   - Extract real button roles, inputs, placeholders, and container refs (`e1`, `e2`, `e3`...).
4. **Execute Interaction & Auto-Capture TypeScript Code (`recording-start` / `recording-stop`):**
   - Start recording user interactions: `npx playwright cli recording-start`.
   - Faithfully execute suspected scenario: `npx playwright cli fill e1 "data"`, `npx playwright cli click e2`.
   - Stop recording: `npx playwright cli recording-stop` $\rightarrow$ CLI automatically prints equivalent Playwright TypeScript statements to terminal.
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
6. **Anti-False-Alarm & Valuable Guard Retention Protocol:**
   - If live interaction proves the app functions safely, displays a clear validation message, or does not crash:
     * **IMMEDIATELY ROLL BACK TO `<module>-gaps.md`:** Remove the suspected gap from the active defect list.
     * Reclassify as `Verified Security Guards (GUARD-xxx, PASS)`.
     * **Valuable Guard Migration:** If a reproduction spec proved the defensive validation holds, migrate it to `tests/guards/<module>-guard-<id>.spec.ts` with ID `GUARD-xxx` for permanent regression protection. If the script was defective or broken, delete it immediately.
     * **STOP:** Do NOT author or retain reproduction scripts for non-existent bugs in the active gap defect list.

---

### Phase 2: Annotated Visual Evidence (`evidence/` + `<module>-bug-report.md`) & Repro Spec
For every confirmed genuine gap (`GAP-xxx` $\rightarrow$ `BUG-01`, `BUG-02`...):
1. **Capture Annotated Step-by-Step Screenshots (`evidence/`):**
   - While reproducing via **Playwright CLI** or **Playwright MCP**, capture settled UI states at each key reproduction step (e.g., `evidence/bug-01-step1-input.png`, `evidence/bug-01-step2-error.png`) — **never capture loading spinners**.
   - **Mandatory Visual Annotation:** Before capturing each screenshot, use the reusable zero-dependency helper `templates/playwright-annotate-helper.js` (`captureAnnotatedScreenshot`, or `page.evaluate` / `browser_evaluate` fallback) to highlight the exact defective element with a high-contrast border (red `#dc2626` for primary defect / Step 1, amber-orange `#b45309` for follow-up state / Step 2) and a concise Vietnamese callout badge, then remove the overlay cleanly.
   - **Compile `<module>-bug-report.md`:** Embed the annotated step-by-step screenshots with clear captions (see `references/bug-report-template.md`), DevTools console/network logs, and AST root cause.
   - **Verify Image Integrity:** Run `python scripts/verify_and_embed_images.py <module>-bug-report.md` to confirm 100% of referenced images exist on disk and render cleanly.
2. **Create Isolated Spec File (`tests/repro/<module>-gap-<id>.spec.ts`):**
   - Self-contained, zero-dependency on external fixtures.
   - Explicit Setup, Reproduction Steps, and Assertion proving the bug.
3. **Strict Zero Hardcoded Timeout Standard (Zero Sleep Policy):**
   > [!WARNING]
   > **STRICT PROHIBITION: NEVER USE ARBITRARY SLEEPS OR `waitForTimeout()`.**
   > Hardcoded sleeps cause test flakiness and artificial slowdowns. Use web-first asynchronous assertions:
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

### Phase 3: Registration & Pre-Delivery Verification Run Gate (Zero `--debug`)
1. **Register Shortcut in `package.json` (under `scripts`):**
   - **STRICT PROHIBITION:** Do NOT use Playwright Inspector pause mode (`--debug`). Always use `--headed` for visual playback or default headless for fast CI verification.
   ```json
   "<module>:gap:<id>": "playwright test tests/repro/<module>-gap-<id>.spec.ts --project=chromium-desktop --headed"
   ```
2. **Mandatory Pre-Delivery Execution Gate:**
   - Execute test locally via CLI before handing over:
     `npx playwright test tests/repro/<module>-gap-<id>.spec.ts --project=chromium-desktop`
   - Auto-repair locator drift or syntax defects if any.
   - Verify exit code is 0 and assertions cleanly reproduce target gap behavior.

---

### Phase 4: Cross-Link Bugs & Embed Commands in `<module>-gaps.md`
Under each numbered gap item in `<module>-gaps.md` (`### 1. GAP-001`, `### 2. GAP-002`...):
- Cross-link the corresponding verified bug IDs (`BUG-01` → `BUG-xx`) in `<module>-bug-report.md` (where step-by-step annotated screenshots live).
- Embed the clean 1-click reproduction command (NO `--debug`):
```powershell
# Headed browser execution (Recommended for QA/Devs):
npx playwright test tests/repro/<module>-gap-<id>.spec.ts --project=chromium-desktop --headed

# Or via registered npm shortcut:
npm run <module>:gap:<id>
```

## 4. Expected Outputs
* Annotated step-by-step screenshots in `evidence/` and compiled `<module>-bug-report.md` (verified via `scripts/verify_and_embed_images.py`).
* Verified reproduction specs in `tests/repro/<module>-gap-<id>.spec.ts`.
* Registered `--headed` shortcut commands in `package.json` (never `--debug`).
* Pre-delivery execution logs proving clean reproduction.
* Updated `<module>-gaps.md` with Verified Security Guards (`GUARD-xxx`), confirmed `GAP-xxx` cross-linked to `BUG-xx` and 1-click `--headed` commands, and non-blocking industry advisories (`ADV-xxx`).
