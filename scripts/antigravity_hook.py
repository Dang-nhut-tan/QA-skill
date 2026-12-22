#!/usr/bin/env python3
"""
scripts/antigravity_hook.py
Fail-open Google Antigravity lifecycle hook handler (`SessionStart`, `PreToolUse`, and `Stop`).
Reuses WorkflowStateManager resumption cards, lint_test_code Quality Gate patterns,
and Stop-time state/evidence/lint verification.
"""

import os
import sys
import re
import json
import shutil
import hashlib
import logging
import subprocess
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
    POSITIONAL_LOCATOR_PATTERN,
    ASYNC_WEB_MATCHER_PATTERN,
    ASYNC_PAGE_ACTION_PATTERN,
    UNMASKED_LOG_PATTERN,
    BROKEN_ATTR_SELECTOR_PATTERN,
    STATIC_WORKER_PATTERN,
    DYNAMIC_DATA_PATTERN,
    CONCURRENCY_BURST_PATTERN,
    TEST_ID_PATTERN,
    ASSERTION_PATTERN,
    _count_net_braces,
    lint_file,
)
from scripts.quality_gate import is_secret_credential_file, validate_qa_workflow_state
from scripts.verify_and_embed_images import verify_and_fix_report_images
from scripts.workspace_config import (
    CONFIG_FILENAME,
    NON_DISABLEABLE_RULES,
    find_js_ts_comment_lines,
    find_workspace_config,
    is_comment_checked_path,
    is_path_inside,
    load_workspace_config,
)

logger = logging.getLogger(__name__)

_TEST_FILE_SUFFIXES = (
    ".spec.ts", ".spec.js", ".test.ts", ".test.js", ".page.ts", ".page.js",
    ".client.ts", ".client.js", ".fixture.ts", ".fixture.js",
    ".factory.ts", ".factory.js", ".model.ts", ".model.js",
)
_TEST_DIR_MARKERS = (
    "/tests/repro/", "/tests/guards/", "/tests/pages/", "/tests/fixtures/",
    "/fixtures/", "/api/", "/data/factories/", "/data/models/", "/utils/",
)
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
    direct = str(
        args.get("Content")
        or args.get("Replacement")
        or args.get("ReplacementContent")
        or args.get("CodeContent")
        or ""
    )
    if direct.strip():
        return direct
    edits = args.get("Edits")
    if isinstance(edits, list):
        parts = [
            str(item.get("Replacement") or item.get("ReplacementContent") or "")
            for item in edits
            if isinstance(item, dict)
        ]
        joined = "\n".join(p for p in parts if p)
        if joined:
            return joined
    chunks = args.get("ReplacementChunks")
    if isinstance(chunks, list):
        parts = [
            str(item.get("ReplacementContent") or item.get("Replacement") or "")
            for item in chunks
            if isinstance(item, dict)
        ]
        return "\n".join(p for p in parts if p)
    return ""


