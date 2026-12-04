# AI Coding Quality Gate — Complete Rules Reference

Comprehensive specification of the 17 static and runtime quality rules enforced by `scripts/quality_gate.py` across 5 architectural groups.

---

## Group A: Playwright Testing Standards (PW-001 to PW-005)

### PW-001: ZERO_SLEEP_VIOLATION (BLOCK)
- **Scope:** Playwright & test specs (`.js`, `.ts`, `.py`).
- **Violation Trigger:** Presence of arbitrary sleep routines: `page.waitForTimeout()`, `time.sleep()`, `setTimeout()`.
- **Rationale:** Hardcoded sleeps introduce non-deterministic race conditions and test slowdowns.
- **Remediation:** Use web-first assertions (`await expect(locator).toBeVisible()`) or auto-polling (`expect.poll`).
- **Code Pattern:**
  ```javascript
  // ❌ VIOLATION:
  await page.waitForTimeout(3000);
  // ✅ REMEDIATION:
  await expect(page.getByRole('button', { name: 'Submit' })).toBeEnabled();
  ```

### PW-002: FLOATING_PROMISE_VIOLATION (BLOCK)
- **Scope:** Playwright specs (`.js`, `.ts`).
- **Violation Trigger:** Un-awaited asynchronous Playwright expectations or actions (`click`, `fill`, `goto`, `toBeVisible`).
- **Rationale:** Floating promises fail silently or finish after the test closes, producing false positives.
- **Remediation:** Prefix all asynchronous expectations and actions with `await`.
- **Code Pattern:**
  ```javascript
  // ❌ VIOLATION:
  expect(page.locator('.alert-success')).toBeVisible();
  // ✅ REMEDIATION:
  await expect(page.locator('.alert-success')).toBeVisible();
  ```

### PW-003: TRACEABILITY_VIOLATION (BLOCK)
- **Scope:** All test specs.
- **Violation Trigger:** Test titles missing an approved traceable reference: `TC-xxx`, `GAP-xxx`, or `GUARD-xxx`.
- **Rationale:** Tests without traceable IDs decouple execution evidence from business requirements and gap analysis.
- **Remediation:** Embed valid ID in the `test(...)` or `describe(...)` description.
- **Code Pattern:**
  ```javascript
  // ❌ VIOLATION:
  test('User authentication flow', async ({ page }) => { ... });
  // ✅ REMEDIATION:
  test('TC-AUTH-001: User authentication flow', async ({ page }) => { ... });
  ```

### PW-004: FOCUSED_TEST_VIOLATION (BLOCK)
- **Scope:** Playwright specs (`.js`, `.ts`).
- **Violation Trigger:** `test.only()`, `it.only()`, or ungrounded `test.skip()`.
- **Rationale:** Focused tests accidentally disable the rest of the regression suite in CI.
- **Remediation:** Remove `.only` focus blocks before committing or handing over.

### PW-005: LOCATOR_QUALITY_WARNING (WARNING)
- **Scope:** Playwright specs (`.js`, `.ts`).
- **Violation Trigger:** Brittle locators: absolute XPath (`//html/...`), deep DOM index chains, or ungrounded `.nth()`.
- **Rationale:** DOM refactors break absolute XPaths without semantic meaning.
- **Remediation:** Prefer semantic user-facing locators (`getByRole`, `getByText`, `getByLabel`, `getByTestId`).

---

## Group B: Security & Credential Protection (SEC-001, SEC-002)

### SEC-001: HARDCODED_SECRET_VIOLATION (BLOCK)
- **Scope:** All code and test files (`.js`, `.ts`, `.py`).
- **Violation Trigger:** Hardcoded passwords, API tokens, secret keys (`sk_live_...`, `ghp_...`, `password = "..."`).
- **Rationale:** Leaked secrets in git history create severe security vulnerabilities.
- **Remediation:** Load credentials exclusively from environment variables (`process.env.TEST_PASSWORD`).

### SEC-002: UNMASKED_CREDENTIAL_LOG_VIOLATION (BLOCK)
- **Scope:** All code (`.js`, `.ts`, `.py`).
- **Violation Trigger:** Printing or logging unmasked tokens, passwords, or Authorization headers to stdout or logs.
- **Rationale:** Terminal captures and CI artifacts expose sensitive session data.
- **Remediation:** Mask sensitive credentials with `***REDACTED***` or `Bearer [REDACTED]`.

---

## Group C: Python Engineering Quality (PY-001 to PY-003)

