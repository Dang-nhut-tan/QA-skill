---
name: init-project
description: Bootstraps a separated dual-root QA repo (--source, --dir, git init, AGENTS.md, PW-006) via qa-agent workspace init.
---

# Skill: Init Project (Separated Dual-Root QA Repository Setup)

## 1. Purpose & Activation
* **Purpose:** Bootstrap a standalone QA repository (`qa_root`) completely separated from the development repository (`source_root`), pre-configured with `git init`, `.gitignore`, `AGENTS.md`, and `qa-workspace.json` in **one command**.
* **Activate when:** The user asks to *"init project"*, *"init dự án"*, *"create a separate QA repo"*, *"separate test repo from dev repo"*, or set up a dual-root workspace.

## 2. Parameter Intake
Before running the command, determine 3 parameters (infer from context if already stated; only ask for missing items):
1. **Dev source repository path (`--source`):** Default to the currently open workspace if it is the Dev repo; otherwise ask for the absolute or relative path to the Dev repo.
2. **New QA repository path (`--dir`):** If unspecified, propose/default to `../<dev-repo-name>-qa`.
3. **Playwright comment policy (`--no-comments`):** Enable `--no-comments` (`PW-006`) if the user wants comments forbidden in `.spec.*`/`.page.*` files.

## 3. Single-Command Execution
Run via the global `qa-agent` CLI:

```powershell
qa-agent workspace init --source "<dev_repo>" --dir "<qa_repo>" --write-agents-md --git-init --no-comments
```
*(Omit `--no-comments` if Playwright comments remain allowed. Add `--force` only when the user explicitly agrees to overwrite an existing `qa-workspace.json`.)*

## 4. Safety Guardrails & Handoff
* **NEVER** create `.qa-state*.json`, `*-gaps.md`, `*-testcases.xlsx`, or `tests/` inside `<dev_repo>`.
* `.codegraph/` may **only** be indexed inside `<dev_repo>` and is automatically hidden via `<dev_repo>/.git/info/exclude` (never modifying the Dev `.gitignore`).
* After the command prints `Dual-Root Active: True`, instruct the user to:
  1. Open `<qa_repo>` in Google Antigravity to begin QA execution (`standard` / `quick` / `critical`).
  2. Attach a QA GitHub remote if needed: `git remote add origin <qa-github-url>` inside `<qa_repo>`.