def _scan_snippet_violations(
    content: str,
    target_path: str = "",
    quality_gate_cfg: Optional[Dict[str, Any]] = None,
    test_rules_enabled: bool = True,
    is_full_write: bool = False,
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

    cleaned_lines: List[str] = []
    in_block_comment = False
    for idx, raw_line in enumerate(content.splitlines(), start=1):
        scan_line, in_block_comment = _strip_comments_for_line(raw_line, in_block_comment)
        cleaned_lines.append(scan_line)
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
            if "PW-007" not in disabled and POSITIONAL_LOCATOR_PATTERN.search(scan_line):
                add_hit("PW-007", "Positional locator (.first(), .last(), .nth()) is prohibited; use container scoping or .filter({ hasText })", idx)
            if "C3-001" not in disabled and BROKEN_ATTR_SELECTOR_PATTERN.search(scan_line):
                add_hit("C3-001", "Attribute selector missing square brackets ([role=\"...\"])", idx)
            if "C2-001" not in disabled and STATIC_WORKER_PATTERN.search(scan_line) and not DYNAMIC_DATA_PATTERN.search(scan_line):
                if not any(safe in scan_line.lower() for safe in ["process.env", "dummy", "placeholder", "mock", "test_id"]):
                    add_hit("C2-001", "Static hardcoded identifier detected; use dynamic IDs ('qa_' + Date.now())", idx)
            if "SEC-002" not in disabled and UNMASKED_LOG_PATTERN.search(scan_line):
                add_hit("SEC-002", "Unmasked credential or env logging is prohibited", idx)
            if "PERF-001" not in disabled and CONCURRENCY_BURST_PATTERN.search(scan_line):
                add_hit("PERF-001", "Concurrency burst exceeds cap (<= 5)", idx)

        secret_match = SECRET_PATTERN.search(scan_line)
        if secret_match and not ENV_VAR_PATTERN.search(scan_line):
            val = secret_match.group(0).lower()
            if not any(safe in val for safe in ["process.env", "dummy", "placeholder", "xxx", "redacted", "test_id"]):
                add_hit("SEC-001", "Hardcoded secret or token literal detected", idx)

    if (
        is_full_write
        and test_rules_enabled
        and target_path.lower().endswith((".spec.ts", ".spec.js", ".test.ts", ".test.js"))
    ):
        has_test_block = False
        has_assertion = bool(ASSERTION_PATTERN.search("\n".join(cleaned_lines)))
        brace_depth = 0
        describe_id_stack: List[Tuple[int, bool]] = []
        for idx, scan_line in enumerate(cleaned_lines, start=1):
            stripped = scan_line.strip()
            if not stripped:
                continue
            depth_before = brace_depth
            if re.search(r"\btest\s*\.\s*describe\s*\(", scan_line):
                describe_id_stack.append((depth_before, bool(TEST_ID_PATTERN.search(scan_line))))
            if re.search(r"(?<!\.)\btest\s*\(", scan_line):
                has_test_block = True
                has_describe_id = any(flag for _, flag in describe_id_stack)
                if "PW-003" not in disabled and not (TEST_ID_PATTERN.search(scan_line) or has_describe_id):
                    add_hit("PW-003", "Test title missing traceable ID (TC-/GAP-/GUARD-)", idx)
            brace_depth = max(0, brace_depth + _count_net_braces(scan_line))
            while describe_id_stack and brace_depth <= describe_id_stack[-1][0]:
                describe_id_stack.pop()
        if "QA-006" not in disabled and has_test_block and not has_assertion:
            add_hit("QA-006", "Test file contains test(...) block(s) with zero active assertions", 1)

    if test_rules_enabled and qg.get("no_comments") and "PW-006" not in disabled:
        suffixes = tuple(str(s).lower() for s in qg.get("comment_check_suffixes", ()))
        if is_comment_checked_path(target_path, suffixes):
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


_ROOT_SPRAWL_EXACT = frozenset({
    "module-context.md",
    "automation-summary.md",
    "approved-ready.json",
    "testcases-payload.json",
})
_ROOT_SPRAWL_RE = re.compile(r"^.+-(?:gaps|context|testcases)\.(?:md|json|xlsx)$", re.IGNORECASE)
_STEP3_BLOCKED_STATES = frozenset({"GAP_ANALYSIS", "RUNTIME_INVESTIGATION", "API_INVESTIGATION"})
_MAX_MCP_SNAPSHOTS_PER_TURN = 8
_CMD_INTERACTIVE_PW_RE = re.compile(r"\bplaywright\b[^\n;|&]*(?:\s(?:--headed|--debug|--ui)\b|\bcodegen\b)", re.IGNORECASE)
_CMD_NO_VERIFY_RE = re.compile(r"\bgit\s+commit\b[^\n;|&]*(?:\s--no-verify\b|\s-(?:a?n|na)\b)", re.IGNORECASE)
_CMD_PW_WORKERS_RE = re.compile(r"\bplaywright\s+test\b[^\n;|&]*--workers(?:=|\s+)(\d+)", re.IGNORECASE)
_CMD_DESTRUCTIVE_MUTATE_RE = re.compile(
    r"(?:\b(?:rm|del|erase|rmdir|Remove-Item|Set-Content|Add-Content|Out-File|New-Item|mv|Move-Item)\b|(?:^|[\s;|&])1?>>?\s*(?!&)\S)",
    re.IGNORECASE,
)
_CMD_COPY_RE = re.compile(r"\b(?:cp|Copy-Item)\b", re.IGNORECASE)
_COPY_TOKEN_RE = re.compile(r'"[^"]*"|\'[^\']*\'|\S+')


def _copy_targets_source_root(cmd_line: str, src_norm: str) -> bool:
    """Return True only when cp/Copy-Item writes into src_norm as its destination."""
    src_norm = src_norm.rstrip("/")
    for seg in re.split(r"[;\n|&]+", cmd_line):
        if not _CMD_COPY_RE.search(seg):
            continue
        tokens = _COPY_TOKEN_RE.findall(seg)
        cmd_idx = next((i for i, tok in enumerate(tokens) if _CMD_COPY_RE.fullmatch(tok)), -1)
        if cmd_idx == -1:
            continue
        args = tokens[cmd_idx + 1 :]
        has_explicit_dest = False
        positionals: List[str] = []
        i = 0
        while i < len(args):
            tok = args[i]
            tok_low = tok.strip("\"'").lower()
            if tok_low in ("-destination", "-t", "--target-directory") and i + 1 < len(args):
                has_explicit_dest = True
                dest_norm = args[i + 1].strip("\"'").replace("\\", "/").lower()
                if src_norm in dest_norm:
                    return True
                i += 2
                continue
            if tok_low in ("-path", "-literalpath", "-filter", "-include", "-exclude") and i + 1 < len(args):
                i += 2
                continue
            if tok_low.startswith("-"):
                i += 1
                continue
            positionals.append(tok.strip("\"'").replace("\\", "/").lower())
            i += 1
        if not has_explicit_dest and len(positionals) >= 2 and src_norm in positionals[-1]:
            return True
    return False
_ENV_SAFE_TEMPLATES = frozenset({".env.example", ".env.sample", ".env.template"})
_PROTECTED_ENV_TOKEN_RE = re.compile(
    r"""(?:^|[\s"'`(=<>\\/;,])(\.env(?:\.(?!(?:example|sample|template)(?=$|[\s"'`),;|&]))[a-z0-9._-]+)?)(?=$|[\s"'`),;|&])""",
    re.IGNORECASE,
)
_CMD_ENV_READ_RE = re.compile(
    r"(?:\b(?:cat|type|more|less|head|tail|grep|egrep|fgrep|rg|awk|sed|nl|bat|strings|base64|xxd|od|hexdump|sort|uniq|cut|tr|tee|findstr|gc|sls|Get-Content|Select-String|Import-Csv)\b|\[(?:System\.)?IO\.File\]::Read(?:AllText|AllLines|Lines)|\b(?:open|read_text|read_bytes|readFileSync|readFile|createReadStream)\s*\(|(?:^|[\s;|&])<\s*[\"']?[^\s;|&\"']*\.env)",
    re.IGNORECASE,
)


def _is_protected_env_file(file_path: Path) -> bool:
    name = file_path.name.lower()
    return (name == ".env" or name.startswith(".env.")) and name not in _ENV_SAFE_TEMPLATES


def _has_initialized_workspace(ws_cfg: Dict[str, Any], payload: Dict[str, Any]) -> bool:
    if ws_cfg.get("config_path"):
        return True
    candidates: List[str] = []
    ws_paths = payload.get("workspacePaths")
    if isinstance(ws_paths, list):
        candidates.extend(p for p in ws_paths if isinstance(p, str) and p.strip())
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd.strip():
        candidates.append(cwd)
    for raw in candidates:
        try:
            if find_workspace_config(Path(raw.strip()).resolve()) is not None:
                return True
        except OSError:
            continue
    return False


def _find_env_read_in_command(cmd_line: str) -> Optional[str]:
    for segment in re.split(r"[;\n|&]+", cmd_line):
        seg = segment.strip()
        if not seg:
            continue
        if _CMD_ENV_READ_RE.search(seg):
            m = _PROTECTED_ENV_TOKEN_RE.search(seg)
            if m:
                return m.group(1)
    return None


def _check_root_sprawl(ws_cfg: Dict[str, Any], resolved_target_p: Optional[Path]) -> Optional[str]:
    if not ws_cfg.get("config_path") or resolved_target_p is None:
        return None
    qa_root_p = Path(ws_cfg["qa_root"]).resolve()
    if resolved_target_p.parent != qa_root_p:
        return None
    name_low = resolved_target_p.name.lower()
    if name_low in _ROOT_SPRAWL_EXACT or _ROOT_SPRAWL_RE.match(name_low):
        return (
            f"[QA Root Sprawl BLOCK] '{resolved_target_p.name}' must be placed inside "
            f"'reports/<module>/{resolved_target_p.name}' (or 'scratch/' for temp JSON), not qa_root."
        )
    return None


def _check_step3_spec_boundary(ws_cfg: Dict[str, Any], resolved_target_p: Optional[Path], target_path: str) -> Optional[str]:
    if not ws_cfg.get("config_path") or resolved_target_p is None:
        return None
    if not target_path.lower().endswith((".spec.ts", ".spec.js", ".test.ts", ".test.js")):
        return None
    qa_root_p = Path(ws_cfg["qa_root"]).resolve()
    tests_dir = qa_root_p / "tests"
    if not is_path_inside(resolved_target_p, tests_dir):
        return None

    active_states: List[Tuple[str, str]] = []
    for sf in sorted([qa_root_p / ".qa-state.json", *qa_root_p.glob(".qa-state-*.json")], key=lambda p: p.name):
        if not sf.is_file() or sf.name.endswith(".bak"):
            continue
        try:
            data = json.loads(sf.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            logger.debug("Skipping unreadable state file in Step 3 guard %s: %s", sf, exc)
            continue
        if not isinstance(data, dict):
            continue
        st = str(data.get("current_state") or "")
        mode = str(data.get("execution_mode") or "standard")
        if st and st != "COMPLETED":
            active_states.append((st, mode))

    if active_states and all(st in _STEP3_BLOCKED_STATES and mode != "quick" for st, mode in active_states):
        return (
            "[QA Step 3 Boundary BLOCK] Permanent test specs under tests/ are only authored in Step 6 "
            "after Human Gate 2 approval. Use an ephemeral probe under scratch/ during Step 3 verification."
        )
    return None


def handle_pre_tool_guard(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Block test-quality, secret, root-sprawl, or Step 3 boundary violations before write_file / edit_file."""
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return {"decision": "allow"}
    args = tool_call.get("args")
    if not isinstance(args, dict):
        return {"decision": "allow"}

    tool_name = str(tool_call.get("name") or "").strip().lower()
    is_full_write = tool_name in ("write_file", "write_to_file")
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

    sprawl_err = _check_root_sprawl(ws_cfg, resolved_target_p)
    if sprawl_err:
        return {"decision": "deny", "reason": sprawl_err}

    step3_err = _check_step3_spec_boundary(ws_cfg, resolved_target_p, target_path)
    if step3_err:
        return {"decision": "deny", "reason": step3_err}

    qg = ws_cfg.get("quality_gate", {})
    suffixes = tuple(str(s).lower() for s in qg.get("comment_check_suffixes", ()))
    matches_custom_suffix = bool(qg.get("no_comments") and is_comment_checked_path(target_path, suffixes))
    test_rules_enabled = is_qa_test_file(target_path) or matches_custom_suffix

    content = _extract_tool_content(args)
    if not content.strip():
        return {"decision": "allow"}

    reasons = _scan_snippet_violations(
        content,
        target_path=target_path,
        quality_gate_cfg=qg,
        test_rules_enabled=test_rules_enabled,
        is_full_write=is_full_write,
    )
    if reasons:
        return {
            "decision": "deny",
            "reason": "[QA Quality Gate PreToolUse BLOCK] " + "; ".join(reasons) + ". Fix the violation and retry.",
        }
    return {"decision": "allow"}


def handle_pre_read_guard(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Block reading protected .env files via read_file after project init (qa-workspace.json exists)."""
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return {"decision": "allow"}
    args = tool_call.get("args")
    if not isinstance(args, dict):
        return {"decision": "allow"}

    target_path = str(
        args.get("Path") or args.get("path") or args.get("TargetFile") or args.get("AbsolutePath") or ""
    ).strip()
    if not target_path:
        return {"decision": "allow"}

    ws_cfg, resolved_target_p = _resolve_hook_workspace_config(target_path, payload)
    if resolved_target_p is None or not _is_protected_env_file(resolved_target_p):
        return {"decision": "allow"}
    if not _has_initialized_workspace(ws_cfg, payload):
        return {"decision": "allow"}

    return {
        "decision": "deny",
        "reason": (
            f"[QA Env Read Guard BLOCK] Reading '{resolved_target_p.name}' is prohibited after project init "
            "(qa-workspace.json exists) to prevent leaking credentials into AI context. "
            "Inspect '.env.example' for key names, let Playwright/dotenv or 'qa-agent state init' read '.env.local' privately, "
            "or use 'qa-agent workspace set-env' to update credentials."
        ),
    }


def handle_pre_command_guard(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Block interactive Playwright flags, --no-verify commits, >5 workers, .env reads post-init, and writes into dual-root source_root."""
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return {"decision": "allow"}
    args = tool_call.get("args")
    if not isinstance(args, dict):
        return {"decision": "allow"}
    cmd_line = str(args.get("CommandLine") or args.get("command") or "").strip()
    if not cmd_line:
        return {"decision": "allow"}

    qa_roots = _collect_stop_qa_roots(payload)
    cwd_raw = payload.get("cwd")
    ws_cfg = load_workspace_config(Path(cwd_raw.strip()).resolve()) if isinstance(cwd_raw, str) and cwd_raw.strip() else load_workspace_config(qa_roots[0] if qa_roots else None)
    has_init = _has_initialized_workspace(ws_cfg, payload)
    if not qa_roots and not ws_cfg.get("is_dual_root") and not has_init:
        return {"decision": "allow"}

    if has_init:
        env_token = _find_env_read_in_command(cmd_line)
        if env_token:
            return {
                "decision": "deny",
                "reason": (
                    f"[QA Env Read Guard BLOCK] Reading '{env_token}' via shell command is prohibited after project init "
                    "(qa-workspace.json exists) to prevent leaking credentials into AI context. "
                    "Use '.env.example', 'qa-agent workspace set-env', or let Playwright/dotenv load '.env.local' privately."
                ),
            }

    if _CMD_INTERACTIVE_PW_RE.search(cmd_line):
        return {
            "decision": "deny",
            "reason": "[QA Command Guard BLOCK] Interactive Playwright flags (--headed, --debug, --ui, codegen) are prohibited. Run headless CLI instead.",
        }
    if _CMD_NO_VERIFY_RE.search(cmd_line):
        return {
            "decision": "deny",
            "reason": "[QA Command Guard BLOCK] Bypassing pre-commit hooks (--no-verify / -n) is prohibited in QA workspaces.",
        }
    m_workers = _CMD_PW_WORKERS_RE.search(cmd_line)
    if m_workers and int(m_workers.group(1)) > 5:
        return {
            "decision": "deny",
            "reason": f"[QA Command Guard BLOCK] Playwright --workers={m_workers.group(1)} exceeds concurrency cap (<= 5).",
        }

    if ws_cfg.get("is_dual_root"):
        src_root = Path(ws_cfg["source_root"]).resolve()
        qa_root = Path(ws_cfg["qa_root"]).resolve()
        if src_root != qa_root:
            cmd_norm = cmd_line.replace("\\", "/").lower()
            src_norm = src_root.as_posix().lower()
            is_destructive = bool(_CMD_DESTRUCTIVE_MUTATE_RE.search(cmd_line) and src_norm in cmd_norm)
            is_copy_into_src = bool(_CMD_COPY_RE.search(cmd_line) and _copy_targets_source_root(cmd_line, src_norm))
            if is_destructive or is_copy_into_src:
                return {
                    "decision": "deny",
                    "reason": (
                        f"[QA Dual-Root Shell BLOCK] Command attempts to mutate read-only source_root '{src_root}'. "
                        f"Write inside qa_root '{qa_root}' instead."
                    ),
                }

    return {"decision": "allow"}


def _hook_state_path(payload: Dict[str, Any], qa_roots: List[Path]) -> Path:
    art_raw = payload.get("artifactDirectoryPath")
    base_dir = Path(art_raw.strip()).resolve() if isinstance(art_raw, str) and art_raw.strip() else qa_roots[0]
    return base_dir / "scratch" / ".qa_hook_state.json"


def _turn_key(payload: Dict[str, Any]) -> str:
    conv_id = str(payload.get("conversationId") or "default")
    last_in = str(payload.get("lastUserInput") or "")
    digest = hashlib.sha1(last_in.encode("utf-8", errors="ignore")).hexdigest()[:12]
    return f"{conv_id}:{digest}"


def handle_pre_mcp_guard(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Decision 1A: Soft CLI-first gate + 8 browser_snapshot/turn ceiling for Playwright MCP."""
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return {"decision": "allow"}
    raw_name = str(tool_call.get("name") or "").strip().lower()
    args = tool_call.get("args") if isinstance(tool_call.get("args"), dict) else {}

    effective_tool = ""
    if raw_name.startswith("browser_"):
        effective_tool = raw_name
    elif raw_name == "call_mcp_tool":
        srv = str(args.get("ServerName") or "").strip().lower()
        tname = str(args.get("ToolName") or "").strip().lower()
        if srv == "playwright" or tname.startswith("browser_"):
            effective_tool = tname or "playwright_mcp"
    if not effective_tool:
        return {"decision": "allow"}

    qa_roots = _collect_stop_qa_roots(payload)
    if not qa_roots:
        return {"decision": "allow"}

    bypass = os.environ.get("QA_ALLOW_MCP") == "1" or any((r / "scratch" / ".allow-mcp").is_file() for r in qa_roots)
    if not bypass:
        has_local_pw = any((r / "node_modules" / "@playwright" / "test").is_dir() for r in qa_roots)
        if not has_local_pw:
            return {
                "decision": "deny",
                "reason": (
                    "[QA MCP Token Guard (1A)] Local @playwright/test is missing in qa_root. "
                    "Run 'qa-agent workspace install-playwright --skip-browser' and use Playwright CLI primary engine instead of token-heavy MCP calls."
                ),
            }

    if effective_tool == "browser_snapshot":
        state_file = _hook_state_path(payload, qa_roots)
        tkey = _turn_key(payload)
        data: Dict[str, Any] = {}
        if state_file.is_file():
            try:
                loaded = json.loads(state_file.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    data = loaded
            except (OSError, ValueError) as exc:
                logger.debug("Resetting unreadable hook state %s: %s", state_file, exc)
        snapshots = data.setdefault("mcp_snapshots", {})
        if not isinstance(snapshots, dict):
            snapshots = {}
            data["mcp_snapshots"] = snapshots
        count = int(snapshots.get(tkey, 0)) + 1
        snapshots[tkey] = count
        try:
            state_file.parent.mkdir(parents=True, exist_ok=True)
            state_file.write_text(json.dumps(data), encoding="utf-8")
        except OSError as exc:
            logger.debug("Unable to persist hook state %s: %s", state_file, exc)
        if count > _MAX_MCP_SNAPSHOTS_PER_TURN:
            return {
                "decision": "deny",
                "reason": (
                    f"[QA MCP Token Guard (1A)] browser_snapshot quota exceeded ({count}/{_MAX_MCP_SNAPSHOTS_PER_TURN} this turn). "
                    "Switch to Playwright CLI headless script to avoid burning 50k+ tokens."
                ),
            }

    return {"decision": "allow"}


def handle_post_write_guard(payload: Dict[str, Any]) -> Dict[str, Any]:
    """PostToolUse: silently inject clickable file:/// fallback links into *-gaps.md without extra turns."""
    if payload.get("error"):
        return {}
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return {}
    args = tool_call.get("args")
    if not isinstance(args, dict):
        return {}

    target_path = str(args.get("Path") or args.get("path") or args.get("TargetFile") or "")
    if not target_path.lower().endswith("-gaps.md"):
        return {}

    ws_cfg, resolved_target_p = _resolve_hook_workspace_config(target_path, payload)
    if resolved_target_p is None or not resolved_target_p.is_file():
        return {}
    qa_root = Path(ws_cfg["qa_root"]).resolve() if ws_cfg.get("qa_root") else resolved_target_p.parent
    try:
        verify_and_fix_report_images(resolved_target_p, qa_root, auto_fix_links=True)
    except (OSError, ValueError) as exc:
        logger.debug("PostToolUse image link autofix skipped for %s: %s", resolved_target_p, exc)
    return {}


_STOP_SKIP_PARTS = frozenset({"node_modules", ".git", ".venv", "__pycache__"})


def _has_qa_markers(ws_dir: Path) -> bool:
    if (ws_dir / CONFIG_FILENAME).is_file() or (ws_dir / ".qa-state.json").is_file():
        return True
    for p in ws_dir.glob(".qa-state-*.json"):
        if p.is_file() and not p.name.endswith(".bak"):
            return True
    return False


def _collect_stop_qa_roots(payload: Dict[str, Any]) -> List[Path]:
    raw_paths: List[str] = []
    ws_paths = payload.get("workspacePaths")
    if isinstance(ws_paths, list):
        raw_paths.extend(p for p in ws_paths if isinstance(p, str) and p.strip())
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd.strip():
        raw_paths.append(cwd)

    candidates: List[Path] = []
    seen = set()
    for p_str in raw_paths:
        try:
            resolved = Path(p_str).resolve()
        except OSError:
            continue
        if resolved.is_dir() and resolved not in seen:
            seen.add(resolved)
            candidates.append(resolved)
            cfg = load_workspace_config(resolved)
            if cfg.get("config_path"):
                try:
                    qa_root_p = Path(cfg["qa_root"]).resolve()
                    if qa_root_p.is_dir() and qa_root_p not in seen:
                        seen.add(qa_root_p)
                        candidates.append(qa_root_p)
                except OSError as exc:
                    logger.debug("Unable to resolve qa_root %s: %s", cfg.get("qa_root"), exc)

    return [d for d in candidates if _has_qa_markers(d)]


def _is_qa_lint_candidate(rel_posix: str) -> bool:
    norm = rel_posix.replace("\\", "/").strip().lower()
    if is_qa_test_file(norm):
        return True
    marker_norm = norm if norm.startswith("/") else f"/{norm}"
    if any(folder in marker_norm for folder in ("/tests/", "/pages/", "/api/", "/fixtures/", "/data/", "/utils/", "/scripts/")):
        return norm.endswith((".ts", ".tsx", ".js", ".mjs", ".py"))
    return False


def _discover_dirty_qa_files_and_secrets(qa_root: Path, max_files: int = 25) -> Tuple[List[Path], List[str]]:
    qa_files: List[Path] = []
    seen_files = set()
    secrets: List[str] = []
    seen_secrets = set()

    def _add_secret(rel: str) -> None:
        norm = rel.replace("\\", "/")
        if norm not in seen_secrets:
            seen_secrets.add(norm)
            secrets.append(norm)

    def _add_qa_file(fp: Path, rel: str) -> None:
        if len(qa_files) >= max_files:
            return
        if any(part in _STOP_SKIP_PARTS for part in Path(rel).parts):
            return
        resolved = fp.resolve()
        if resolved not in seen_files and resolved.is_file() and _is_qa_lint_candidate(rel):
            seen_files.add(resolved)
            qa_files.append(resolved)

    if (qa_root / ".git").exists():
        try:
            ls_res = subprocess.run(
                ["git", "ls-files", "-z"],
                cwd=str(qa_root),
                capture_output=True,
                timeout=3,
            )
            if ls_res.returncode == 0:
                for raw in ls_res.stdout.decode("utf-8", errors="replace").split("\0"):
                    if raw and is_secret_credential_file(qa_root / raw):
                        _add_secret(raw)

            st_res = subprocess.run(
                ["git", "status", "--porcelain", "-uall", "-z"],
                cwd=str(qa_root),
                capture_output=True,
                timeout=3,
            )
            if st_res.returncode == 0:
                tokens = st_res.stdout.decode("utf-8", errors="replace").split("\0")
                idx = 0
                while idx < len(tokens):
                    entry = tokens[idx]
                    idx += 1
                    if len(entry) < 4:
                        continue
                    status_xy = entry[:2]
                    rel_path = entry[3:]
                    x_flag = status_xy[0]
                    if x_flag in ("R", "C"):
                        idx += 1
                    if status_xy == "!!" or "D" in status_xy:
                        continue
                    if x_flag not in (" ", "?") and is_secret_credential_file(qa_root / rel_path):
                        _add_secret(rel_path)
                        continue
                    _add_qa_file(qa_root / rel_path, rel_path)
        except (OSError, subprocess.SubprocessError) as exc:
            logger.debug("Git discovery in stop-gate failed for %s: %s", qa_root, exc)
    else:
        for sub_name in ("tests", "pages", "api", "fixtures", "data", "utils"):
            sub_dir = qa_root / sub_name
            if not sub_dir.is_dir():
                continue
            for sub in sorted(sub_dir.rglob("*")):
                if any(part in _STOP_SKIP_PARTS for part in sub.parts):
                    continue
                if sub.is_file():
                    rel = sub.relative_to(qa_root).as_posix()
                    _add_qa_file(sub, rel)

    return qa_files, secrets


def _run_tsc_check(qa_root: Path, qa_files: List[Path]) -> List[str]:
    """Decision 2A: run fast local TypeScript --noEmit check when dirty .ts files exist."""
    if not any(fp.suffix.lower() in (".ts", ".tsx") for fp in qa_files):
        return []
    tsconfig = qa_root / "tsconfig.json"
    tsc_bin = qa_root / "node_modules" / "typescript" / "bin" / "tsc"
    node_bin = shutil.which("node")
    if not (tsconfig.is_file() and tsc_bin.is_file() and node_bin):
        return []
    try:
        res = subprocess.run(
            [node_bin, str(tsc_bin), "--noEmit", "--pretty", "false"],
            cwd=str(qa_root),
            capture_output=True,
            text=True,
            timeout=6,
            stdin=subprocess.DEVNULL,
            shell=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.debug("Stop-gate tsc check skipped for %s: %s", qa_root, exc)
        return []
    if res.returncode == 0:
        return []
    raw_lines = [ln.strip() for ln in (res.stdout + "\n" + res.stderr).splitlines() if ln.strip()]
    return [f"[TS-001] {ln[:160]}" for ln in raw_lines[:4]]


def _cleanup_completed_qa_intermediates(qa_root: Path, state_records: List[Dict[str, Any]]) -> None:
    """Decision 2A: remove untracked intermediate files when all module states are COMPLETED."""
    if qa_root.resolve() == PLUGIN_ROOT.resolve():
        return
    if not state_records:
        return
    if not all(str(rec.get("current_state") or "") == "COMPLETED" for rec in state_records):
        return

    tracked: set = set()
    if (qa_root / ".git").exists():
        try:
            ls_res = subprocess.run(
                ["git", "ls-files", "-z"],
                cwd=str(qa_root),
                capture_output=True,
                timeout=3,
            )
            if ls_res.returncode == 0:
                for raw in ls_res.stdout.decode("utf-8", errors="replace").split("\0"):
                    if raw:
                        tracked.add((qa_root / raw).resolve())
        except (OSError, subprocess.SubprocessError) as exc:
            logger.debug("Git tracked-file check failed during cleanup for %s: %s", qa_root, exc)
            return

    def _safe_unlink(candidate: Path) -> None:
        try:
            if not candidate.is_file():
                return
            if candidate.resolve() in tracked:
                return
            candidate.unlink()
        except OSError as exc:
            logger.debug("Cleanup skipped for %s: %s", candidate, exc)

    for bak in qa_root.glob(".qa-state*.json.bak"):
        _safe_unlink(bak)

    report_dirs: List[Path] = [qa_root]
    reports_root = qa_root / "reports"
    if reports_root.is_dir():
        for child in reports_root.iterdir():
            if child.is_dir():
                report_dirs.append(child)

    for rdir in report_dirs:
        has_xlsx = any(p.is_file() and not p.name.startswith("~$") for p in rdir.glob("*.xlsx"))
        if not has_xlsx:
            continue
        _safe_unlink(rdir / "approved-ready.json")
        _safe_unlink(rdir / "testcases-payload.json")
        for tc_json in rdir.glob("*-testcases.json"):
            _safe_unlink(tc_json)

    scratch_dir = qa_root / "scratch"
    if scratch_dir.is_dir():
        for api_json in scratch_dir.glob("api-response-*.json"):
            _safe_unlink(api_json)


def _reset_turn_hook_state(payload: Dict[str, Any], qa_roots: List[Path]) -> None:
    if not qa_roots:
        return
    state_file = _hook_state_path(payload, qa_roots)
    if not state_file.is_file():
        return
    tkey = _turn_key(payload)
    try:
        data = json.loads(state_file.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("mcp_snapshots"), dict) and tkey in data["mcp_snapshots"]:
            data["mcp_snapshots"].pop(tkey, None)
            state_file.write_text(json.dumps(data), encoding="utf-8")
    except (OSError, ValueError) as exc:
        logger.debug("Unable to clear turn hook state %s: %s", state_file, exc)


def handle_stop_gate(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Run lightweight end-of-turn verification in active QA workspaces (fail-open on non-QA dirs)."""
    if payload.get("continuationActive") is True:
        return {"decision": "allow"}

    term_reason = str(payload.get("terminationReason") or "NO_TOOL_CALL").strip().upper()
    if term_reason != "NO_TOOL_CALL":
        return {"decision": "allow"}

    qa_roots = _collect_stop_qa_roots(payload)
    if not qa_roots:
        return {"decision": "allow"}

    issues: List[str] = []
    seen_issues = set()
    root_state_records: Dict[Path, List[Dict[str, Any]]] = {}

    def _add_issue(text: str) -> None:
        if text not in seen_issues and len(issues) < 16:
            seen_issues.add(text)
            issues.append(text)

    for qa_root in qa_roots:
        gap_files: List[Path] = []
        seen_gaps = set()
        state_records: List[Dict[str, Any]] = []

        def _add_gap_file(gp: Path) -> None:
            resolved = gp.resolve()
            if resolved.is_file() and resolved not in seen_gaps:
                seen_gaps.add(resolved)
                gap_files.append(resolved)

        state_candidates = sorted(
            [qa_root / ".qa-state.json", *qa_root.glob(".qa-state-*.json")],
            key=lambda p: p.name,
        )
        for sf in state_candidates:
            if not sf.exists() or not sf.is_file() or sf.name.endswith(".bak"):
                continue

            had_state_issue = False
            for viol in validate_qa_workflow_state(sf):
                if getattr(viol, "severity", "BLOCK") == "BLOCK":
                    _add_issue(f"[{getattr(viol, 'rule_id', 'QA-000')}] {sf.name}: {viol.error_message}")
                    had_state_issue = True

            try:
                data = json.loads(sf.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                if not had_state_issue:
                    _add_issue(f"[STATE] {sf.name}: Invalid JSON ({exc})")
                continue

            if not isinstance(data, dict):
                continue
            state_records.append(data)

            if not had_state_issue:
                module_name = None if sf.name == ".qa-state.json" else data.get("module_name")
                try:
                    mgr = WorkflowStateManager(str(qa_root), module_name=module_name)
                    mgr.state_file = sf
                    integrity = mgr.validate_integrity(state=data)
                    if not integrity.get("valid"):
                        _add_issue(f"[STATE] {sf.name}: {integrity.get('reason', 'Invalid workflow state')}")
                except (OSError, ValueError) as exc:
                    logger.debug("State integrity check skipped for %s: %s", sf, exc)

            artifacts = data.get("artifacts")
            if isinstance(artifacts, dict):
                gap_raw = artifacts.get("gap_analysis")
                if isinstance(gap_raw, str) and gap_raw.strip():
                    gap_p = Path(gap_raw.strip())
                    if not gap_p.is_absolute():
                        gap_p = qa_root / gap_p
                    _add_gap_file(gap_p)

        root_state_records[qa_root] = state_records

        for gp in sorted([*qa_root.glob("*-gaps.md"), *qa_root.glob("reports/*/*-gaps.md")]):
            _add_gap_file(gp)

        for gap_file in gap_files:
            res = verify_and_fix_report_images(gap_file, qa_root, auto_fix_links=False)
            if not res.get("success"):
                missing_imgs = res.get("missing_images", [])
                missing_paths = [str(m.get("referenced_path", "")) for m in missing_imgs[:3] if m.get("referenced_path")]
                if not missing_paths and res.get("error"):
                    missing_paths = [str(res["error"])]
                _add_issue(f"[EVIDENCE] {gap_file.name}: missing/invalid screenshot(s): {', '.join(missing_paths)}")

        qa_files, secret_rels = _discover_dirty_qa_files_and_secrets(qa_root)
        for rel in secret_rels:
            _add_issue(f"[SEC-003] Secret/auth file staged or tracked in Git: {rel} (run: git rm --cached {rel})")

        for fp in qa_files:
            try:
                rel_display = fp.relative_to(qa_root).as_posix()
            except ValueError:
                rel_display = fp.name
            block_viols = [v for v in lint_file(fp) if getattr(v, "severity", "BLOCK") == "BLOCK"]
            grouped_rules: Dict[str, Tuple[str, List[int]]] = {}
            for viol in block_viols:
                rid = getattr(viol, "rule_id", "GENERAL") or "GENERAL"
                if rid not in grouped_rules:
                    if len(grouped_rules) >= 3:
                        continue
                    grouped_rules[rid] = (viol.error_message, [viol.line])
                else:
                    grouped_rules[rid][1].append(viol.line)
            for rid, (msg, lines) in grouped_rules.items():
                line_str = ", ".join(f"L{ln}" for ln in lines[:5])
                _add_issue(f"[{rid}] {rel_display} ({line_str}): {msg}")

        for ts_err in _run_tsc_check(qa_root, qa_files):
            _add_issue(ts_err)

    if not issues:
        _reset_turn_hook_state(payload, qa_roots)
        for qa_root in qa_roots:
            _cleanup_completed_qa_intermediates(qa_root, root_state_records.get(qa_root, []))
        return {"decision": "allow"}

    return {
        "decision": "continue",
        "reason": (
            "[QA Stop Verification Gate] Resolve the following blocking issue(s) before ending your turn:\n- "
            + "\n- ".join(issues[:8])
        ),
    }


def main(argv: Optional[List[str]] = None) -> int:
    """Read Antigravity hook payload from stdin and print JSON result (fail-open on errors)."""
    args = list(sys.argv[1:] if argv is None else argv)
    mode = (args[0] if args else "session-start").strip().lower()
    fallback: Dict[str, Any] = {} if mode in ("session-start", "post-write-guard") else {"decision": "allow"}
    fallback_json = "{}" if mode in ("session-start", "post-write-guard") else '{"decision": "allow"}'

    try:
        raw_stdin = sys.stdin.read()
        payload = json.loads(raw_stdin) if raw_stdin and raw_stdin.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
        if mode == "session-start":
            output = handle_session_start(payload)
        elif mode == "pre-tool-guard":
            output = handle_pre_tool_guard(payload)
        elif mode == "pre-read-guard":
            output = handle_pre_read_guard(payload)
        elif mode == "pre-command-guard":
            output = handle_pre_command_guard(payload)
        elif mode == "pre-mcp-guard":
            output = handle_pre_mcp_guard(payload)
        elif mode == "post-write-guard":
            output = handle_post_write_guard(payload)
        elif mode == "stop-gate":
            output = handle_stop_gate(payload)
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
