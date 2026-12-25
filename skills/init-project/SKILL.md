---
name: init-project
description: Bootstraps a separated dual-root QA repo (--source, --dir, git init, AGENTS.md, PW-006, CI, gitignored .env.local).
---

# Init Project (Dual-Root QA Repo Setup)

Bootstrap a standalone `qa_root` separated from read-only `source_root` in **one command**.

## 1. Interactive Intake (`ask_question`)
Collect all missing parameters in **ONE `ask_question` call** (localize to user's language, `(Recommended)` first, no numbering/`'Other'`; skip items already answered or existing CI/`.env.local`; plain text fallback only if unavailable):
1. **Dev repo (`--source`):** Detected workspace or ask.
2. **QA repo (`--dir`):** `(Recommended) <dev_parent>/<dev_name>-qa` | `<dev_parent>/qa-<dev_name>`.
3. **Comment policy (`--no-comments` / `PW-006`):** `(Recommended) Enable` | `Allow comments`.
4. **GitHub Actions CI (`--write-ci`):** `(Recommended) Generate .github/workflows/playwright.yml` | `Skip`.
5. **Credentials (`--write-env`):** `(Recommended) Create .env.example + gitignored .env.local (enter privately via set-env)` | `Ask local/staging URL + test account now` | `Skip`.

Execute immediately after user submits.

## 2. Single-Command Init
```powershell
qa-agent workspace init --source "<dev_repo>" --dir "<qa_repo>" --write-agents-md --git-init --no-comments --write-ci --write-env --install-playwright
```
* Omit flags the user declined; add `--force` only with consent. `--install-playwright` installs `@playwright/test`, `dotenv`, `typescript`, `@types/node` and generates `tsconfig.json` (`"types": ["node"]`).

## 3. Post-Init Credentials & Handoff
* **Option 1 (private):** Link `<qa_repo>/.env.local`; tell user to run `qa-agent workspace set-env --dir "<qa_repo>"` or edit directly before Step 3.
* **Option 2 (guided chat):** Warn: **local/test/staging accounts only**. Ask ONLY for `BASE_URL`/`STAGING_URL`, `TEST_USER`, `TEST_PASSWORD`; auto-detect `API_BASE_URL` and `AUTH_LOGIN_PATH` from `<dev_repo>`, then save safely (never echo password):
  ```powershell
  "<TEST_PASSWORD>" | qa-agent workspace set-env --dir "<qa_repo>" --base-url "<url>" --api-url "<auto_api>" --login-path "<auto_login_path>" --user "<user>" --password-stdin
  ```
* **Guardrails (auto-enforced by Hook/`SEC-003`):** `.env.local` & `playwright/.auth/` stay gitignored; never write QA files inside `<dev_repo>` (`.codegraph/` is excluded via `<dev_repo>/.git/info/exclude`). Open `<qa_repo>` to start QA (if `Playwright Local : missing`, run `qa-agent workspace install-playwright --dir "<qa_repo>"`).
