#!/usr/bin/env python3
"""
scripts/lint_test_code.py
Automated static linter enforcing Senior Dev testing and coding standards.
Part of the Enterprise QA Agent Quality Gate.

Supported Rules:
Group A — Playwright:
- PW-001 (ZERO_SLEEP_VIOLATION): Prohibits waitForTimeout, sleep [BLOCK]
- PW-002 (FLOATING_PROMISE_VIOLATION): Prohibits un-awaited async web-matchers & actions [BLOCK]
- PW-003 (TRACEABILITY_VIOLATION): Requires traceable TC/GAP/GUARD IDs in test titles [BLOCK]
- PW-004 (FOCUSED_TEST_VIOLATION): Prohibits test.only() and ungrounded test.skip() [BLOCK]
- PW-005 (LOCATOR_QUALITY_WARNING): Flags fragile locators (absolute XPath, deep DOM chains) [WARNING]
- PW-006 (NO_COMMENTS_VIOLATION): Prohibits JS/TS comments when enabled in qa-workspace.json [BLOCK]

Group B — Security:
- SEC-001 (HARDCODED_SECRET_VIOLATION): Flags raw credentials, tokens, keys [BLOCK]
- SEC-002 (UNMASKED_CREDENTIAL_LOG_VIOLATION): Flags logging raw credentials [BLOCK]

Group C — Python:
- PY-001 (SILENT_EXCEPTION_VIOLATION): Flags bare except and swallowed exceptions via AST [BLOCK]
- PY-002 (MUTABLE_DEFAULT_ARG_VIOLATION): Flags mutable default arguments ([], {}) via AST [BLOCK]
- PY-003 (UNSAFE_EVAL_VIOLATION): Flags eval() and exec() via AST [BLOCK]

Group D — Architecture:
- ARCH-001 (IMPORT_BOUNDARY_VIOLATION): Flags production scripts importing test suites [BLOCK]
- ARCH-002 (FRAMEWORK_UTILITY_REUSE_WARNING): Flags reinventing sleep loops or manual locks [WARNING]

Legacy / Senior Dev Standards:
- SELECTOR_SYNTAX_VIOLATION (C3)
- COLLISION_DATA_VIOLATION (C2)
- EXCESSIVE_CONCURRENCY_VIOLATION
- MISSING_ASSERTION_VIOLATION
"""

import sys
import re
import os
import ast
from pathlib import Path
from typing import List, Tuple, Optional, Dict, Any

try:
    from scripts.workspace_config import (
        NON_DISABLEABLE_RULES,
        find_js_ts_comment_lines,
        is_comment_checked_path,
        load_workspace_config,
    )
except ImportError:
    from workspace_config import (
        NON_DISABLEABLE_RULES,
        find_js_ts_comment_lines,
        is_comment_checked_path,
        load_workspace_config,
    )

class LintViolation(tuple):
    """
    Backwards-compatible tuple (line, rule_name, message) with rich metadata:
    - severity: "BLOCK" | "WARNING"
    - rule_id: e.g. "PW-001", "SEC-001", "PY-001"
    - remediation: guidance for AI auto-fix loop
    """
    def __new__(
        cls,
        line: int,
        rule_name: str,
        message: str,
        severity: str = "BLOCK",
        rule_id: str = "",
        remediation: str = ""
    ):
        instance = super().__new__(cls, (line, rule_name, message))
        instance.severity = severity
        instance.rule_id = rule_id
        instance.rule_name = rule_name
        instance.remediation = remediation
        return instance

    @property
    def line(self) -> int:
        return self[0]

    @property
    def rule(self) -> str:
        return self[1]

    @property
    def error_message(self) -> str:
        return self[2]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "line": self[0],
            "rule_name": self[1],
            "message": self[2],
            "severity": self.severity,
            "rule_id": self.rule_id,
            "remediation": self.remediation
        }


