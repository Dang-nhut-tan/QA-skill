---
name: init-project
description: Bootstraps a separated dual-root QA repo (--source, --dir, git init, AGENTS.md, PW-006, CI, gitignored .env.local).
---

# Skill: Init Project (Separated Dual-Root QA Repository Setup)

## 1. Purpose & Activation
* **Purpose:** Bootstrap a standalone QA repository (`qa_root`) completely separated from the development repository (`source_root`), pre-configured with `git init`, `.gitignore`, `AGENTS.md`, `qa-workspace.json`, optional `.github/workflows/playwright.yml`, and gitignored `.env.local` + `.env.example` test credentials for Step 3 login & visual proof in **one command**.
* **Activate when:** The user asks to *"init project"*, *"init dự án"*, *"create a separate QA repo"*, *"separate test repo from dev repo"*, or set up a dual-root workspace.

## 2. Interactive Parameter Intake (`ask_question`)
* **Rule:** **NEVER** print plain-text numbered questions for the user to manually type out when `ask_question` is available. Infer any parameters already supplied by the user, check whether `<qa_repo>/.github/workflows/*.yml|*.yaml` and `<qa_repo>/.env.local` already exist (if `<qa_repo>` exists), and collect **all remaining missing parameters in ONE single `ask_question` call** (localize questions/options to the user's chat language; put `(Recommended)` first; omit numbering and `'Other'` because the UI adds both automatically). Fall back to plain text ONLY if `ask_question` is unavailable.
* **Questions to include (omit items already answered by the user):**
  1. **Dev source repository (`--source`):** Use the user-provided path or currently open Dev workspace if unambiguous; otherwise ask with concrete detected path options.
  2. **New QA repository path (`--dir`):** Compute concrete sibling paths from `--source`:
     * `(Recommended) <dev_parent>/<dev_name>-qa`
     * `<dev_parent>/qa-<dev_name>`
  3. **Playwright comment policy (`--no-comments` / `PW-006`):**
     * `(Recommended) Enable --no-comments (PW-006: forbid comments in .spec.* / .page.*)`
     * `Allow comments in Playwright files`
  4. **GitHub Actions CI (`--write-ci`):** *(Omit if `.github/workflows/*.yml|*.yaml` already exists in `<qa_repo>`)*
     * `(Recommended) Generate .github/workflows/playwright.yml (Quality Gate + Playwright + PR summary)`
     * `Skip GitHub Actions CI`
  5. **Test login credentials & target URL (`--write-env` — gitignored `.env.local`, NEVER pushed to GitHub):** *(Omit if `<qa_repo>/.env.local` is already configured)*
     * `(Recommended) Create .env.example + .env.local (auto-locked via .gitignore, .git/info/exclude & pre-commit SEC-003) — enter credentials privately right after init via qa-agent workspace set-env or direct edit`
     * `Create .env.local and ask me for local/staging URL + test account right now in this chat (NEVER use production/personal passwords)`
     * `Skip credential setup (app requires no login)`
* Once the user submits the `ask_question` selection, immediately execute Step 3 without asking for extra confirmation.

## 3. Single-Command Execution & Post-Init Credential Setup
Run via the global `qa-agent` CLI:

```powershell
qa-agent workspace init --source "<dev_repo>" --dir "<qa_repo>" --write-agents-md --git-init --no-comments --write-ci --write-env --install-playwright
```
*(Note: `--install-playwright` automatically installs `@playwright/test`, `dotenv`, `typescript`, `@types/node` and generates `tsconfig.json` with `"types": ["node"]` in `<qa_repo>` if missing. Omit `--no-comments` if Playwright comments remain allowed. Omit `--write-ci` if no CI workflow is wanted or one already exists. Omit `--write-env` if credential setup was skipped. Add `--force` only when the user explicitly agrees to overwrite existing files.)*

* **Post-Init Credential Handling (when `--write-env` was selected):**
  * **Option 1 (`(Recommended)` private entry):** Provide a clickable `file:///` link to `<qa_repo>/.env.local` and instruct the user to run `qa-agent workspace set-env --dir "<qa_repo>"` (hidden password prompt) or edit `.env.local` directly before Step 3 (`playwright-investigation`) so Playwright can log in and capture annotated screenshots.
  * **Option 2 (guided chat entry):** Explicitly warn the user to supply **ONLY local/test/staging** accounts (NEVER production or personal passwords). **ONLY ask the user for:** target URL (`BASE_URL` / `STAGING_URL`) and test credentials (`TEST_USER`, `TEST_PASSWORD`). **Auto-detect & fill `API_BASE_URL` and `AUTH_LOGIN_PATH` yourself** by inspecting `<dev_repo>` (`.env.example`, `vite.config.*`, `next.config.*`, router login route, backend port) — do NOT ask the user for those — then save everything safely via stdin:
    ```powershell
    "<TEST_PASSWORD>" | qa-agent workspace set-env --dir "<qa_repo>" --base-url "<url>" --api-url "<auto_api>" --login-path "<auto_login_path>" --user "<user>" --password-stdin
    ```
    **NEVER** echo the plaintext password back in chat and **NEVER** write credentials into `qa-workspace.json` or `.qa-state*.json`.

## 4. Safety Guardrails & Handoff
* **GitHub Leak Protection:** `.env.local`, `.env.*` (except `.env.example`), and `playwright/.auth/` are automatically locked out of Git via `.gitignore`, `.git/info/exclude`, and the `.git/hooks/pre-commit` (`SEC-003`) hook so credentials are never pushed to GitHub.
* **NEVER** create `.qa-state*.json`, `*-gaps.md`, `*-testcases.xlsx`, or `tests/` inside `<dev_repo>`.
* `.codegraph/` may **only** be indexed inside `<dev_repo>` and is automatically hidden via `<dev_repo>/.git/info/exclude` (never modifying the Dev `.gitignore`).
* After the command prints `Dual-Root Active: True`:
  1. Open `<qa_repo>` in Google Antigravity to begin QA execution (`standard` / `quick` / `critical`).
  2. If `Playwright Local : missing` is printed, run `qa-agent workspace install-playwright --dir "<qa_repo>"` (or `npm init -y && npm i -D @playwright/test dotenv typescript @types/node && npx playwright install chromium`) so Step 3 screenshots and TypeScript types (`process.env`) work immediately.
  3. Attach a QA GitHub remote if needed: `git remote add origin <qa-github-url>` inside `<qa_repo>`.
