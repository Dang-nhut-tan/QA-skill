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
from scripts.workspace_config import (
    NON_DISABLEABLE_RULES,
    find_js_ts_comment_lines,
    find_workspace_config,
    is_path_inside,
    load_workspace_config,
)

logger = logging.getLogger(__name__)

_TEST_FILE_SUFFIXES = (".spec.ts", ".spec.js", ".test.ts", ".test.js", ".page.ts", ".page.js")
_TEST_DIR_MARKERS = ("/tests/repro/", "/tests/guards/", "/tests/pages/", "/tests/fixtures/")
_EXPECT_CALL_PATTERN = re.compile(r"\bexpect(?:\s*\.\s*(?:soft|poll))?\s*\(")
_EXPECT_PREFIX_PATTERN = re.compile(r"(?P<prefix>.*?)\bexpect(?:\s*\.\s*(?:soft|poll))?\s*\(")


def is_qa_test_file(file_path: str) -> bool:
    """Return True when file_path targets a JS/TS test/helper file, Python test file, or test directory asset."""
    if not file_path:
        return False
    norm = file_path.replace("\\", "/").strip().lower()
    if norm.endswith(_TEST_FILE_SUFFIXES):
        return True
    basename = norm.rsplit("/", 1)[-1]
    if basename.endswith(".py") and (basename.startswith("test_") or basename.endswith("_test.py")):
        return True
    marker_norm = norm if norm.startswith("/") else f"/{norm}"
    if any(marker in marker_norm for marker in _TEST_DIR_MARKERS):
        return True
    return "/tests/" in marker_norm and norm.endswith((".ts", ".js", ".mjs"))


MAX_SESSION_CARDS = 3


def _card_priority(card_text: str, state: str) -> int:
    if "VALID: no" in card_text:
        return 0
    if state == "BLOCKED" or state.startswith("WAITING_FOR_"):
        return 1
    return 2


def _discover_active_cards(workspace_dirs: List[Path]) -> Tuple[List[str], List[str], bool]:
    """Collect up to MAX_SESSION_CARDS full 7-line cards + named overflow tags and invalid flag."""
    entries: List[Tuple[int, str, str, str]] = []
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
            except ValueError as exc:
                corrupt_card = (
                    f"FILE: {sf.name}\n"
                    f"STATE: CORRUPT_JSON\n"
                    f"VALID: no ({exc})\n"
                    f"NEXT: Run `qa-agent state validate`"
                )
                entries.append((0, sf.name, corrupt_card, f"{sf.stem}:CORRUPT"))
                continue
            except OSError as exc:
                logger.debug("Skipping unreadable state file %s: %s", sf, exc)
                continue

            if not isinstance(data, dict):
                continue
            current_state = str(data.get("current_state") or "")
            if not current_state or current_state == "COMPLETED":
                continue

            module_name = None if sf.name == ".qa-state.json" else data.get("module_name")
            label_mod = str(data.get("module_name") or sf.stem)
            try:
                mgr = WorkflowStateManager(str(ws), module_name=module_name)
                mgr.state_file = sf
                card = mgr.generate_resumption_card(state=data)
                entries.append((_card_priority(card, current_state), sf.name, card, f"{label_mod}:{current_state}"))
            except (OSError, ValueError) as exc:
                logger.debug("Failed to generate resumption card for %s: %s", sf, exc)
                continue

    entries.sort(key=lambda item: (item[0], item[1]))
    top_cards = [item[2] for item in entries[:MAX_SESSION_CARDS]]
    overflow = [item[3] for item in entries[MAX_SESSION_CARDS:]]
    has_invalid = any(item[0] == 0 for item in entries)
    return top_cards, overflow, has_invalid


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

    dual_notes: List[str] = []
    seen_dual = set()
    scan_dirs: List[Path] = list(unique_dirs)
    seen_scan = set(unique_dirs)
    for ws_dir in unique_dirs:
        cfg = load_workspace_config(ws_dir)
        cfg_p = cfg.get("config_path")
        if cfg_p:
            try:
                qa_root_p = Path(cfg["qa_root"]).resolve()
                if qa_root_p not in seen_scan:
                    seen_scan.add(qa_root_p)
                    scan_dirs.append(qa_root_p)
            except OSError as exc:
                logger.debug("Unable to resolve qa_root %s: %s", cfg.get("qa_root"), exc)
        if cfg_p and cfg.get("is_dual_root") and cfg_p not in seen_dual:
            seen_dual.add(cfg_p)
            dual_notes.append(
                f"[QA Workspace Dual-Root] source_root={cfg['source_root']} (read-only) | "
                f"qa_root={cfg['qa_root']} | no_comments={cfg['quality_gate']['no_comments']}"
            )

    cards, overflow, has_invalid = _discover_active_cards(scan_dirs)
    if not cards and not dual_notes:
        return {}

    sections: List[str] = []
    if dual_notes:
        sections.append("\n".join(dual_notes))
    if cards:
        sections.append("[QA Agent System — Active Checkpoint Detected]\n" + "\n\n".join(cards))
        if overflow:
            sections.append("Other active modules: " + ", ".join(overflow))
        if has_invalid or overflow:
            sections.append("Run `qa-agent state validate` to verify and resume.")
    msg = "\n".join(sections)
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