# Regex Patterns for Code Analysis
SLEEP_PATTERN = re.compile(
    r'\b(?:(?:page|frame|popup)\s*\.\s*waitForTimeout\s*\(|time\s*\.\s*sleep\s*\(|sleep\s*\(\s*\d+|new\s+Promise\s*\([^)]*setTimeout|waitForLoadState\s*\(\s*[\'"]networkidle[\'"])',
    re.IGNORECASE,
)
SECRET_PATTERN = re.compile(r'''\b(?:password|passwd|api_key|secret|token)\s*[:=]\s*['"][^'"]{4,}['"]''', re.IGNORECASE)
ENV_VAR_PATTERN = re.compile(r'\b(?:process\s*\.\s*env\s*|os\s*\.\s*environ\b|env\s*\[)')
TEST_ID_PATTERN = re.compile(r'\btest(?:\s*\.\s*describe)?\s*\(\s*[\'"`]((?:TC|GAP|GUARD)-[A-Z0-9_-]+)')
ASSERTION_PATTERN = re.compile(r'\b(?:expect(?:\s*\.\s*(?:soft|poll))?\s*\(|assert\s+)')

# Group A: Playwright Patterns
ASYNC_WEB_MATCHER_PATTERN = re.compile(
    r'\b(?:toBeVisible|toBeHidden|toBeEnabled|toBeDisabled|toBeChecked|toBeEditable|'
    r'toBeFocused|toBeEmpty|toHaveText|toContainText|toHaveAttribute|toHaveClass|'
    r'toHaveCount|toHaveCSS|toHaveId|toHaveJSProperty|toHaveValue|toHaveValues|'
    r'toHaveTitle|toHaveURL|toPass|toBeOK|toBeAttached|toHaveScreenshot)\s*\(',
    re.IGNORECASE
)
ASYNC_PAGE_ACTION_PATTERN = re.compile(
    r'(?:\b(?:page|request)\s*|\)\s*)\.\s*(?:goto|click|dblclick|fill|press|type|selectOption|check|uncheck|setInputFiles|waitForSelector|waitForURL|waitForLoadState)\s*\(',
    re.IGNORECASE
)
FORCE_CLICK_OR_WAIT_SELECTOR_PATTERN = re.compile(
    r'\{\s*force\s*:\s*true\s*\}|\bpage\s*\.\s*waitForSelector\s*\(',
    re.IGNORECASE,
)
FOCUSED_TEST_PATTERN = re.compile(
    r'\b(?:test|it|describe)\s*\.\s*only\s*\(',
    re.IGNORECASE
)
UNGROUNDED_SKIP_PATTERN = re.compile(
    r'\btest\s*\.\s*skip\s*\(\s*(?:\)|true\s*\)|false\s*\))',
    re.IGNORECASE
)
ABSOLUTE_XPATH_PATTERN = re.compile(
    r'''(?:\.locator|\.waitForSelector|\.\$)\s*\(\s*['"](?:\/html\/|\/\/html\/|\/body\/|\/\/body\/|xpath=\/(?:html|body))''',
    re.IGNORECASE
)
DEEP_DOM_PATTERN = re.compile(
    r'''(?:\.locator|\.waitForSelector)\s*\(\s*['"][^'"]*?(?:>\s*[\w-]+\s*){3,}['"]''',
    re.IGNORECASE
)
POSITIONAL_LOCATOR_PATTERN = re.compile(
    r'\.(?:first|last)\s*\(\s*\)|\.nth\s*\(\s*\d+\s*\)'
)

# Extended Verification Patterns (C2, C3, C5, Security, Concurrency)
BROKEN_ATTR_SELECTOR_PATTERN = re.compile(
    r'''(?:\.waitForSelector|\.locator|\.\$|\.\$\$)\s*\(\s*(?P<q>['"])(?:role|aria-[\w-]+|data-[\w-]+)\s*=\s*\\?['"]?[^'"\[\]()]+\\?['"]?\s*(?P=q)''',
    re.IGNORECASE
)
STATIC_WORKER_PATTERN = re.compile(
    r'\b(?:workerCode|employeeCode|userCode|userId|testUsername|testUser)\s*[:=]\s*[\'"][A-Z0-9_-]{4,}[\'"]',
    re.IGNORECASE
)
DYNAMIC_DATA_PATTERN = re.compile(
    r'\b(?:Date\.now|Math\.random|uuid|process\.env|Date\(|timestamp|workerIndex)\b',
    re.IGNORECASE
)
UNMASKED_LOG_PATTERN = re.compile(
    r'\b(?:console\s*\.\s*(?:log|info|error|warn)|print|logger\.\w+)\s*\([^)]*\b(?:authHeader|process\.env|os\.environ|TEST_TOKEN|secretKey|bearerToken)\b[^)]*\)',
    re.IGNORECASE
)
CONCURRENCY_BURST_PATTERN = re.compile(
    r'\bArray\s*\(\s*(?:[6-9]|\d{2,})\s*\)\s*\.\s*fill|\bPromise\.all\s*\(\s*\[(?:[^\]]*,){5,}',
    re.IGNORECASE
)

