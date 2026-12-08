# QA Agent System Rules

## Activation Scope Guard
Activate ONLY for QA testing, auditing, test design, Playwright/API specs, or `.qa-state*.json`. Never interrupt feature work.

## Core Principles
1. **Evidence-First:** Label facts (`[CODE-CONFIRMED]`, `[DOC-CONFIRMED]`, `[RUNTIME-CONFIRMED]`, `[INFERRED]`); exit 0; mark bounded AST `DISCOVERY_INCOMPLETE`.
2. **Human Gate 2:** Stop at Step 5 (`WAITING_FOR_APPROVED_TESTCASES`), deliver Excel, require `approval_token` before Step 6.
3. **Zero-Bypass Step 3:** Verify `standard`/`critical` gaps live; embed 2–3 red-annotated `evidence/` screenshots + runtime proof in `<module>-gaps.md` (no `tests/repro/`, `--headed`/`--debug`, or `bug-report.md`).
4. **Production Safety:** Mutate only `local`/`test`/`staging`; confirm Production; concurrency ≤ 5.
5. **Quality Gate:** Pass `qa-agent quality-gate <files>` (18-rule gate, `0 BLOCK`: no `waitForTimeout`, `networkidle`, `test.only`, secrets, opt-in `PW-006`); load `SKILL.md` on demand.
6. **Language:** Chat & Excel content in Vietnamese; code/headers/IDs in English.

## CLI (`qa-agent`)
`state` | `quality-gate` | `export-testcases` (`--schema`) | `read-approved` (`--ready-only -o`) | `traceability` | `path-coverage` | `verify-images` | `discover` | `preflight` | `quick-audit --module <m> --target <f> --compact` | `path [rel]` | `learn` | `validate --compact` | `workspace` (`init`/`show`) | `eval`