def _resolve_hook_workspace_config(target_path: str, payload: Dict[str, Any]) -> Tuple[Dict[str, Any], Optional[Path]]:
    cwd_raw = payload.get("cwd")
    cwd_path = Path(cwd_raw.strip()).resolve() if isinstance(cwd_raw, str) and cwd_raw.strip() else None

    target_p = Path(target_path) if target_path else None
    resolved_target: Optional[Path] = None
    if target_p is not None:
        if target_p.is_absolute():
            resolved_target = target_p.resolve()
        elif cwd_path is not None:
            resolved_target = (cwd_path / target_p).resolve()
        else:
            resolved_target = target_p.resolve()

    if cwd_path is not None and find_workspace_config(cwd_path) is not None:
        return load_workspace_config(cwd_path), resolved_target
    if resolved_target is not None and find_workspace_config(resolved_target.parent) is not None:
        return load_workspace_config(resolved_target.parent), resolved_target
    if cwd_path is not None:
        return load_workspace_config(cwd_path), resolved_target
    return load_workspace_config(resolved_target.parent if resolved_target else None), resolved_target


def _extract_tool_content(args: Dict[str, Any]) -> str:
    direct = str(args.get("Content") or args.get("Replacement") or args.get("CodeContent") or "")
    if direct.strip():
        return direct
    edits = args.get("Edits")
    if isinstance(edits, list):
        parts = [str(item.get("Replacement") or "") for item in edits if isinstance(item, dict)]
        return "\n".join(p for p in parts if p)
    return ""