# Group D: Architecture Patterns
MANUAL_SLEEP_LOOP_PATTERN = re.compile(
    r'\bwhile\s+.*:\s*(?:.*\n)?.*time\s*\.\s*sleep\b',
    re.IGNORECASE
)


def lint_python_ast(content: str, file_path: Path) -> List[LintViolation]:
    """
    Performs high-precision AST static analysis on Python files.
    Enforces:
    - PY-001: No Silent Exception (bare except and swallowed exceptions)
    - PY-002: No Mutable Default Arguments ([], {}, set())
    - PY-003: Unsafe Dynamic Execution (eval, exec)
    - ARCH-001: Import Boundaries (scripts/ cannot import tests/)
    """
    violations: List[LintViolation] = []
    try:
        tree = ast.parse(content, filename=str(file_path))
    except SyntaxError as e:
        return [LintViolation(
            e.lineno or 1,
            "SYNTAX_ERROR",
            f"Python syntax error: {e.msg}",
            severity="BLOCK",
            rule_id="PY-000",
            remediation="Fix Python syntax error to enable static analysis."
        )]

    for node in ast.walk(tree):
        # PY-001: No Silent Exception
        if isinstance(node, ast.Try):
            for handler in node.handlers:
                # Bare except:
                if handler.type is None:
                    violations.append(LintViolation(
                        handler.lineno,
                        "SILENT_EXCEPTION_VIOLATION",
                        f"Bare 'except:' detected at line {handler.lineno}. It catches SystemExit/KeyboardInterrupt and hides critical failures.",
                        severity="BLOCK",
                        rule_id="PY-001",
                        remediation="Catch specific exceptions: 'except (KeyError, ValueError) as err:' and log/handle."
                    ))
                else:
                    # Swallowed exception with only pass or docstring
                    body = handler.body
                    is_swallowed = False
                    if len(body) == 1:
                        if isinstance(body[0], ast.Pass):
                            is_swallowed = True
                        elif isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
                            is_swallowed = True
                    if is_swallowed:
                        type_str = ast.unparse(handler.type) if hasattr(ast, "unparse") else "Exception"
                        violations.append(LintViolation(
                            handler.lineno,
                            "SILENT_EXCEPTION_VIOLATION",
                            f"Swallowed exception 'except {type_str}: pass' at line {handler.lineno}. Silent pass hides errors and causes false passes.",
                            severity="BLOCK",
                            rule_id="PY-001",
                            remediation="Log the exception with logger.error() or re-raise with 'raise' instead of silently ignoring."
                        ))

        # PY-002: No Mutable Default Arguments
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for default in node.args.defaults + node.args.kw_defaults:
                if default is not None and isinstance(default, (ast.List, ast.Dict, ast.Set)):
                    type_name = "list" if isinstance(default, ast.List) else ("dict" if isinstance(default, ast.Dict) else "set")
                    violations.append(LintViolation(
                        default.lineno,
                        "MUTABLE_DEFAULT_ARG_VIOLATION",
                        f"Mutable default argument '{type_name}' in function '{node.name}' at line {default.lineno}. Mutable defaults retain mutated state across invocations.",
                        severity="BLOCK",
                        rule_id="PY-002",
                        remediation="Use None as default value and initialize inside function: 'def fn(items=None): if items is None: items = []'."
                    ))

        # PY-003: Unsafe Dynamic Execution
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in ("eval", "exec"):
                violations.append(LintViolation(
                    node.lineno,
                    "UNSAFE_EVAL_VIOLATION",
                    f"Unsafe dynamic execution '{node.func.id}()' detected at line {node.lineno}. Dynamic code execution introduces severe security vulnerabilities.",
                    severity="BLOCK",
                    rule_id="PY-003",
                    remediation="Use ast.literal_eval() for safe data parsing or explicit mapping dictionaries instead of eval/exec."
                ))

        # ARCH-001: Import Boundaries (scripts/ cannot import tests/)
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            is_scripts_file = "scripts" in file_path.parts
            if is_scripts_file:
                imported_module = ""
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name == "tests" or alias.name.startswith("tests."):
                            imported_module = alias.name
                elif isinstance(node, ast.ImportFrom):
                    if node.module and (node.module == "tests" or node.module.startswith("tests.")):
                        imported_module = node.module
                if imported_module:
                    violations.append(LintViolation(
                        node.lineno,
                        "IMPORT_BOUNDARY_VIOLATION",
                        f"Architecture boundary violation at line {node.lineno}: Production script '{file_path.name}' imports from test suite '{imported_module}'.",
                        severity="BLOCK",
                        rule_id="ARCH-001",
                        remediation="Extract shared utilities into scripts/ or references/ instead of importing from tests/."
                    ))

    return violations


