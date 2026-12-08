# AI Coding Quality Gate — 18 Rules Reference

Enforced by `qa-agent quality-gate <files>` (`scripts/quality_gate.py`) across 5 groups.

## Group A: Playwright Testing Standards (`PW-001` to `PW-006`)
| Rule | Level | Violation Trigger | Remediation |
| :--- | :---: | :--- | :--- |
| **PW-001** `ZERO_SLEEP_VIOLATION` | BLOCK | `waitForTimeout()`, `time.sleep()`, `setTimeout()`, `waitForLoadState('networkidle')` | Use web-first assertions (`await expect(loc).toBeVisible()`) or `expect.poll()`. |
| **PW-002** `FLOATING_PROMISE_VIOLATION` | BLOCK | Un-awaited async Playwright actions/assertions (`click`, `fill`, `goto`, `toBeVisible`) | Prefix all async actions and `expect(...)` checks with `await`. |
| **PW-003** `TRACEABILITY_VIOLATION` | BLOCK | Test title missing `TC-xxx`, `GAP-xxx`, or `GUARD-xxx` | Prefix `test('TC-MOD-001: ...')`. |
| **PW-004** `FOCUSED_TEST_VIOLATION` | BLOCK | `test.only()`, `it.only()`, or ungrounded `test.skip()` | Remove `.only` / ungrounded `.skip`. |
| **PW-005** `LOCATOR_QUALITY_WARNING` | WARN | Absolute XPath (`//html/...`), deep DOM index chains, ungrounded `.nth()` | Use semantic locators (`getByRole`, `getByLabel`, `getByText`, `getByTestId`). |
| **PW-006** `NO_COMMENTS_VIOLATION` | BLOCK* | `//` or `/* */` comments outside string/template/regex literals (*opt-in via `qa-workspace.json` `quality_gate.no_comments: true`; directives allowed by default) | Express intent via descriptive identifiers and `await test.step('...', async () => {})`. |

## Group B: Security & Credential Protection (`SEC-001`, `SEC-002` — Non-Disableable)
| Rule | Level | Violation Trigger | Remediation |
| :--- | :---: | :--- | :--- |
| **SEC-001** `HARDCODED_SECRET_VIOLATION` | BLOCK | Hardcoded secrets/keys/passwords (`sk_live_`, `ghp_`, `password = "..."`) | Load from `process.env.*` / `.env.local`. |
| **SEC-002** `UNMASKED_CREDENTIAL_LOG_VIOLATION` | BLOCK | Logging raw tokens, passwords, or `Authorization` headers | Mask with `***REDACTED***`. |

## Group C: Python Engineering Quality (`PY-001` to `PY-003`)
| Rule | Level | Violation Trigger (AST) | Remediation |
| :--- | :---: | :--- | :--- |
| **PY-001** `SILENT_EXCEPTION_VIOLATION` | BLOCK | Bare `except:` or empty `except ...: pass`/`...` | Catch specific exceptions and log or re-raise. |
| **PY-002** `MUTABLE_DEFAULT_ARG_VIOLATION` | BLOCK | Mutable defaults (`def fn(x=[], y={}):`) | Default to `None` and initialize inside body. |
| **PY-003** `UNSAFE_EVAL_VIOLATION` | BLOCK | `eval()` or `exec()` (non-disableable) | Use `ast.literal_eval()` or static dispatch tables. |

## Group D: Architectural Boundaries (`ARCH-001`, `ARCH-002`)
| Rule | Level | Violation Trigger | Remediation |
| :--- | :---: | :--- | :--- |
| **ARCH-001** `IMPORT_BOUNDARY_VIOLATION` | BLOCK | `scripts/` importing from `tests/` | Keep production scripts decoupled; move shared helpers to `scripts/`. |
| **ARCH-002** `FRAMEWORK_UTILITY_REUSE_WARNING` | WARN | Ad-hoc polling/sleep loops or naive file locks | Reuse `expect.poll()` or `WorkflowStateManager`/`StateFileLock`. |

## Group E: QA Workflow Contracts (`QA-001` to `QA-005`)
| Rule | Level | Violation Trigger | Remediation |
| :--- | :---: | :--- | :--- |
| **QA-001** `NO_FALSE_PASS_VIOLATION` | BLOCK | `COMPLETED` marked with failing tests or missing artifacts | Advance only after exit `0` + verified evidence on disk. |
| **QA-002** `UNVERIFIED_BUG_VIOLATION` | BLOCK | Gap marked `CONFIRMED` without annotated `evidence/` screenshots or live API proof in `<module>-gaps.md` | Attach empirical Step 3 proof before confirming. |
| **QA-003** `UNVERIFIED_GUARD_VIOLATION` | BLOCK | Guard marked active without defensive execution proof | Record observed AST + live UI/API guard proof. |
| **QA-004** `APPROVAL_GATE_VIOLATION` | BLOCK | Entering `AUTOMATION_IMPLEMENTATION` without valid human approval + SHA-256 match | Complete Human Gate 2 (`qa-agent state approve`). |
| **QA-005** `PRODUCTION_SAFETY_VIOLATION` | BLOCK | Mutating requests (`POST`/`PUT`/`DELETE`) against production or concurrency > 5 | Allowlist `local`/`test`/`staging` only; cap concurrency ≤ 5. |
