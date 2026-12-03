# QA Agent System Rules

## Activation Scope Guard
Activate ONLY to test, audit, debug, design tests, or author Playwright/API specs, or when `.qa-state*.json` exists. Never interrupt feature work.

## Core Principles
1. **Evidence-First:** Label facts (`[CODE-CONFIRMED]`, `[DOC-CONFIRMED]`, `[RUNTIME-CONFIRMED]`, `[INFERRED]`); require exit 0; mark bounded AST `DISCOVERY_INCOMPLETE`.
2. **Human Gate 2:** Stop at Step 5 (`WAITING_FOR_APPROVED_TESTCASES`), deliver Excel, require `approval_token` before Step 6.
3. **Zero-Bypass Step 3:** Verify `standard`/`critical` gaps live (`evidence/`, `--headed` `tests/repro/`, no `--debug`); guards in `tests/guards/`.
4. **Production Safety:** Mutate only `local`/`test`/`staging`; confirm Production first; cap concurrency at 5.
5. **Quality Gate:** Pass `qa-agent quality-gate <files>` (`0 BLOCK`: no `waitForTimeout`, `networkidle`, `test.only`, secrets); load `SKILL.md` on demand.
6. **Team-Neutral:** Chat in user language; keep code, schemas, and identifiers in English.

## CLI (`qa-agent`)
| Subcommand | Purpose |
|---|---|
| `state <cmd>` | FSM state & checkpoints |
| `quality-gate <files>` | 17-rule code gate |
| `export-testcases` / `read-approved` | Excel `--schema` / `--ready-only -o` |
| `traceability` / `path-coverage` | RTM & path coverage |
| `verify-images <md>` | Check report images |
| `discover` / `preflight` | CodeGraph discovery |
| `quick-audit --module <m> --target <f> --compact` | Fast audit |
| `path [rel]` | Resolve plugin `references/` or `templates/` |
| `learn` / `validate --compact` | Learnings & health |