def _strip_line_comments(raw_line: str, in_block_comment: bool, is_python: bool = False) -> Tuple[str, bool]:
    """Strip unquoted comments (/* */, //, or Python #) while tracking multi-line block comments."""
    out: List[str] = []
    i = 0
    length = len(raw_line)
    in_quote: Optional[str] = None

    while i < length:
        if in_block_comment:
            end_idx = raw_line.find("*/", i)
            if end_idx == -1:
                return "".join(out), True
            in_block_comment = False
            i = end_idx + 2
            continue

        ch = raw_line[i]
        if in_quote is not None:
            out.append(ch)
            if ch == "\\" and i + 1 < length:
                out.append(raw_line[i + 1])
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
            i += 1
            continue

        if ch in ("'", '"', "`"):
            in_quote = ch
            out.append(ch)
            i += 1
            continue

        if is_python and ch == "#":
            break

        if not is_python and ch == "/" and i + 1 < length:
            nxt = raw_line[i + 1]
            if nxt == "*":
                in_block_comment = True
                i += 2
                continue
            if nxt == "/":
                break

        out.append(ch)
        i += 1

    return "".join(out), in_block_comment


def _count_net_braces(scan_line: str) -> int:
    """Count net { minus } outside string literals on a comment-stripped line."""
    delta = 0
    i = 0
    n = len(scan_line)
    in_quote: Optional[str] = None
    while i < n:
        ch = scan_line[i]
        if in_quote is not None:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
        elif ch in ("'", '"', "`"):
            in_quote = ch
        elif ch == "{":
            delta += 1
        elif ch == "}":
            delta -= 1
        i += 1
    return delta


