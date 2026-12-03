#!/usr/bin/env python3
"""
scripts/antigravity_hook.py
Fail-open Google Antigravity lifecycle hook handler (`SessionStart` and `PreToolUse`).
Reuses WorkflowStateManager resumption cards and lint_test_code Quality Gate patterns.
"""

import sys
import re
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
for _path_root in (str(PLUGIN_ROOT), str(PLUGIN_ROOT / "scripts")):
    if _path_root not in sys.path:
        sys.path.insert(0, _path_root)

from scripts.state_manager import WorkflowStateManager
from scripts.lint_test_code import (
    SLEEP_PATTERN,
    SECRET_PATTERN,
    ENV_VAR_PATTERN,
    FOCUSED_TEST_PATTERN,
    ASYNC_WEB_MATCHER_PATTERN,
    ASYNC_PAGE_ACTION_PATTERN,
)

logger = logging.getLogger(__name__)

_TEST_FILE_SUFFIXES = (".spec.ts", ".spec.js", ".test.ts", ".test.js", ".page.ts", ".page.js")
_TEST_DIR_MARKERS = ("/tests/repro/", "/tests/guards/", "/tests/pages/", "/tests/fixtures/")
_EXPECT_CALL_PATTERN = re.compile(r"\bexpect(?:\s*\.\s*(?:soft|poll))?\s*\(")
_EXPECT_PREFIX_PATTERN = re.compile(r"(?P<prefix>.*?)\bexpect(?:\s*\.\s*(?:soft|poll))?\s*\(")


def is_qa_test_file(file_path: str) -> bool:
    """Return True only when file_path targets a JS/TS test file or repro/guard/page/fixture artifact."""
    if not file_path:
        return False
    norm = file_path.replace("\\", "/").strip().lower()
    if norm.endswith(_TEST_FILE_SUFFIXES):
        return True
    marker_norm = norm if norm.startswith("/") else f"/{norm}"
    return any(marker in marker_norm for marker in _TEST_DIR_MARKERS)