### PY-001: SILENT_EXCEPTION_VIOLATION (BLOCK)
- **Scope:** Python files (`.py`).
- **Violation Trigger (AST Level):** Bare `except:` clauses or empty handlers with `pass` / ellipsis (`except Exception: pass`).
- **Rationale:** Swallowing exceptions blindly conceals bugs, data corruption, and operational errors.
- **Remediation:** Catch specific exception classes, log diagnostic context with logger, or re-raise.
- **Code Pattern:**
  ```python
  # ❌ VIOLATION:
  try:
      process_order()
  except:
      pass

  # ✅ REMEDIATION:
  try:
      process_order()
  except (ValueError, KeyError) as exc:
      logger.warning("Order processing invalid: %s", exc)
      raise
  ```

### PY-002: MUTABLE_DEFAULT_ARG_VIOLATION (BLOCK)
- **Scope:** Python files (`.py`).
- **Violation Trigger (AST Level):** Mutable default parameters in function definitions (`def fn(data=[], opts={}):`).
- **Rationale:** Mutable defaults are shared across all calls, causing state pollution and hard-to-reproduce bugs.
- **Remediation:** Default to `None` and initialize inside the function body.
- **Code Pattern:**
  ```python
  # ❌ VIOLATION:
  def calculate_metrics(items=[], cache={}):
      ...

  # ✅ REMEDIATION:
  def calculate_metrics(items=None, cache=None):
      if items is None:
          items = []
      if cache is None:
          cache = {}
  ```

### PY-003: UNSAFE_EVAL_VIOLATION (BLOCK)
- **Scope:** Python files (`.py`).
- **Violation Trigger (AST Level):** Usage of `eval()` or `exec()`.
- **Rationale:** Dynamic code execution introduces Remote Code Execution (RCE) and code injection vulnerabilities.
- **Remediation:** Use `ast.literal_eval()` for literal parsing or static dictionary dispatch tables.

---

## Group D: Architectural Boundaries (ARCH-001, ARCH-002)

### ARCH-001: IMPORT_BOUNDARY_VIOLATION (BLOCK)
- **Scope:** Production and library scripts (`scripts/`).
- **Violation Trigger:** `scripts/` importing test code or test fixtures from `tests/`.
- **Rationale:** Core system utilities must remain strictly decoupled from test suites to run portably in production.
- **Remediation:** Move shared helpers into `scripts/` or decouple dependencies.

### ARCH-002: FRAMEWORK_UTILITY_REUSE_WARNING (WARNING)
- **Scope:** All code.
- **Violation Trigger:** Re-implementing ad-hoc polling loops, manual sleep wait loops, or naive file lock routines.
- **Rationale:** Duplicating synchronization logic leads to deadlocks and race conditions.
- **Remediation:** Reuse verified shared utilities: `expect.poll()` in Playwright or `WorkflowStateManager` / `StateFileLock`.

---

## Group E: QA Workflow Contracts (QA-001 to QA-005)

### QA-001: NO_FALSE_PASS_VIOLATION (BLOCK)
- **Scope:** Workflow state files (`.qa-state.json`) and final execution reports.
- **Violation Trigger:** State marked `COMPLETED` when test execution failed or required execution artifacts are missing.
- **Rationale:** Fabricating test completion undermines the integrity of the QA delivery gate.
- **Remediation:** Only advance to `COMPLETED` when test runs exit with code 0 and evidence files exist on disk.

### QA-002: UNVERIFIED_BUG_VIOLATION (BLOCK)
- **Scope:** Workflow state and gap catalogues (`<module>-gaps.md`).
- **Violation Trigger:** Suspected gaps marked `CONFIRMED` without verified annotated `evidence/` screenshots or documented live runtime/API execution proof in `<module>-gaps.md`.
- **Rationale:** Speculative bug claims waste developer effort. Every defect must be grounded in empirical evidence.

### QA-003: UNVERIFIED_GUARD_VIOLATION (BLOCK)
- **Scope:** Workflow state and guard catalogs.
- **Violation Trigger:** Registering a guard in `tests/guards/` without verified defensive execution proof.
- **Rationale:** Unverified guards create false regression confidence.

### QA-004: APPROVAL_GATE_VIOLATION (BLOCK)
- **Scope:** State transitions and runtime commands.
- **Violation Trigger:** Transitioning to `AUTOMATION_IMPLEMENTATION` without valid human approval and matching SHA-256 hash.
- **Rationale:** Prevents AI agents from self-approving test plans without human oversight.

### QA-005: PRODUCTION_SAFETY_VIOLATION (BLOCK)
- **Scope:** Test execution on live environments.
- **Violation Trigger:** Executing state-mutating requests (`POST`, `PUT`, `DELETE`) against production domains.
- **Rationale:** Prevents catastrophic data destruction or accidental load spikes on live user environments.
- **Remediation:** Allowlist testing on `local`, `test`, and `staging` tiers only; cap concurrency at $\le 5$ requests.