def lint_file(file_path: Path, workspace_config: Optional[Dict[str, Any]] = None) -> List[LintViolation]:
    """
    Lints a single source or test file.
    Returns a list of LintViolation objects (backward-compatible with 3-tuples).
    """
    violations: List[LintViolation] = []
    try:
        content = file_path.read_text(encoding="utf-8", errors="ignore")
    except Exception as exc:
        return [LintViolation(
            0,
            "FILE_READ_ERROR",
            f"Cannot read file: {exc}",
            severity="BLOCK",
            rule_id="IO-001",
            remediation="Ensure file exists and has readable UTF-8 permissions."
        )]

    # If Python file, execute AST analysis first
    if file_path.suffix == ".py":
        violations.extend(lint_python_ast(content, file_path))

    lines = content.splitlines()
    has_test_block = False
    has_test_id = False
    untraced_test_lines: List[Tuple[int, str]] = []
    is_js_ts = file_path.suffix in [".js", ".mjs", ".ts", ".tsx"]
    is_python = file_path.suffix == ".py"

    cleaned_lines: List[str] = []
    in_block_comment = False
    for raw_line in lines:
        cleaned, in_block_comment = _strip_line_comments(raw_line, in_block_comment, is_python=is_python)
        cleaned_lines.append(cleaned)

    has_assertion = bool(ASSERTION_PATTERN.search("\n".join(cleaned_lines)))
    brace_depth = 0
    describe_id_stack: List[Tuple[int, bool]] = []

    for idx, scan_line in enumerate(cleaned_lines, start=1):
        stripped = scan_line.strip()
        if not stripped:
            continue

        # Rule PW-001: Zero Arbitrary Sleeps & Deprecated networkidle
        if SLEEP_PATTERN.search(scan_line):
            violations.append(LintViolation(
                idx,
                "ZERO_SLEEP_VIOLATION",
                f"Prohibited arbitrary sleep or deprecated networkidle detected: '{stripped}'. Use web-first assertions or waitForResponse instead.",
                severity="BLOCK",
                rule_id="PW-001",
                remediation="Replace arbitrary sleep / networkidle with 'await expect(locator).toBeVisible()' or 'await page.waitForResponse(...)'."
            ))

        # Rule SEC-001: Zero Hardcoded Secrets
        secret_match = SECRET_PATTERN.search(scan_line)
        if secret_match and not ENV_VAR_PATTERN.search(scan_line):
            val = secret_match.group(0)
            if not any(safe in val.lower() for safe in ["process.env", "dummy", "placeholder", "xxx", "redacted", "test_id"]):
                violations.append(LintViolation(
                    idx,
                    "HARDCODED_SECRET_VIOLATION",
                    f"Possible hardcoded secret: '{val}'. Read credentials from environment variables (process.env.TEST_PASSWORD).",
                    severity="BLOCK",
                    rule_id="SEC-001",
                    remediation="Read credentials from environment variables (e.g. process.env.TEST_PASSWORD or os.environ['TEST_PASSWORD'])."
                ))

        # Rule PW-002: Zero Floating Promises (JS/TS)
        if is_js_ts:
            # 1. Missing await before async assertions (including expect.soft / expect.poll and multiline expect)
            if re.search(r'\bexpect(?:\s*\.\s*(?:soft|poll))?\s*\(', scan_line):
                stmt_parts = [scan_line]
                if not scan_line.rstrip().endswith(";"):
                    for nxt_line in cleaned_lines[idx : min(len(cleaned_lines), idx + 3)]:
                        stmt_parts.append(nxt_line)
                        if ";" in nxt_line:
                            break
                window_stmt = " ".join(stmt_parts)
                if ASYNC_WEB_MATCHER_PATTERN.search(window_stmt) or "locator(" in window_stmt or "getBy" in window_stmt or "expect.poll" in window_stmt:
                    match = re.search(r'(?P<prefix>.*?)\bexpect(?:\s*\.\s*(?:soft|poll))?\s*\(', scan_line)
                    if match:
                        prefix = match.group("prefix").strip()
                        if not (prefix.endswith("await") or prefix.endswith("return") or prefix.startswith("return") or "await " in prefix):
                            violations.append(LintViolation(
                                idx,
                                "FLOATING_PROMISE_VIOLATION",
                                f"Missing 'await' before async assertion: '{stripped}'. Web-first assertions return promises and must be awaited to prevent silent false positives.",
                                severity="BLOCK",
                                rule_id="PW-002",
                                remediation="Add 'await' before expect: 'await expect(...)'."
                            ))
            # 2. Missing await before async Playwright page/locator actions
            elif ASYNC_PAGE_ACTION_PATTERN.search(scan_line):
                if not any(kw in scan_line for kw in ["await ", "return ", "Promise.all", "Promise.race", "void "]):
                    is_consumed_promise = False
                    if stripped.startswith(("const ", "let ", "var ")):
                        var_match = re.match(r"^(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=", stripped)
                        if var_match:
                            var_name = var_match.group(1)
                            tail_src = "\n".join(cleaned_lines[idx:])
                            consumed_re = re.compile(
                                rf"\bawait\s+{re.escape(var_name)}\b"
                                rf"|\bPromise\s*\.\s*(?:all|allSettled|race)\b[^;\n]*\b{re.escape(var_name)}\b"
                                rf"|\breturn\s+{re.escape(var_name)}\b"
                            )
                            is_consumed_promise = bool(consumed_re.search(tail_src))
                    if not is_consumed_promise:
                        violations.append(LintViolation(
                            idx,
                            "FLOATING_PROMISE_VIOLATION",
                            f"Missing 'await' before async Playwright operation: '{stripped}'. Un-awaited operations cause unhandled promise rejections.",
                            severity="BLOCK",
                            rule_id="PW-002",
                            remediation="Add 'await' before async Playwright method call: 'await page.click(...)' or 'await locator.click(...)'."
                        ))

            # Rule PW-005 extension: warn on { force: true } and deprecated page.waitForSelector
            if FORCE_CLICK_OR_WAIT_SELECTOR_PATTERN.search(scan_line):
                violations.append(LintViolation(
                    idx,
                    "FRAGILE_LOCATOR_WARNING",
                    f"Fragile or deprecated Playwright pattern detected: '{stripped}'. Avoid '{{ force: true }}' and deprecated 'page.waitForSelector()'.",
                    severity="WARNING",
                    rule_id="PW-005",
                    remediation="Use web-first assertions ('await expect(locator).toBeVisible()') and semantic locators without force."
                ))

        # Rule PW-004: No Focused Tests
        if is_js_ts:
            if FOCUSED_TEST_PATTERN.search(scan_line):
                violations.append(LintViolation(
                    idx,
                    "FOCUSED_TEST_VIOLATION",
                    f"Focused test detected: '{stripped}'. Prohibited to commit test.only() or describe.only().",
                    severity="BLOCK",
                    rule_id="PW-004",
                    remediation="Remove .only() focus before handover."
                ))
            elif UNGROUNDED_SKIP_PATTERN.search(scan_line):
                violations.append(LintViolation(
                    idx,
                    "FOCUSED_TEST_VIOLATION",
                    f"Ungrounded test.skip() without documented reason: '{stripped}'.",
                    severity="BLOCK",
                    rule_id="PW-004",
                    remediation="Supply documented reason parameter: test.skip(condition, 'Reason / Ticket ID')."
                ))

        # Rule PW-005: Locator Quality (WARNING)
        if is_js_ts:
            if ABSOLUTE_XPATH_PATTERN.search(scan_line):
                violations.append(LintViolation(
                    idx,
                    "LOCATOR_QUALITY_WARNING",
                    f"Fragile absolute XPath locator detected: '{stripped}'. Absolute paths break easily on DOM updates.",
                    severity="WARNING",
                    rule_id="PW-005",
                    remediation="Use user-facing locators: page.getByRole(), page.getByText(), page.getByLabel(), or data-testid."
                ))
            elif DEEP_DOM_PATTERN.search(scan_line):
                violations.append(LintViolation(
                    idx,
                    "LOCATOR_QUALITY_WARNING",
                    f"Fragile deep DOM structural selector detected: '{stripped}'.",
                    severity="WARNING",
                    rule_id="PW-005",
                    remediation="Use semantic user-facing locators or scoped data-testid."
                ))

        # Rule PW-007: Zero Positional Locators (.first(), .last(), .nth(N))
        if is_js_ts and POSITIONAL_LOCATOR_PATTERN.search(scan_line):
            violations.append(LintViolation(
                idx,
                "POSITIONAL_LOCATOR_VIOLATION",
                f"Positional locator (.first(), .last(), or .nth()) detected: '{stripped}'. Ordinal index selectors are brittle.",
                severity="BLOCK",
                rule_id="PW-007",
                remediation="Use container scoping (modal.getByRole(...), row.getByRole(...)) or .filter({ hasText: ... }) instead of positional selectors."
            ))

        # Rule 6 (C3): Broken Attribute Selector Syntax
        if BROKEN_ATTR_SELECTOR_PATTERN.search(scan_line):
            violations.append(LintViolation(
                idx,
                "SELECTOR_SYNTAX_VIOLATION",
                f"Attribute selector missing square brackets: '{stripped}'. Use '[role=\"...\"]' instead of raw 'attribute=value'.",
                severity="BLOCK",
                rule_id="C3-001",
                remediation="Wrap attribute selectors in square brackets: '[role=\"...\"]'."
            ))

        # Rule 7 (C2): Collision-Prone Static Identifiers
        if STATIC_WORKER_PATTERN.search(scan_line) and not DYNAMIC_DATA_PATTERN.search(scan_line):
            if not any(safe in scan_line.lower() for safe in ["process.env", "dummy", "placeholder", "mock", "test_id"]):
                violations.append(LintViolation(
                    idx,
                    "COLLISION_DATA_VIOLATION",
                    f"Hardcoded user/entity identifier detected: '{stripped}'. Use collision-resistant dynamic generation (e.g., 'user_' + Date.now()).",
                    severity="BLOCK",
                    rule_id="C2-001",
                    remediation="Use collision-resistant timestamps or random IDs: 'user_' + Date.now()."
                ))

        # Rule SEC-002: Unmasked Token or Credential Logging
        if UNMASKED_LOG_PATTERN.search(scan_line):
            violations.append(LintViolation(
                idx,
                "UNMASKED_CREDENTIAL_LOG_VIOLATION",
                f"Prohibited unmasked credential logging: '{stripped}'. Never print tokens, auth headers, or raw environment variables to console/logs.",
                severity="BLOCK",
                rule_id="SEC-002",
                remediation="Redact credentials before logging: '***REDACTED***'."
            ))

        # Rule 9: Excessive Concurrency Burst
        if CONCURRENCY_BURST_PATTERN.search(scan_line):
            violations.append(LintViolation(
                idx,
                "EXCESSIVE_CONCURRENCY_VIOLATION",
                f"Concurrency limit exceeded: '{stripped}'. Max allowed concurrent requests per batch is 5 to prevent DoS on target systems.",
                severity="BLOCK",
                rule_id="PERF-001",
                remediation="Limit concurrency burst batch size to <= 5 concurrent promises."
            ))

        # Check for test blocks and per-test IDs (JS/TS only; scope describe-level ID by brace depth)
        if is_js_ts:
            depth_before = brace_depth
            if re.search(r'\btest\s*\.\s*describe\s*\(', scan_line):
                describe_id_stack.append((depth_before, bool(TEST_ID_PATTERN.search(scan_line))))
            if re.search(r'(?<!\.)\btest\s*\(', scan_line):
                has_test_block = True
                has_describe_id = any(flag for _, flag in describe_id_stack)
                if TEST_ID_PATTERN.search(scan_line) or has_describe_id:
                    has_test_id = True
                else:
                    untraced_test_lines.append((idx, stripped))
            brace_depth = max(0, brace_depth + _count_net_braces(scan_line))
            while describe_id_stack and brace_depth <= describe_id_stack[-1][0]:
                describe_id_stack.pop()

    # Rule ARCH-002: Detect manual sleep polling loops in Python
    if is_python and MANUAL_SLEEP_LOOP_PATTERN.search(content):
        violations.append(LintViolation(
            1,
            "UTILITY_REUSE_WARNING",
            "Manual while-loop with blocking sleep detected. Prefer existing retry/polling utilities.",
            severity="WARNING",
            rule_id="ARCH-002",
            remediation="Use structured wait/polling utilities instead of manual while-loop polling."
        ))

    # Rule PW-003: Explicit ID Traceability (per test block)
    if has_test_block and (not has_test_id or untraced_test_lines):
        if untraced_test_lines:
            for t_line, t_src in untraced_test_lines:
                violations.append(LintViolation(
                    t_line,
                    "TRACEABILITY_VIOLATION",
                    f"Test block missing traceable ID (TC/GAP/GUARD): '{t_src}'.",
                    severity="BLOCK",
                    rule_id="PW-003",
                    remediation="Add traceable ID prefix in test or describe title: 'TC-MODULE-001: ...', 'GAP-001: ...', or 'GUARD-001: ...'."
                ))
        else:
            violations.append(LintViolation(
                1,
                "TRACEABILITY_VIOLATION",
                "Test cases must explicitly reference traceable Test Case, Gap, or Guard IDs in titles (e.g., test('TC-AUTH-001: ...') or test('GAP-xxx: ...') or test('GUARD-xxx: ...')).",
                severity="BLOCK",
                rule_id="PW-003",
                remediation="Add traceable ID prefix in test title: 'TC-MODULE-001: ...' or 'GAP-001: ...' or 'GUARD-001: ...'."
            ))

    # Rule 4: Assertion Presence
    if has_test_block and not has_assertion:
        violations.append(LintViolation(
            1,
            "MISSING_ASSERTION_VIOLATION",
            "Test script contains test blocks without assertions. Add web-first assertions (await expect(locator).toBeVisible()).",
            severity="BLOCK",
            rule_id="QA-006",
            remediation="Add explicit web-first assertions: await expect(locator).toBeVisible()."
        ))

    cfg = workspace_config
    if cfg is None:
        start_dir = file_path.parent if file_path.parent.exists() else Path.cwd()
        cfg = load_workspace_config(start_dir)
    qg = cfg.get("quality_gate", {}) if isinstance(cfg, dict) else {}

    if is_js_ts and qg.get("no_comments"):
        suffixes = tuple(str(s).lower() for s in qg.get("comment_check_suffixes", ()))
        if is_comment_checked_path(file_path, suffixes):
            allow_directives = bool(qg.get("allow_comment_directives", True))
            for comment_line, snippet in find_js_ts_comment_lines(content, allow_directives=allow_directives):
                violations.append(LintViolation(
                    comment_line,
                    "NO_COMMENTS_VIOLATION",
                    f"Comments are prohibited by qa-workspace.json (no_comments=true): '{snippet}'",
                    severity="BLOCK",
                    rule_id="PW-006",
                    remediation="Remove comments and express intent via descriptive names and await test.step(...).",
                ))

    disabled = {
        str(r).strip().upper()
        for r in qg.get("disabled_rules", [])
        if str(r).strip()
    } - set(NON_DISABLEABLE_RULES)
    if disabled:
        violations = [v for v in violations if getattr(v, "rule_id", "") not in disabled]

    return violations