def _scan_snippet_violations(
    content: str,
    target_path: str = "",
    quality_gate_cfg: Optional[Dict[str, Any]] = None,
    test_rules_enabled: bool = True,
) -> List[str]:
    """Run fast, context-safe Quality Gate rules applicable to both full writes and partial edits."""
    qg = quality_gate_cfg or {}
    disabled = {
        str(r).strip().upper()
        for r in qg.get("disabled_rules", [])
        if str(r).strip()
    } - set(NON_DISABLEABLE_RULES)

    max_hits_per_rule = 5
    rule_counts: Dict[str, int] = {}
    hits: List[Tuple[str, str, int]] = []

    def add_hit(rule_id: str, msg: str, line_no: int) -> None:
        cnt = rule_counts.get(rule_id, 0)
        if cnt < max_hits_per_rule:
            rule_counts[rule_id] = cnt + 1
            hits.append((rule_id, msg, line_no))

    in_block_comment = False
    for idx, raw_line in enumerate(content.splitlines(), start=1):
        scan_line, in_block_comment = _strip_comments_for_line(raw_line, in_block_comment)
        stripped = scan_line.strip()
        if not stripped or stripped.startswith(("//", "/*", "*")):
            continue
        if test_rules_enabled:
            if "PW-001" not in disabled and SLEEP_PATTERN.search(scan_line):
                add_hit("PW-001", "Arbitrary sleep or deprecated wait-for-networkidle is prohibited", idx)
            if "PW-002" not in disabled and _EXPECT_CALL_PATTERN.search(scan_line):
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
                            add_hit("PW-002", "Missing 'await' before async Playwright assertion", idx)
            elif "PW-002" not in disabled and ASYNC_PAGE_ACTION_PATTERN.search(scan_line):
                if not any(kw in scan_line for kw in ["await ", "return ", "Promise.all", "Promise.race", "void "]):
                    if not (stripped.startswith("const ") or stripped.startswith("let ") or stripped.startswith("var ")):
                        add_hit("PW-002", "Missing 'await' before async Playwright operation", idx)
            if "PW-004" not in disabled and FOCUSED_TEST_PATTERN.search(scan_line):
                add_hit("PW-004", "Focused test (.only) is prohibited", idx)

        secret_match = SECRET_PATTERN.search(scan_line)
        if secret_match and not ENV_VAR_PATTERN.search(scan_line):
            val = secret_match.group(0).lower()
            if not any(safe in val for safe in ["process.env", "dummy", "placeholder", "xxx", "redacted", "test_id"]):
                add_hit("SEC-001", "Hardcoded secret or token literal detected", idx)

    if test_rules_enabled and qg.get("no_comments") and "PW-006" not in disabled:
        suffixes = tuple(str(s).lower() for s in qg.get("comment_check_suffixes", ()))
        norm_target = target_path.replace("\\", "/").strip().lower()
        if suffixes and norm_target.endswith(suffixes):
            allow_directives = bool(qg.get("allow_comment_directives", True))
            for comment_line, _ in find_js_ts_comment_lines(content, allow_directives=allow_directives):
                add_hit("PW-006", "Comments are prohibited by qa-workspace.json (no_comments=true)", comment_line)
                if rule_counts.get("PW-006", 0) >= max_hits_per_rule:
                    break

    grouped: Dict[Tuple[str, str], List[int]] = {}
    for rule_id, msg, line_no in hits:
        grouped.setdefault((rule_id, msg), []).append(line_no)

    return [
        f"[{rule_id}] {msg} ({', '.join(f'L{n}' for n in line_nums)})"
        for (rule_id, msg), line_nums in grouped.items()
    ]


def handle_pre_tool_guard(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Block test-quality or secret violations before write_file / edit_file writes a file."""
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return {"decision": "allow"}
    args = tool_call.get("args")
    if not isinstance(args, dict):
        return {"decision": "allow"}

    target_path = str(args.get("Path") or args.get("path") or args.get("TargetFile") or "")
    ws_cfg, resolved_target_p = _resolve_hook_workspace_config(target_path, payload)

    if ws_cfg.get("is_dual_root") and resolved_target_p is not None:
        src_root = Path(ws_cfg["source_root"]).resolve()
        if is_path_inside(resolved_target_p, src_root):
            return {
                "decision": "deny",
                "reason": (
                    f"[QA Dual-Root Read-Only BLOCK] '{target_path}' is inside read-only source_root "
                    f"'{src_root}'. Write QA files inside qa_root '{ws_cfg['qa_root']}' instead."
                ),
            }

    qg = ws_cfg.get("quality_gate", {})
    suffixes = tuple(str(s).lower() for s in qg.get("comment_check_suffixes", ()))
    norm_target = target_path.replace("\\", "/").strip().lower()
    matches_custom_suffix = bool(qg.get("no_comments") and suffixes and norm_target.endswith(suffixes))
    test_rules_enabled = is_qa_test_file(target_path) or matches_custom_suffix

    content = _extract_tool_content(args)
    if not content.strip():
        return {"decision": "allow"}

    reasons = _scan_snippet_violations(
        content,
        target_path=target_path,
        quality_gate_cfg=qg,
        test_rules_enabled=test_rules_enabled,
    )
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