def _discover_active_cards(workspace_dirs: List[Path]) -> List[str]:
    """Collect 7-line Atomic Resumption Cards for non-completed QA workflows in candidate workspaces."""
    cards: List[str] = []
    seen_files = set()

    for ws in workspace_dirs:
        if not ws.exists() or not ws.is_dir():
            continue
        candidates = sorted(
            [ws / ".qa-state.json", *ws.glob(".qa-state-*.json")],
            key=lambda p: p.name,
        )
        for sf in candidates:
            if not sf.exists() or not sf.is_file() or sf.name.endswith(".bak"):
                continue
            resolved_sf = sf.resolve()
            if resolved_sf in seen_files:
                continue
            seen_files.add(resolved_sf)

            try:
                data = json.loads(sf.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                logger.debug("Skipping unreadable state file %s: %s", sf, exc)
                continue

            if not isinstance(data, dict):
                continue
            current_state = str(data.get("current_state") or "")
            if not current_state or current_state == "COMPLETED":
                continue

            module_name = None if sf.name == ".qa-state.json" else data.get("module_name")
            try:
                mgr = WorkflowStateManager(str(ws), module_name=module_name)
                mgr.state_file = sf
                cards.append(mgr.generate_resumption_card())
            except (OSError, ValueError) as exc:
                logger.debug("Failed to generate resumption card for %s: %s", sf, exc)
                continue

    return cards


def handle_session_start(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Inject active QA workflow resumption card(s) once at session startup."""
    raw_paths: List[str] = []
    ws_paths = payload.get("workspacePaths")
    if isinstance(ws_paths, list):
        raw_paths.extend(p for p in ws_paths if isinstance(p, str) and p.strip())
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd.strip():
        raw_paths.append(cwd)

    unique_dirs: List[Path] = []
    seen_dirs = set()
    for p_str in raw_paths:
        try:
            resolved = Path(p_str).resolve()
        except OSError:
            continue
        if resolved not in seen_dirs:
            seen_dirs.add(resolved)
            unique_dirs.append(resolved)

    cards = _discover_active_cards(unique_dirs)
    if not cards:
        return {}

    msg = (
        "[QA Agent System — Active Checkpoint Detected]\n"
        + "\n\n".join(cards)
        + "\nRun `qa-agent state validate` to verify and resume."
    )
    return {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": msg,
                }
            }
        ]
    }


def _strip_comments_for_line(raw_line: str, in_block_comment: bool) -> Tuple[str, bool]:
    """Strip block comments (/* ... */) across lines and unquoted line comments (// ...) from one line."""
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

        if ch == "/" and i + 1 < length:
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


def _scan_snippet_violations(content: str) -> List[str]:
    """Run fast, context-safe Quality Gate rules applicable to both full writes and partial edits."""
    reasons: List[str] = []
    in_block_comment = False
    for idx, raw_line in enumerate(content.splitlines(), start=1):
        scan_line, in_block_comment = _strip_comments_for_line(raw_line, in_block_comment)
        stripped = scan_line.strip()
        if not stripped or stripped.startswith(("//", "/*", "*")):
            continue
        if SLEEP_PATTERN.search(scan_line):
            reasons.append(f"Line {idx} [PW-001]: Arbitrary sleep or deprecated wait-for-networkidle is prohibited")
        if _EXPECT_CALL_PATTERN.search(scan_line):
            if (
                ASYNC_WEB_MATCHER_PATTERN.search(scan_line)
                or "locator(" in scan_line
                or "getBy" in scan_line
                or "expect.poll" in scan_line
            ):
                match = _EXPECT_PREFIX_PATTERN.search(scan_line)
                if match:
                    prefix = match.group("prefix").strip()
                    if not (
                        prefix.endswith("await")
                        or prefix.endswith("return")
                        or prefix.startswith("return")
                        or "await " in prefix
                    ):
                        reasons.append(
                            f"Line {idx} [PW-002]: Missing 'await' before async Playwright assertion"
                        )
        elif ASYNC_PAGE_ACTION_PATTERN.search(scan_line):
            if not any(kw in scan_line for kw in ["await ", "return ", "Promise.all", "Promise.race", "void "]):
                if not (stripped.startswith("const ") or stripped.startswith("let ") or stripped.startswith("var ")):
                    reasons.append(
                        f"Line {idx} [PW-002]: Missing 'await' before async Playwright operation"
                    )
        if FOCUSED_TEST_PATTERN.search(scan_line):
            reasons.append(f"Line {idx} [PW-004]: Focused test (.only) is prohibited")
        if SECRET_PATTERN.search(scan_line) and not ENV_VAR_PATTERN.search(scan_line):
            reasons.append(f"Line {idx} [SEC-001]: Hardcoded secret or token literal detected")
        if len(reasons) >= 5:
            break
    return reasons


def handle_pre_tool_guard(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Block test-quality or secret violations before write_file / edit_file writes a test file."""
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return {"decision": "allow"}
    args = tool_call.get("args")
    if not isinstance(args, dict):
        return {"decision": "allow"}

    target_path = str(args.get("Path") or args.get("path") or args.get("TargetFile") or "")
    if not is_qa_test_file(target_path):
        return {"decision": "allow"}

    content = str(args.get("Content") or args.get("Replacement") or args.get("CodeContent") or "")
    if not content.strip():
        return {"decision": "allow"}

    reasons = _scan_snippet_violations(content)
    if reasons:
        return {
            "decision": "deny",
            "reason": "[QA Quality Gate PreToolUse BLOCK] " + "; ".join(reasons) + ". Fix the violation and retry.",
        }
    return {"decision": "allow"}


def main(argv: Optional[List[str]] = None) -> int:
    """Read Antigravity hook payload from stdin and print JSON result (fail-open on errors)."""
    args = list(sys.argv[1:] if argv is None else argv)
    mode = (args[0] if args else "session-start").strip().lower()
    fallback: Dict[str, Any] = {} if mode == "session-start" else {"decision": "allow"}
    fallback_json = "{}" if mode == "session-start" else '{"decision": "allow"}'

    try:
        raw_stdin = sys.stdin.read()
        payload = json.loads(raw_stdin) if raw_stdin and raw_stdin.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
        if mode == "session-start":
            output = handle_session_start(payload)
        elif mode == "pre-tool-guard":
            output = handle_pre_tool_guard(payload)
        else:
            output = fallback
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        logger.debug("Antigravity hook %s failed open: %s", mode, exc)
        output = fallback

    try:
        print(json.dumps(output, ensure_ascii=True))
    except (OSError, ValueError, TypeError) as exc:
        logger.debug("Antigravity hook %s output write failed open: %s", mode, exc)
        try:
            print(fallback_json)
        except OSError as print_exc:
            logger.debug("Antigravity hook %s fallback print failed: %s", mode, print_exc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
