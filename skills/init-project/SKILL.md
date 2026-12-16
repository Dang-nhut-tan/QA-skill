---
name: init-project
description: Bootstraps a separated dual-root QA repo (--source, --dir, git init, AGENTS.md, PW-006, GitHub CI).
---

# Skill: Init Project (Separated Dual-Root QA Repository Setup)

## 1. Purpose & Activation
* **Purpose:** Bootstrap a standalone QA repository (`qa_root`) completely separated from the development repository (`source_root`), pre-configured with `git init`, `.gitignore`, `AGENTS.md`, `qa-workspace.json`, and optional `.github/workflows/playwright.yml` in **one command**.
* **Activate when:** The user asks to *"init project"*, *"init dự án"*, *"create a separate QA repo"*, *"separate test repo from dev repo"*, or set up a dual-root workspace.

## 2. Interactive Parameter Intake (`ask_question`)
* **Rule:** **NEVER** print plain-text numbered questions for the user to manually type out when `ask_question` is available. Infer any parameters already supplied by the user, check whether `<qa_repo>/.github/workflows/*.yml` or `*.yaml` already exists (if `<qa_repo>` exists), and collect **all remaining missing parameters in ONE single `ask_question` call** (localize questions/options to the user's chat language; put `(Recommended)` first; omit numbering and `'Other'` because the UI adds both automatically). Fall back to plain text ONLY if `ask_question` is unavailable.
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
* Once the user submits the `ask_question` selection, immediately execute Step 3 without asking for extra confirmation.

## 3. Single-Command Execution
Run via the global `qa-agent` CLI:

```powershell
qa-agent workspace init --source "<dev_repo>" --dir "<qa_repo>" --write-agents-md --git-init --no-comments --write-ci
```
*(Omit `--no-comments` if Playwright comments remain allowed. Omit `--write-ci` if the project does not use GitHub Actions or already has a workflow. Add `--force` only when the user explicitly agrees to overwrite an existing `qa-workspace.json` or CI workflow.)*

## 4. Safety Guardrails & Handoff
* **NEVER** create `.qa-state*.json`, `*-gaps.md`, `*-testcases.xlsx`, or `tests/` inside `<dev_repo>`.
* `.codegraph/` may **only** be indexed inside `<dev_repo>` and is automatically hidden via `<dev_repo>/.git/info/exclude` (never modifying the Dev `.gitignore`).
* After the command prints `Dual-Root Active: True`, instruct the user to:
  1. Open `<qa_repo>` in Google Antigravity to begin QA execution (`standard` / `quick` / `critical`).
  2. Attach a QA GitHub remote if needed: `git remote add origin <qa-github-url>` inside `<qa_repo>`.