def lint_path(target_path: Path, compact: bool = False) -> int:
    """
    Lints a file or directory of source/test files.
    Returns:
    - 0 if clean or only WARNINGs found.
    - 1 if one or more BLOCK violations found.
    """
    if target_path.is_file():
        files = [target_path]
    elif target_path.is_dir():
        files = [
            p for p in target_path.rglob("*")
            if p.suffix in [".js", ".mjs", ".ts", ".tsx", ".py"] and not any(
                (part.startswith(".") and not part.startswith(".env")) or part in ["node_modules", "__pycache__", ".git"]
                for part in p.relative_to(target_path).parts
            )
        ]
    else:
        print(f"[ERROR] Path does not exist: {target_path}")
        return 1

    total_block = 0
    total_warn = 0

    seen_remediations = set()
    for f in sorted(files):
        violations = lint_file(f)
        if violations:
            blocks = [v for v in violations if getattr(v, "severity", "BLOCK") == "BLOCK"]
            warns = [v for v in violations if getattr(v, "severity", "BLOCK") == "WARNING"]
            total_block += len(blocks)
            total_warn += len(warns)

            status_tag = "[FAIL]" if blocks else "[WARN]"
            if not compact:
                print(f"\n{status_tag} {f}:")
            for v in violations:
                sev = getattr(v, "severity", "BLOCK")
                rule_id = getattr(v, "rule_id", "")
                rule_tag = f"{rule_id} ({v[1]})" if rule_id else v[1]
                if compact:
                    print(f"  {f}:{v[0]} [{sev}] [{rule_id or v[1]}] {v[2]}")
                else:
                    print(f"  Line {v[0]} [{sev}] [{rule_tag}]: {v[2]}")
                remediation = getattr(v, "remediation", "")
                if remediation:
                    if compact:
                        rem_key = rule_id or v[1]
                        if rem_key not in seen_remediations:
                            seen_remediations.add(rem_key)
                            print(f"    --> Fix ({rem_key}): {remediation}")
                    else:
                        print(f"    --> Fix: {remediation}")

    if total_block == 0 and total_warn == 0:
        if compact:
            print(f"[PASS] Lint clean: 0 BLOCK, 0 WARN ({len(files)} file(s))")
        else:
            print(f"[PASS] All {len(files)} file(s) meet Senior Dev testing standards (0 sleeps, 0 hardcoded secrets, verified traceability, safe promises).")
        return 0
    elif total_block == 0:
        if compact:
            print(f"[PASS] Lint clean: 0 BLOCK, {total_warn} WARN ({len(files)} file(s))")
        else:
            print(f"\n[PASS WITH ADVISORIES] {len(files)} file(s) clean of BLOCK violations ({total_warn} WARNING(s)).")
        return 0
    else:
        if compact:
            print(f"[FAIL] Lint blocked: {total_block} BLOCK, {total_warn} WARN ({len(files)} file(s))")
        else:
            print(f"\n[TOTAL] Found {total_block} BLOCK violation(s) and {total_warn} WARNING(s) across {len(files)} file(s).")
        return 1


if __name__ == "__main__":
    raw_args = sys.argv[1:]
    compact_flag = "--compact" in raw_args or "-c" in raw_args
    pos_args = [a for a in raw_args if a not in ("--compact", "-c")]
    if len(pos_args) < 1:
        print("Usage: python lint_test_code.py <file_or_dir_to_lint> [--compact]")
        sys.exit(1)

    target = Path(pos_args[0])
    sys.exit(lint_path(target, compact=compact_flag))
