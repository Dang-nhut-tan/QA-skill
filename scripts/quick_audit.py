#!/usr/bin/env python3
"""
scripts/quick_audit.py
Fast-Track QA Audit v2 Engine for the QA Agent System.
Executes lean, high-discipline QA investigation within a <=60s target budget:
1. Targeted Code Ingestion (AST / CodeGraph JIT with bounded depth).
2. Flash Inadequacy & Friction Audit (5 Universal User Friction Groups).
3. Targeted Empirical Verification (Playwright CLI / API with Production Safety Gate).
4. Executive QA Flash Report Generation (Concise Markdown deliverable).
"""

import os
import re
import sys
import time
import shutil
import subprocess
import logging
from pathlib import Path
from typing import Dict, Any, Optional, List, Tuple

# Ensure project root in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.state_manager import WorkflowStateManager
from scripts.codegraph_discovery import MethodDiscoveryEngine
try:
    from scripts.workspace_config import resolve_source_root
except ImportError:
    from workspace_config import resolve_source_root

logger = logging.getLogger(__name__)

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception as exc:
        logger.debug("Unable to reconfigure stdout encoding: %s", exc)

# The 5 Universal User Friction Groups
FRICTION_GROUPS = {
    "DATA_LOSS": {
        "id": 1,
        "name": "Nhóm 1 — Mất dữ liệu người dùng",
        "desc": "Kiểm tra dữ liệu form có bị mất khi API lỗi, validation thất bại hoặc người dùng thao tác lại không.",
    },
    "DUPLICATE_ACTION": {
        "id": 2,
        "name": "Nhóm 2 — Thao tác trùng lặp",
        "desc": "Kiểm tra double-click, duplicate submit, duplicate request và khả năng backend xử lý idempotency.",
    },
    "ASYNC_RECOVERY": {
        "id": 3,
        "name": "Nhóm 3 — Loading và phục hồi sau lỗi",
        "desc": "Kiểm tra infinite spinner, trạng thái disabled không được khôi phục, API timeout và cơ chế retry.",
    },
    "ERROR_CONTRACT": {
        "id": 4,
        "name": "Nhóm 4 — Xử lý lỗi và hợp đồng API",
        "desc": "Kiểm tra silent error, validation server-side, HTTP status, dữ liệu không hợp lệ và thông báo lỗi.",
    },
    "HIDDEN_LOGIC": {
        "id": 5,
        "name": "Nhóm 5 — Logic nghiệp vụ tiềm ẩn",
        "desc": "Kiểm tra thay đổi trạng thái bất thường, quy tắc nghiệp vụ không rõ ràng và khác biệt với requirement.",
    },
}

VERIFICATION_STATUSES = [
    "CONFIRMED_BUG",
    "CONFIRMED_GUARD",
    "SUSPECTED",
    "NOT_VERIFIED",
    "NOT_APPLICABLE",
]

REMEDIATION_BY_GROUP: Dict[str, str] = {
    "DATA_LOSS": "Bổ sung cơ chế lưu nháp (autosave/localStorage) hoặc tránh reset toàn bộ form khi validation hoặc API trả lỗi.",
    "DUPLICATE_ACTION": "Vô hiệu hóa nút gửi trong khi request đang xử lý (isSubmitting/disabled), thêm debounce/throttle và idempotency key ở API.",
    "ASYNC_RECOVERY": "Bọc thao tác bất đồng bộ trong try/catch/finally để luôn khôi phục trạng thái loading/disabled khi gặp lỗi hoặc timeout.",
    "ERROR_CONTRACT": "Kiểm tra hợp đồng đầu vào ở phía server, từ chối payload không hợp lệ với HTTP 4xx hoặc exception rõ ràng thay vì âm thầm trả 2xx hay nuốt lỗi.",
    "HIDDEN_LOGIC": "Đối chiếu với BA/PO để cập nhật tài liệu đặc tả cho các hàm/luồng chưa được mô tả, hoặc loại bỏ logic nghiệp vụ dư thừa.",
}

_GENERIC_STOP_WORDS = {
    "get", "set", "is", "has", "do", "run", "handle", "create", "update",
    "delete", "validate", "check", "apply", "process", "fetch", "compute",
    "calculate", "submit", "api", "fn", "func", "helper", "utils", "trigger",
}

_GROUP_SPEC_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "ERROR_CONTRACT": ("api", "contract"),
    "ASYNC_RECOVERY": ("ui", "async", "freeze"),
    "DUPLICATE_ACTION": ("dup", "double"),
    "DATA_LOSS": ("form", "data"),
}


def _line_number_for_offset(source: str, offset: int) -> int:
    """Return 1-based line number for a character offset in source."""
    return source.count("\n", 0, max(0, offset)) + 1


def _line_excerpt(source: str, offset: int, max_len: int = 120) -> str:
    """Extract a single trimmed source line around offset for grounded evidence."""
    if not source:
        return ""
    pos = max(0, min(offset, len(source) - 1))
    line_start = source.rfind("\n", 0, pos) + 1
    line_end = source.find("\n", pos)
    if line_end == -1:
        line_end = len(source)
    snippet = source[line_start:line_end].strip()
    if len(snippet) > max_len:
        return snippet[: max_len - 3] + "..."
    return snippet


def _skip_string_or_comment(source: str, idx: int) -> Optional[int]:
    """If idx starts a string literal or JS/TS comment, return the index after it."""
    ch = source[idx]
    n = len(source)
    if ch in ("'", '"', "`"):
        quote = ch
        i = idx + 1
        while i < n:
            if source[i] == "\\":
                i += 2
                continue
            if source[i] == quote:
                return i + 1
            i += 1
        return n
    if source.startswith("//", idx):
        nl = source.find("\n", idx)
        return n if nl == -1 else nl + 1
    if source.startswith("/*", idx):
        end = source.find("*/", idx + 2)
        return n if end == -1 else end + 2
    return None


def _find_matching_delimiter(source: str, open_idx: int, open_ch: str, close_ch: str) -> Optional[int]:
    """Find matching closing delimiter from open_idx while skipping strings and comments."""
    if open_idx < 0 or open_idx >= len(source) or source[open_idx] != open_ch:
        return None
    depth = 0
    i = open_idx
    n = len(source)
    while i < n:
        skipped = _skip_string_or_comment(source, i)
        if skipped is not None:
            i = skipped
            continue
        if source[i] == open_ch:
            depth += 1
        elif source[i] == close_ch:
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return None


def _next_non_ws_index(source: str, idx: int) -> int:
    """Advance past whitespace and comments from idx."""
    n = len(source)
    i = idx
    while i < n:
        if source[i].isspace():
            i += 1
            continue
        if source.startswith("//", i) or source.startswith("/*", i):
            skipped = _skip_string_or_comment(source, i)
            i = skipped if skipped is not None else n
            continue
        break
    return i


def _extract_js_body_after_params(source: str, search_from: int) -> Optional[int]:
    """Locate the closing brace of a JS/TS function body, skipping TS return-type braces."""
    n = len(source)
    i = search_from
    while i < n:
        skipped = _skip_string_or_comment(source, i)
        if skipped is not None:
            i = skipped
            continue
        if source[i] == "{":
            close_idx = _find_matching_delimiter(source, i, "{", "}")
            if close_idx is None:
                return None
            nxt = _next_non_ws_index(source, close_idx + 1)
            # If followed by another block, generic closing, union/intersection, or arrow, it's a TS return type
            if nxt < n and (source[nxt] in ("{", "|", "&", ">", ",", ")", "]") or source.startswith("=>", nxt)):
                i = close_idx + 1
                continue
            return close_idx
        if source[i] == ";":
            return None
        i += 1
    return None


def _extract_symbol_block(source: str, symbol: Optional[str]) -> Tuple[str, int]:
    """
    Extract the declaration and body block for target symbol along with its character offset.
    Falls back to (source, 0) when symbol is omitted or cannot be isolated cleanly.
    """
    if not source or not symbol:
        return source, 0

    escaped = re.escape(symbol)

    # 1. JS/TS function declaration
    fn_re = re.compile(
        rf'(?:export\s+(?:default\s+)?)?(?:async\s+)?function\s+{escaped}\s*(?:<[^>{{}}]*>)?\s*\('
    )
    m = fn_re.search(source)
    if m:
        params_end = _find_matching_delimiter(source, m.end() - 1, "(", ")")
        if params_end is not None:
            body_end = _extract_js_body_after_params(source, params_end + 1)
            if body_end is not None:
                return source[m.start() : body_end + 1], m.start()

    # 2. JS/TS arrow or function expression assigned to const/let/var
    arrow_re = re.compile(
        rf'(?:export\s+)?(?:const|let|var)\s+{escaped}\s*(?::[^=]+)?=\s*(?:async\s*)?\('
    )
    m = arrow_re.search(source)
    if m:
        params_end = _find_matching_delimiter(source, m.end() - 1, "(", ")")
        if params_end is not None:
            arrow_idx = source.find("=>", params_end + 1)
            if arrow_idx != -1:
                nxt = _next_non_ws_index(source, arrow_idx + 2)
                if nxt < len(source) and source[nxt] == "{":
                    body_end = _find_matching_delimiter(source, nxt, "{", "}")
                    if body_end is not None:
                        return source[m.start() : body_end + 1], m.start()
                semi = source.find(";", nxt)
                end_pos = semi + 1 if semi != -1 else len(source)
                return source[m.start() : end_pos], m.start()

    # 3. Python def
    py_re = re.compile(rf'^(?P<indent>[ \t]*)(?:async\s+)?def\s+{escaped}\s*\(', re.MULTILINE)
    m = py_re.search(source)
    if m:
        base_indent = len(m.group("indent"))
        lines = source[m.start() :].splitlines(keepends=True)
        end_rel = len(lines[0]) if lines else 0
        for line in lines[1:]:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                end_rel += len(line)
                continue
            indent = len(line) - len(line.lstrip(" \t"))
            if indent <= base_indent:
                break
            end_rel += len(line)
        return source[m.start() : m.start() + end_rel], m.start()

    return source, 0


def _extract_exported_symbols(source: str) -> List[Tuple[str, int]]:
    """Extract callable exported/top-level symbol names and their offsets from source."""
    if not source:
        return []
    patterns = [
        re.compile(r'export\s+(?:default\s+)?(?:async\s+)?function\s+([A-Za-z_$]\w*)\s*(?:<[^>]*>)?\s*\('),
        re.compile(r'export\s+const\s+([A-Za-z_$]\w*)\s*(?::[^=]+)?=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$]\w*)\s*(?::[^=]+)?=>'),
        re.compile(r'^(?:async\s+)?def\s+([A-Za-z]\w*)\s*\(', re.MULTILINE),
    ]
    found: Dict[str, int] = {}
    for pat in patterns:
        for match in pat.finditer(source):
            name = match.group(1)
            if name.startswith("_"):
                continue
            if name not in found or match.start() < found[name]:
                found[name] = match.start()
    return sorted(found.items(), key=lambda item: item[1])


def _extract_domain_tokens(symbol_name: str) -> List[str]:
    """Break camelCase/snake_case symbol name into meaningful lowercase domain tokens."""
    spaced = re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', symbol_name)
    spaced = spaced.replace("_", " ").replace("-", " ")
    return [
        tok.lower()
        for tok in spaced.split()
        if len(tok) >= 3 and tok.lower() not in _GENERIC_STOP_WORDS
    ]


class FastTrackQAAuditor:
    """
    Orchestrates Fast-Track QA Audit v2 workflows without skipping code comprehension,
    friction analysis, empirical verification, or structured reporting.
    """

    def __init__(
        self,
        workspace_root: Path,
        module_name: str,
        base_url: Optional[str] = None,
        timeout_budget_sec: float = 60.0,
    ):
        self.workspace_root = Path(workspace_root).resolve()
        self.module_name = module_name
        self.base_url = base_url
        self.timeout_budget_sec = timeout_budget_sec
        self.state_mgr = WorkflowStateManager(str(self.workspace_root), module_name=self.module_name)

        # Step timing records
        self.timings: Dict[str, float] = {
            "discovery": 0.0,
            "gap_analysis": 0.0,
            "verification": 0.0,
            "reporting": 0.0,
            "total": 0.0,
        }

        # Audit results state
        self.discovery_complete: bool = False
        self.discovery_metadata: Dict[str, Any] = {}
        self.findings: List[Dict[str, Any]] = []
        self.verified_items: List[Dict[str, Any]] = []
        self.repro_scripts: List[str] = []
        self.guard_scripts: List[str] = []
        self.report_markdown: str = ""
        self.report_path: Optional[Path] = None
        self._full_source: str = ""
        self._target_symbol: Optional[str] = None
        self._audit_start: float = 0.0
        self._repro_spec_map: Dict[str, str] = {}

    @property
    def verified_scripts(self) -> int:
        """Returns the total number of verified test scripts executed."""
        return len(self.repro_scripts) + len(self.guard_scripts)

    def _build_finding(
        self,
        finding_id: str,
        group_key: str,
        description: str,
        file_ref: str,
        canonical_target: str,
        line_number: Optional[int],
        evidence: str,
        evidence_source: str,
        evidence_type: str,
        impact: str,
        risk_level: str,
        verification_status: str,
    ) -> Dict[str, Any]:
        """Build a standardized finding record for one of the 5 Universal Friction Groups."""
        group_meta = FRICTION_GROUPS[group_key]
        return {
            "id": finding_id,
            "group": group_meta["id"],
            "group_key": group_key,
            "group_title": group_meta["name"],
            "description": description,
            "file_path": file_ref,
            "target_module": canonical_target,
            "line_number": line_number,
            "evidence": evidence,
            "evidence_source": evidence_source,
            "evidence_type": evidence_type,
            "impact": impact,
            "risk_level": risk_level,
            "verification_status": verification_status,
        }

    def run_audit(
        self,
        target_path: Optional[str] = None,
        target_symbol: Optional[str] = None,
        spec_path: Optional[str] = None,
        depth: int = 1,
        repro_spec_map: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        Executes the 4-step Fast-Track QA Audit pipeline.
        Halts before Gap Analysis and Verification if Step 1 reports DISCOVERY_INCOMPLETE.
        """
        total_start = time.perf_counter()
        self._audit_start = total_start
        self._budget_exceeded = False
        self._full_source = ""
        self._target_symbol = target_symbol
        self._repro_spec_map = dict(repro_spec_map or {})
        self.findings = []
        self.repro_scripts = []
        self.guard_scripts = []
        self.report_markdown = ""
        self.report_path = None
        self.timings = {
            "discovery": 0.0,
            "gap_analysis": 0.0,
            "verification": 0.0,
            "reporting": 0.0,
            "total": 0.0,
        }

        # Step 0: Initialize State
        docs = [spec_path] if spec_path and os.path.exists(spec_path) else []
        self.state_mgr.init_state(
            module_name=self.module_name,
            repo_info={"root": str(self.workspace_root), "target": target_path, "symbol": target_symbol},
            docs=docs,
            execution_mode="quick",
            base_url=self.base_url,
        )

        try:
            # Step 1: Code Discovery
            disc_start = time.perf_counter()
            self._step_1_targeted_code_discovery(target_path, target_symbol, spec_path, depth)
            self.timings["discovery"] = time.perf_counter() - disc_start

            # Honest halt: never fabricate gap analysis or verification when source discovery failed
            if self.discovery_complete:
                gap_start = time.perf_counter()
                self._step_2_flash_friction_audit(target_path, spec_path)
                self.timings["gap_analysis"] = time.perf_counter() - gap_start

                verif_start = time.perf_counter()
                self._step_3_empirical_verification()
                self.timings["verification"] = time.perf_counter() - verif_start

            # Step 4: Executive QA Flash Reporting (runs for both COMPLETE and DISCOVERY_INCOMPLETE)
            self.timings["total"] = time.perf_counter() - total_start
            rep_start = time.perf_counter()
            self._step_4_generate_report()
            self.timings["reporting"] = time.perf_counter() - rep_start
            self.timings["total"] = time.perf_counter() - total_start

        except Exception as exc:
            logger.error("Fast-Track QA Audit encountered an unhandled exception: %s", exc)
            self.state_mgr.transition("BLOCKED", note=f"Quick audit failed with error: {exc}")
            raise
        finally:
            self.timings["total"] = time.perf_counter() - total_start

        return {
            "status": "COMPLETED" if self.state_mgr.get_field("current_state") == "COMPLETED" else "INCOMPLETE",
            "findings": self.findings,
            "timings": self.timings,
            "report": self.report_markdown,
            "report_path": str(self.report_path) if self.report_path else None,
            "repro_scripts": self.repro_scripts,
            "guard_scripts": self.guard_scripts,
        }

    # --------------------------------------------------------------------------
    # Step 1: Targeted Code Discovery
    # --------------------------------------------------------------------------
    def _step_1_targeted_code_discovery(
        self,
        target_path: Optional[str],
        target_symbol: Optional[str],
        spec_path: Optional[str],
        depth: int = 1,
    ) -> None:
        """
        Scan targeted component/function using bounded depth (1 to 3)
        to extract source code and symbol metadata without silent truncation.
        """
        effective_depth = max(1, min(depth, 3))
        symbols_found = []
        source_text = ""
        resolved_file = None

        if target_path:
            p = Path(target_path)
            if p.is_absolute() and p.exists() and p.is_file():
                full_p = p.resolve()
            elif (self.workspace_root / target_path).exists() and (self.workspace_root / target_path).is_file():
                full_p = (self.workspace_root / target_path).resolve()
            elif (PROJECT_ROOT / target_path).exists() and (PROJECT_ROOT / target_path).is_file():
                full_p = (PROJECT_ROOT / target_path).resolve()
            else:
                full_p = (self.workspace_root / target_path).resolve()

            if full_p.exists() and full_p.is_file():
                resolved_file = full_p
                try:
                    source_text = full_p.read_text(encoding="utf-8", errors="ignore")
                except OSError as ex:
                    logger.warning("Failed to read target file %s: %s", full_p, ex)

        # CodeGraph / AST scanner integration
        src_root = resolve_source_root(None, self.workspace_root)
        if src_root != self.workspace_root and src_root.is_dir():
            engine_root = src_root
        elif (self.workspace_root / ".codegraph").exists() or (self.workspace_root / "src").exists():
            engine_root = self.workspace_root
        else:
            engine_root = PROJECT_ROOT
        engine = MethodDiscoveryEngine(engine_root)
        try:
            if target_symbol:
                res = engine.discover_and_evaluate(target_symbol, scope_hint=target_path)
                if res.get("status") == "FOUND" and res.get("candidate"):
                    symbols_found.append(res["candidate"])
                    if not source_text and res["candidate"].get("file_path"):
                        cand_p = (engine_root / res["candidate"]["file_path"]).resolve()
                        if cand_p.exists():
                            resolved_file = cand_p
                            try:
                                source_text = cand_p.read_text(encoding="utf-8", errors="ignore")
                            except OSError as ex:
                                logger.warning("Failed to read discovered file %s: %s", cand_p, ex)
        finally:
            engine.close()

        # Check discovery completeness
        if not source_text and not symbols_found:
            self.discovery_complete = False
            self._full_source = ""
            self.discovery_metadata = {
                "status": "DISCOVERY_INCOMPLETE",
                "depth": effective_depth,
                "reason": f"Target path '{target_path}' or symbol '{target_symbol}' could not be located or parsed in workspace.",
                "symbols_count": 0,
            }
            self.state_mgr.transition(
                "DISCOVERY_INCOMPLETE",
                note=f"Quick Discovery Incomplete: Missing target source '{target_path or target_symbol}'.",
            )
            return

        self.discovery_complete = True
        self._full_source = source_text
        self.discovery_metadata = {
            "status": "COMPLETE",
            "file": str(resolved_file) if resolved_file else target_path,
            "depth": effective_depth,
            "symbols_count": len(symbols_found),
            "line_count": source_text.count("\n") + 1,
            "source_snippet": source_text[:2000],
        }
        self.state_mgr.transition(
            "CONTEXT_DISCOVERY",
            note=f"Targeted context discovery completed for '{target_symbol or target_path}' (depth: {effective_depth})",
        )

    # --------------------------------------------------------------------------
    # Step 2: Flash Friction & Inadequacy Analysis
    # --------------------------------------------------------------------------
    def _step_2_flash_friction_audit(self, target_path: Optional[str], spec_path: Optional[str]) -> None:
        """
        Audit the full targeted code against the 5 Universal User Friction Groups.
        Project-agnostic heuristics with exact dynamic line numbers and honest verification states.
        """
        self.state_mgr.transition("GAP_ANALYSIS", note="Executing 5-group friction flash audit")
        full_source = self._full_source
        scoped_source, scope_offset = _extract_symbol_block(full_source, self._target_symbol)

        file_ref = self.discovery_metadata.get("file", target_path or "unknown_file")
        canonical_target = str(file_ref).replace("\\", "/")
        proj_root_str = str(PROJECT_ROOT).replace("\\", "/")
        if canonical_target.startswith(proj_root_str + "/"):
            canonical_target = canonical_target[len(proj_root_str) + 1 :]

        # Read spec if available
        spec_content = ""
        if spec_path:
            sp = Path(spec_path)
            cand = (
                sp
                if (sp.is_absolute() and sp.exists())
                else (
                    self.workspace_root / spec_path
                    if (self.workspace_root / spec_path).exists()
                    else (PROJECT_ROOT / spec_path if (PROJECT_ROOT / spec_path).exists() else None)
                )
            )
            if cand and cand.exists():
                try:
                    spec_content = cand.read_text(encoding="utf-8", errors="ignore")
                except OSError as exc:
                    logger.warning("Failed to read spec file %s: %s", cand, exc)

        findings: List[Dict[str, Any]] = []

        # Nhóm 1 — Mất dữ liệu người dùng (DATA_LOSS)
        form_ctx = re.search(
            r'(?:<form\b|<input\b|formData|onSubmit|handleSubmit|form\.reset|\b(?:autosave|localStorage|sessionStorage|draft)\b)',
            scoped_source,
            re.IGNORECASE,
        )
        if form_ctx:
            reset_match = re.search(
                r'\b(?:form\.reset\s*\(|reset\s*\(\)|setState\(\s*\{\s*\}\s*\)|state\s*=\s*\{\s*\})',
                scoped_source,
            )
            persistence_match = re.search(
                r'\b(?:draft|autoSave|localStorage|sessionStorage|preventDefault)\b',
                scoped_source,
                re.IGNORECASE,
            )
            if reset_match and not persistence_match:
                abs_offset = scope_offset + reset_match.start()
                findings.append(self._build_finding(
                    finding_id="GAP-QUICK-001",
                    group_key="DATA_LOSS",
                    description="Form thao tác reset state mà không có cơ chế lưu nháp hoặc bảo toàn dữ liệu nhập.",
                    file_ref=file_ref,
                    canonical_target=canonical_target,
                    line_number=_line_number_for_offset(full_source, abs_offset),
                    evidence=f"Phát hiện reset state không kèm autosave: `{_line_excerpt(full_source, abs_offset)}`.",
                    evidence_source=canonical_target,
                    evidence_type="AST",
                    impact="Người dùng có thể mất toàn bộ nội dung vừa nhập nếu gặp lỗi mạng hoặc lỗi xác thực.",
                    risk_level="Medium",
                    verification_status="SUSPECTED",
                ))
            elif persistence_match:
                abs_offset = scope_offset + persistence_match.start()
                findings.append(self._build_finding(
                    finding_id="GUARD-QUICK-001",
                    group_key="DATA_LOSS",
                    description="Form có cơ chế lưu nháp hoặc chặn reload mặc định để bảo vệ dữ liệu nhập.",
                    file_ref=file_ref,
                    canonical_target=canonical_target,
                    line_number=_line_number_for_offset(full_source, abs_offset),
                    evidence=f"Phát hiện chốt bảo vệ state: `{_line_excerpt(full_source, abs_offset)}`.",
                    evidence_source=canonical_target,
                    evidence_type="AST",
                    impact="Dữ liệu người dùng được bảo vệ an toàn.",
                    risk_level="Low",
                    verification_status="CONFIRMED_GUARD",
                ))
            else:
                findings.append(self._build_finding(
                    finding_id="GUARD-QUICK-001",
                    group_key="DATA_LOSS",
                    description="Chưa đủ bằng chứng AST về cơ chế lưu trữ input khi gặp lỗi.",
                    file_ref=file_ref,
                    canonical_target=canonical_target,
                    line_number=None,
                    evidence="Có ngữ cảnh form nhưng không thấy cơ chế persistence hoặc reset tường minh.",
                    evidence_source=canonical_target,
                    evidence_type="NONE",
                    impact="Cần kiểm chứng thủ công.",
                    risk_level="Low",
                    verification_status="NOT_VERIFIED",
                ))
        else:
            findings.append(self._build_finding(
                finding_id="NA-QUICK-001",
                group_key="DATA_LOSS",
                description="Không áp dụng cho hàm/service không trực tiếp quản lý form nhập liệu.",
                file_ref=file_ref,
                canonical_target=canonical_target,
                line_number=None,
                evidence="N/A: Khối mã mục tiêu không chứa form hoặc state nhập liệu UI.",
                evidence_source=canonical_target,
                evidence_type="NONE",
                impact="Không có rủi ro mất dữ liệu form.",
                risk_level="Low",
                verification_status="NOT_APPLICABLE",
            ))

        # Nhóm 2 — Thao tác trùng lặp (DUPLICATE_ACTION)
        action_ctx = re.search(
            r'(?:onClick|onSubmit|addEventListener\s*\(\s*[\'"](?:click|submit)[\'"]|<button\b|\b(?:create|submit|checkout|pay|transfer|charge|place|post)[A-Z]\w*\b)',
            scoped_source,
        )
        if action_ctx:
            dup_guard = re.search(
                r'\b(?:disabled|debounce|throttle|isSubmitting|isLoading|submitting|inFlight|idempotencyKey|idempotency|dedup|mutex|lock)\b',
                scoped_source,
                re.IGNORECASE,
            )
            if dup_guard:
                abs_offset = scope_offset + dup_guard.start()
                findings.append(self._build_finding(
                    finding_id="GUARD-QUICK-002",
                    group_key="DUPLICATE_ACTION",
                    description="Thao tác gửi yêu cầu có cơ chế khóa/chống trùng lặp (disabled, debounce hoặc idempotency).",
                    file_ref=file_ref,
                    canonical_target=canonical_target,
                    line_number=_line_number_for_offset(full_source, abs_offset),
                    evidence=f"Phát hiện cơ chế chống gửi trùng: `{_line_excerpt(full_source, abs_offset)}`.",
                    evidence_source=canonical_target,
                    evidence_type="AST",
                    impact="Bảo vệ chống gửi giao dịch hoặc bản ghi trùng lặp.",
                    risk_level="Low",
                    verification_status="CONFIRMED_GUARD",
                ))
            else:
                abs_offset = scope_offset + action_ctx.start()
                findings.append(self._build_finding(
                    finding_id="GAP-QUICK-002",
                    group_key="DUPLICATE_ACTION",
                    description="Chưa thấy chốt chặn debounce, disable nút hoặc idempotency khi gửi thao tác tạo/thanh toán.",
                    file_ref=file_ref,
                    canonical_target=canonical_target,
                    line_number=_line_number_for_offset(full_source, abs_offset),
                    evidence=f"Hàm/sự kiện `{action_ctx.group(0)}` không có cờ isSubmitting, debounce hay idempotency guard.",
                    evidence_source=canonical_target,
                    evidence_type="AST",
                    impact="Người dùng có thể click đúp hoặc gửi trùng gây phát sinh nhiều bản ghi hoặc giao dịch lặp.",
                    risk_level="High",
                    verification_status="SUSPECTED",
                ))
        else:
            findings.append(self._build_finding(
                finding_id="NA-QUICK-002",
                group_key="DUPLICATE_ACTION",
                description="Không có tương tác gửi yêu cầu hoặc mutation cần chống thao tác trùng trong phạm vi mục tiêu.",
                file_ref=file_ref,
                canonical_target=canonical_target,
                line_number=None,
                evidence="N/A: Không phát hiện trigger UI hoặc mutation gửi yêu cầu.",
                evidence_source=canonical_target,
                evidence_type="NONE",
                impact="Không có rủi ro thao tác trùng.",
                risk_level="Low",
                verification_status="NOT_APPLICABLE",
            ))

        # Nhóm 3 — Loading và phục hồi sau lỗi (ASYNC_RECOVERY)
        async_ctx = re.search(
            r'\b(?:async|await|Promise|fetch|axios|XMLHttpRequest|spinner|isLoading|setLoading|loading)\b|\.then\s*\(',
            scoped_source,
            re.IGNORECASE,
        )
        if async_ctx:
            non_empty_catch_source = re.sub(r'catch\s*(?:\([^)]*\))?\s*\{\s*(?://[^\n]*\s*)?\}', '', scoped_source)
            recovery_match = re.search(r'(?:\b(?:catch|finally)\b|\.catch\s*\()', non_empty_catch_source)
            if not recovery_match:
                abs_offset = scope_offset + async_ctx.start()
                findings.append(self._build_finding(
                    finding_id="GAP-QUICK-003",
                    group_key="ASYNC_RECOVERY",
                    description="Luồng bất đồng bộ/loading thiếu khối catch hoặc finally; UI có nguy cơ kẹt loading khi gặp lỗi runtime.",
                    file_ref=file_ref,
                    canonical_target=canonical_target,
                    line_number=_line_number_for_offset(full_source, abs_offset),
                    evidence=f"Phát hiện thao tác bất đồng bộ/loading không có catch/finally: `{_line_excerpt(full_source, abs_offset)}`.",
                    evidence_source=canonical_target,
                    evidence_type="AST",
                    impact="Màn hình hoặc nút thao tác có thể bị đóng băng ở trạng thái loading khi request lỗi.",
                    risk_level="High",
                    verification_status="SUSPECTED",
                ))
            else:
                abs_offset = scope_offset + recovery_match.start()
                findings.append(self._build_finding(
                    finding_id="GUARD-QUICK-003",
                    group_key="ASYNC_RECOVERY",
                    description="Luồng bất đồng bộ có khối catch/finally để xử lý lỗi và phục hồi trạng thái.",
                    file_ref=file_ref,
                    canonical_target=canonical_target,
                    line_number=_line_number_for_offset(full_source, abs_offset),
                    evidence=f"Phát hiện khối phục hồi lỗi bất đồng bộ: `{_line_excerpt(full_source, abs_offset)}`.",
                    evidence_source=canonical_target,
                    evidence_type="AST",
                    impact="Trải nghiệm mượt mà, phục hồi an toàn sau sự cố.",
                    risk_level="Low",
                    verification_status="CONFIRMED_GUARD",
                ))
        else:
            findings.append(self._build_finding(
                finding_id="NA-QUICK-003",
                group_key="ASYNC_RECOVERY",
                description="Không có thao tác bất đồng bộ hoặc trạng thái loading trong phạm vi mục tiêu.",
                file_ref=file_ref,
                canonical_target=canonical_target,
                line_number=None,
                evidence="N/A: Không chứa luồng bất đồng bộ hay trạng thái chờ.",
                evidence_source=canonical_target,
                evidence_type="NONE",
                impact="Không có rủi ro kẹt loading.",
                risk_level="Low",
                verification_status="NOT_APPLICABLE",
            ))

        # Nhóm 4 — Xử lý lỗi và hợp đồng API (ERROR_CONTRACT)
        has_contract_context = bool(re.search(r'\b(?:function|def|class|=>)\b', scoped_source))
        is_pure_constant = bool(
            "export const" in scoped_source
            and "function" not in scoped_source
            and "=>" not in scoped_source
            and "(" not in scoped_source
        )
        if has_contract_context and not is_pure_constant:
            silent_2xx_match = re.search(
                r'if\s*\((?:[^()]|\([^)]*\))*?(?:<\s*0|<=\s*0|\b(?:invalid|negative|NaN|malformed)\b)(?:[^()]|\([^)]*\))*?\)\s*(?:\{[^}]{0,350}?|[^{;\n]{0,200}?)(?:status\s*[:=]\s*2\d\d|\.status\(\s*2\d\d\s*\))',
                scoped_source,
                re.DOTALL | re.IGNORECASE,
            )
            empty_catch_match = re.search(
                r'catch\s*(?:\([^)]*\))?\s*\{\s*(?://[^\n]*\s*)?\}',
                scoped_source,
            )
            if silent_2xx_match or empty_catch_match:
                matched = silent_2xx_match or empty_catch_match
                abs_offset = scope_offset + matched.start()
                desc = (
                    "Lỗ hổng hợp đồng API: Nhánh kiểm tra dữ liệu âm/không hợp lệ vẫn âm thầm trả về HTTP 2xx thay vì từ chối."
                    if silent_2xx_match
                    else "Lỗ hổng xử lý lỗi: Khối catch rỗng nuốt ngoại lệ mà không báo lỗi hoặc khôi phục."
                )
                findings.append(self._build_finding(
                    finding_id="GAP-QUICK-004",
                    group_key="ERROR_CONTRACT",
                    description=desc,
                    file_ref=file_ref,
                    canonical_target=canonical_target,
                    line_number=_line_number_for_offset(full_source, abs_offset),
                    evidence=f"AST phát hiện điểm bất thường hợp đồng/lỗi: `{_line_excerpt(full_source, abs_offset)}`.",
                    evidence_source=canonical_target,
                    evidence_type="AST",
                    impact="Lọt lưới bảo mật tầng API hoặc nuốt lỗi âm thầm, gây sai lệch dữ liệu nghiệp vụ.",
                    risk_level="High",
                    verification_status="SUSPECTED",
                ))
            else:
                defensive_guard = re.search(
                    r'\b(?:throw\s+new\s+Error|throw\b|raise\b|reject\(|assert\b|HttpException|BadRequest)\b|(?:status\s*[:=]\s*4\d\d|\.status\(\s*4\d\d\s*\))',
                    scoped_source,
                )
                if defensive_guard:
                    abs_offset = scope_offset + defensive_guard.start()
                    findings.append(self._build_finding(
                        finding_id="GUARD-QUICK-004",
                        group_key="ERROR_CONTRACT",
                        description="Mã nguồn có chốt chặn từ chối dữ liệu không hợp lệ bằng exception hoặc HTTP 4xx.",
                        file_ref=file_ref,
                        canonical_target=canonical_target,
                        line_number=_line_number_for_offset(full_source, abs_offset),
                        evidence=f"AST trích xuất chốt chặn hợp đồng: `{_line_excerpt(full_source, abs_offset)}`.",
                        evidence_source=canonical_target,
                        evidence_type="AST",
                        impact="Dữ liệu backend toàn vẹn, hợp đồng API rõ ràng.",
                        risk_level="Low",
                        verification_status="CONFIRMED_GUARD",
                    ))
                else:
                    findings.append(self._build_finding(
                        finding_id="GUARD-QUICK-004",
                        group_key="ERROR_CONTRACT",
                        description="Chưa đủ bằng chứng AST xác thực chốt chặn từ chối đầu vào sai ở API.",
                        file_ref=file_ref,
                        canonical_target=canonical_target,
                        line_number=None,
                        evidence="Không thấy exception/throw/HTTP 4xx tường minh trong khối mã mục tiêu.",
                        evidence_source=canonical_target,
                        evidence_type="NONE",
                        impact="Cần kiểm chứng bằng API test.",
                        risk_level="Low",
                        verification_status="NOT_VERIFIED",
                    ))
        else:
            findings.append(self._build_finding(
                finding_id="NA-QUICK-004",
                group_key="ERROR_CONTRACT",
                description="Không áp dụng kiểm tra hợp đồng API cho hằng số hoặc module phi xử lý dữ liệu.",
                file_ref=file_ref,
                canonical_target=canonical_target,
                line_number=None,
                evidence="N/A: File không chứa hàm xử lý hợp đồng dữ liệu hoặc API.",
                evidence_source=canonical_target,
                evidence_type="NONE",
                impact="Không có rủi ro hợp đồng API.",
                risk_level="Low",
                verification_status="NOT_APPLICABLE",
            ))

        # Nhóm 5 — Logic nghiệp vụ tiềm ẩn (HIDDEN_LOGIC)
        exported_symbols = _extract_exported_symbols(full_source)
        if exported_symbols:
            if not spec_content:
                findings.append(self._build_finding(
                    finding_id="GUARD-QUICK-005",
                    group_key="HIDDEN_LOGIC",
                    description="Chưa đối chiếu được logic nghiệp vụ do thiếu tài liệu đặc tả spec.",
                    file_ref=file_ref,
                    canonical_target=canonical_target,
                    line_number=None,
                    evidence="Vắng mặt tài liệu đặc tả để đối chiếu danh sách hàm nghiệp vụ.",
                    evidence_source=canonical_target,
                    evidence_type="NONE",
                    impact="Cần cung cấp tài liệu spec để xác thực tính toàn vẹn nghiệp vụ.",
                    risk_level="Low",
                    verification_status="NOT_VERIFIED",
                ))
            else:
                spec_lower = spec_content.lower()
                undocumented: List[Tuple[str, int]] = []
                for sym_name, sym_offset in exported_symbols:
                    tokens = _extract_domain_tokens(sym_name)
                    if tokens and not any(tok in spec_lower for tok in tokens):
                        undocumented.append((sym_name, _line_number_for_offset(full_source, sym_offset)))

                if undocumented:
                    sym_names = ", ".join(name for name, _ in undocumented)
                    first_name, first_line = undocumented[0]
                    findings.append(self._build_finding(
                        finding_id="GAP-QUICK-005",
                        group_key="HIDDEN_LOGIC",
                        description=f"Điểm mù nghiệp vụ: Hàm export `{sym_names}` xuất hiện trong mã nguồn nhưng từ khóa miền nghiệp vụ không có trong tài liệu đặc tả.",
                        file_ref=file_ref,
                        canonical_target=canonical_target,
                        line_number=first_line,
                        evidence=f"Exported symbol `{first_name}` (dòng {first_line}) không tìm thấy trong `{spec_path or 'spec.md'}`.",
                        evidence_source=str(spec_path or "spec.md"),
                        evidence_type="SPEC",
                        impact="Tính năng ngầm chưa được mô tả trong spec, dễ gây lệch kỳ vọng giữa BA/PO và mã nguồn thực tế.",
                        risk_level="Medium",
                        verification_status="SUSPECTED",
                    ))
                else:
                    findings.append(self._build_finding(
                        finding_id="GUARD-QUICK-005",
                        group_key="HIDDEN_LOGIC",
                        description="Đối chiếu từ khóa các hàm export khớp với tài liệu spec (chưa kiểm chứng ngữ nghĩa sâu).",
                        file_ref=file_ref,
                        canonical_target=canonical_target,
                        line_number=None,
                        evidence=f"Đã đối chiếu {len(exported_symbols)} hàm export với `{spec_path or 'spec.md'}` ở mức từ khóa tên hàm; cần review ngữ nghĩa để xác nhận toàn phần.",
                        evidence_source=str(spec_path or "spec.md"),
                        evidence_type="SPEC",
                        impact="Cần đối chiếu chi tiết rule nghiệp vụ nếu muốn xác nhận 100%.",
                        risk_level="Low",
                        verification_status="NOT_VERIFIED",
                    ))
        else:
            findings.append(self._build_finding(
                finding_id="NA-QUICK-005",
                group_key="HIDDEN_LOGIC",
                description="Không có hàm nghiệp vụ export cần đối chiếu với tài liệu đặc tả.",
                file_ref=file_ref,
                canonical_target=canonical_target,
                line_number=None,
                evidence="N/A: File không chứa hàm thực thi logic nghiệp vụ export.",
                evidence_source=canonical_target,
                evidence_type="NONE",
                impact="Không có rủi ro logic ẩn.",
                risk_level="Low",
                verification_status="NOT_APPLICABLE",
            ))

        self.findings = findings

    # --------------------------------------------------------------------------
    # Step 3: Targeted Empirical Verification
    # --------------------------------------------------------------------------
    def _discover_repro_spec(self, group_key: str, target_file: str) -> Optional[Path]:
        """
        Locate a matching Playwright reproduction spec dynamically by module/file stem and friction group.
        Returns None when no suitable spec exists.
        """
        if group_key in self._repro_spec_map:
            explicit = Path(self._repro_spec_map[group_key])
            if not explicit.is_absolute():
                explicit = (
                    self.workspace_root / explicit
                    if (self.workspace_root / explicit).exists()
                    else PROJECT_ROOT / explicit
                )
            return explicit if explicit.exists() and explicit.is_file() else None

        target_norm = target_file.replace("\\", "/")
        stem = Path(target_norm).stem.lower() if target_norm else ""
        if not stem or stem in ("unknown_file", "n/a"):
            stem = self.module_name.lower()

        search_dirs = [
            self.workspace_root / "tests" / "repro",
            PROJECT_ROOT / "tests" / "repro",
        ]
        if "tests/fixtures/" in target_norm:
            search_dirs.append(PROJECT_ROOT / "tests" / "fixtures" / "browser")

        group_tokens = _GROUP_SPEC_KEYWORDS.get(group_key, ())
        for sdir in search_dirs:
            if not sdir.exists() or not sdir.is_dir():
                continue
            candidates = sorted(
                list(sdir.glob("*.spec.js")) + list(sdir.glob("*.spec.ts"))
            )
            for cand in candidates:
                cname = cand.name.lower()
                if "guard" in cname or "happy" in cname:
                    continue
                if "repro" not in cname:
                    continue
                if stem not in cname and self.module_name.lower() not in cname:
                    continue
                if group_tokens and not any(tok in cname for tok in group_tokens):
                    continue
                return cand
        return None

    def _run_playwright_spec(self, spec_path: Path, timeout_sec: int) -> Tuple[Optional[int], str]:
        """Execute a single Playwright spec file using npx without shell interpolation."""
        npx_bin = shutil.which("npx")
        if not npx_bin:
            return None, "Không tìm thấy npx trong PATH."

        if spec_path.is_relative_to(PROJECT_ROOT):
            run_cwd = PROJECT_ROOT
            spec_arg = spec_path.relative_to(PROJECT_ROOT).as_posix()
        elif spec_path.is_relative_to(self.workspace_root):
            run_cwd = self.workspace_root
            spec_arg = spec_path.relative_to(self.workspace_root).as_posix()
        else:
            run_cwd = spec_path.parent
            spec_arg = str(spec_path)

        try:
            res = subprocess.run(
                [npx_bin, "playwright", "test", spec_arg],
                shell=False,
                capture_output=True,
                text=True,
                cwd=str(run_cwd),
                timeout=max(1, min(timeout_sec, 25)),
                stdin=subprocess.DEVNULL,
            )
            combined_out = (res.stdout or "") + "\n" + (res.stderr or "")
            if res.returncode == 0 and re.search(r"\b0 passed\b|no tests found", combined_out, re.IGNORECASE):
                return -2, spec_arg
            return res.returncode, spec_arg
        except (OSError, subprocess.SubprocessError) as exc:
            logger.warning("Playwright execution error for %s: %s", spec_arg, exc)
            return None, spec_arg

    def _step_3_empirical_verification(self) -> None:
        """
        Pick 1-2 highest-risk hypotheses and verify live via Playwright CLI when a repro spec exists.
        Enforces Production Safety Gate and strict timeout budget compliance.
        """
        allowed, msg = self.state_mgr.check_mutation_allowed()
        if not allowed:
            logger.warning("Production Safety Gate halted live verification: %s", msg)
            for f in self.findings:
                if f["verification_status"] == "SUSPECTED":
                    f["verification_status"] = "NOT_VERIFIED"
                    f["evidence"] += f" (Kiểm chứng bị chặn bởi Production Safety Gate: {msg})"
            self.state_mgr.transition("BLOCKED", note=f"Production Safety Gate: {msg}")
            return

        self.state_mgr.transition("RUNTIME_INVESTIGATION", note="Empirically verifying high-risk friction hypotheses")

        risk_rank = {"High": 0, "Medium": 1}
        high_risk_items = sorted(
            [
                f
                for f in self.findings
                if f.get("risk_level") in ("High", "Medium") and f.get("verification_status") == "SUSPECTED"
            ],
            key=lambda item: risk_rank.get(str(item.get("risk_level")), 2),
        )

        remaining = self.timeout_budget_sec - (time.perf_counter() - self._audit_start)
        if remaining <= 0.1:
            if high_risk_items:
                self._budget_exceeded = True
            for item in high_risk_items:
                item["verification_status"] = "NOT_VERIFIED"
                item["evidence"] += " (Vượt ngân sách thời gian — timeout budget exceeded; chưa chạy kiểm chứng thực tế.)"
            return

        target_file = str(self.discovery_metadata.get("file", ""))
        for item in high_risk_items[:2]:
            remaining = self.timeout_budget_sec - (time.perf_counter() - self._audit_start)
            if remaining <= 0.5:
                self._budget_exceeded = True
                item["verification_status"] = "NOT_VERIFIED"
                item["evidence"] += " (Vượt ngân sách thời gian — timeout budget exceeded.)"
                continue

            spec_path = self._discover_repro_spec(item["group_key"], target_file)
            if not spec_path:
                item["verification_status"] = "SUSPECTED"
                item["evidence_type"] = "AST"
                continue

            exit_code, spec_rel = self._run_playwright_spec(spec_path, int(min(remaining, 25)))
            if exit_code == 0:
                item["verification_status"] = "CONFIRMED_BUG"
                item["evidence_type"] = "RUNTIME"
                item["evidence_source"] = spec_rel
                item["evidence"] = f"Playwright CLI xác nhận lỗi (exit code 0) qua `{spec_rel}`."
                self.repro_scripts.append(spec_rel)
            else:
                item["verification_status"] = "NOT_VERIFIED"
                item["evidence_type"] = "RUNTIME"
                item["evidence_source"] = spec_rel
                if exit_code == -2:
                    item["evidence"] = f"Playwright CLI `{spec_rel}` không có test thực thi (0 passed / skipped) — chưa thể xác nhận lỗi."
                elif exit_code is None:
                    item["evidence"] = f"Playwright CLI `{spec_rel}` lỗi thực thi hoặc quá thời gian (timeout)."
                else:
                    item["evidence"] = f"Playwright CLI trả về exit code {exit_code} qua `{spec_rel}` — chưa xác nhận được lỗi."

    # --------------------------------------------------------------------------
    # Step 4: Executive QA Flash Report
    # --------------------------------------------------------------------------
    def _step_4_generate_report(self) -> None:
        """
        Compile the concise Vietnamese Markdown report following Sections A, B, C, D.
        Does NOT export Excel.
        """
        env_tier = self.state_mgr.get_field("environment.tier") or "local"
        env_url = self.state_mgr.get_field("environment.base_url") or "local filesystem"
        disc_status = "HOÀN TẤT" if self.discovery_complete else "THIẾU DỮ LIỆU (DISCOVERY_INCOMPLETE)"

        confirmed_bugs = [f for f in self.findings if f.get("verification_status") == "CONFIRMED_BUG"]

        report_lines = [
            f"# BÁO CÁO NHANH: FAST-TRACK QA AUDIT V2 — {self.module_name.upper()}",
            "",
            "## A. TỔNG QUAN",
            f"- **Phân hệ / Module:** `{self.module_name}`",
            f"- **Phạm vi phân tích:** `{self.discovery_metadata.get('file', 'N/A')}` (Độ sâu: `depth={self.discovery_metadata.get('depth', 1)}`)",
            f"- **Môi trường kiểm thử:** `{env_tier.upper()}` (`{env_url}`)",
            f"- **Mức độ hoàn chỉnh Discovery:** `{disc_status}`",
            "- **Thời gian thực thi chi tiết:**",
            f"  * Đọc mã nguồn (Code Discovery): `{self.timings['discovery']:.2f}s` (Ngân sách: 10s)",
            f"  * Phân tích điểm bất cập (Gap Analysis): `{self.timings['gap_analysis']:.2f}s` (Ngân sách: 15s)",
            f"  * Kiểm chứng thực tế (CLI Verification): `{self.timings['verification']:.2f}s` (Ngân sách: 25s)",
            f"  * Tạo báo cáo (Reporting): `{self.timings['reporting']:.2f}s` (Ngân sách: 10s)",
            f"  * ⏱️ **Tổng thời gian thực thi:** `{self.timings['total']:.2f}s` (Mục tiêu: $\\le 60s$)",
            "",
            "## B. BẢNG PHÂN TÍCH 5 NHÓM ĐIỂM BẤT CẬP & GÂY ỨC CHẾ",
            "",
        ]

        if not self.discovery_complete:
            reason = self.discovery_metadata.get("reason", "Không tìm thấy mã nguồn mục tiêu.")
            report_lines.extend([
                f"> [!WARNING] **DỪNG DO THIẾU NGUỒN (DISCOVERY_INCOMPLETE):** {reason}",
                "> Không tiến hành suy đoán phân tích 5 nhóm hay kiểm chứng thực nghiệm khi chưa đọc được mã nguồn hợp lệ.",
                "",
                "## C. BẰNG CHỨNG THỰC NGHIỆM (EMPIRICAL PROOF)",
                "- *Không thể thực hiện kiểm chứng do Step 1 dừng ở trạng thái `DISCOVERY_INCOMPLETE`.*",
                "",
                "## D. ĐỀ XUẤT XỬ LÝ & LỆNH CHẠY LẠI",
                "- Kiểm tra lại đường dẫn file `--target` hoặc tên symbol `--symbol`, đồng thời đồng bộ lại CodeGraph index (`codegraph sync`) trước khi chạy lại.",
            ])
        else:
            report_lines.extend([
                "| Nhóm kiểm tra | Kết quả chẩn đoán | Mức độ rủi ro | Trạng thái xác minh | Tóm tắt phát hiện |",
                "| :--- | :--- | :---: | :---: | :--- |",
            ])

            status_badges = {
                "CONFIRMED_BUG": "🔴 LỖI ĐÃ XÁC NHẬN",
                "CONFIRMED_GUARD": "🟢 PHÒNG THỦ TỐT",
                "SUSPECTED": "🟡 NGHI NGỜ",
                "NOT_VERIFIED": "⚪ CHƯA KIỂM CHỨNG",
                "NOT_APPLICABLE": "➖ KHÔNG ÁP DỤNG",
            }

            for f in self.findings:
                st = status_badges.get(f["verification_status"], f["verification_status"])
                report_lines.append(
                    f"| **{f['group_title']}** | {st} | **{f['risk_level']}** | `{f['verification_status']}` | {f['description']} |"
                )

            report_lines.extend([
                "",
                "## C. BẰNG CHỨNG THỰC NGHIỆM (EMPIRICAL PROOF)",
            ])

            if confirmed_bugs:
                for b in confirmed_bugs:
                    report_lines.extend([
                        f"### 💥 {b['id']}: {b['group_title']} ({b['risk_level']} Risk)",
                        f"- **Vị trí mã nguồn:** `{b['file_path']}` (Dòng: {b.get('line_number') or 'N/A'})",
                        f"- **Bằng chứng xác thực:** {b['evidence']}",
                        f"- **Tác động người dùng:** {b['impact']}",
                    ])
            else:
                report_lines.append("- *Không phát hiện lỗi nghiêm trọng nào được xác nhận trong phạm vi kiểm tra hiện tại.*")
                report_lines.append("> [!NOTE] Lưu ý: Kết quả trên dựa trên phạm vi kiểm tra có giới hạn của Quick mode, không đồng nghĩa hệ thống hoàn toàn không có lỗi.")

            if self.repro_scripts:
                report_lines.extend([
                    "",
                    "**Kịch bản tái hiện lỗi (Playwright Repro Specs):**",
                ])
                for s in self.repro_scripts:
                    report_lines.append(f"- 📄 `{s}`")

            if self.guard_scripts:
                report_lines.extend([
                    "",
                    "**Kịch bản bảo vệ hồi quy (Regression Guards):**",
                ])
                for g in self.guard_scripts:
                    report_lines.append(f"- 🛡️ `{g}`")

            report_lines.extend([
                "",
                "## D. ĐỀ XUẤT XỬ LÝ & LỆNH CHẠY LẠI",
            ])

            if confirmed_bugs:
                for idx, b in enumerate(confirmed_bugs, start=1):
                    remediation = REMEDIATION_BY_GROUP.get(
                        b["group_key"],
                        "Rà soát và bổ sung kiểm tra điều kiện biên cũng như xử lý lỗi ở mã nguồn mục tiêu.",
                    )
                    report_lines.extend([
                        f"#### {idx}. Khắc phục {b['id']} ({b['group_title']}):",
                        f"- **File cần sửa:** `{b['file_path']}` (Dòng: {b.get('line_number') or 'N/A'})",
                        f"- **Hướng khắc phục đề xuất:** {remediation}",
                    ])
            else:
                report_lines.append("- Duy trì các chốt chặn phòng thủ hiện tại và tiếp tục kiểm chứng các mục `SUSPECTED`/`NOT_VERIFIED` nếu cần.")

            if self.repro_scripts:
                report_lines.extend([
                    "",
                    "**Lệnh 1-click chạy lại kiểm chứng tại Terminal:**",
                    "```bash",
                ])
                for s in self.repro_scripts:
                    report_lines.append(f"npx playwright test {s}")
                report_lines.append("```")

        self.report_markdown = "\n".join(report_lines)

        # Persist report file in state artifacts
        report_file = self.workspace_root / f"{self.module_name}-quick-audit.md"
        try:
            report_file.write_text(self.report_markdown, encoding="utf-8")
            self.report_path = report_file
            self.state_mgr.set_artifact("quick_audit_report", str(report_file))
        except OSError as ex:
            logger.warning("Could not persist report file to disk: %s", ex)

        # Only transition to COMPLETED if not already BLOCKED, DISCOVERY_INCOMPLETE, or budget-exhausted
        current_st = self.state_mgr.get_field("current_state")
        if current_st not in ("BLOCKED", "DISCOVERY_INCOMPLETE"):
            if getattr(self, "_budget_exceeded", False):
                self.state_mgr.transition("BLOCKED", note="Fast-Track QA Audit paused: timeout budget exceeded before live verification completed")
            else:
                self.state_mgr.transition("COMPLETED", note="Fast-Track QA Audit completed with executive report")


def _safe_print(text: str, stream: Optional[Any] = None) -> None:
    """Print text safely even on strict/non-reconfigurable narrow-encoding streams."""
    target_stream = sys.stdout if stream is None else stream
    try:
        print(text, file=target_stream)
    except UnicodeEncodeError:
        enc = getattr(target_stream, "encoding", None) or "ascii"
        try:
            safe_text = text.encode(enc, errors="replace").decode(enc, errors="replace")
        except LookupError:
            safe_text = text.encode("ascii", errors="replace").decode("ascii", errors="replace")
        print(safe_text, file=target_stream)


def run_quick_audit_cli() -> None:
    """CLI entry point for running Fast-Track QA Audit against any target workspace."""
    import argparse

    parser = argparse.ArgumentParser(description="Fast-Track QA Audit v2 Runner")
    parser.add_argument("--module", required=True, help="Module name to audit")
    parser.add_argument("--target", required=True, help="Target source file path")
    parser.add_argument("--symbol", default=None, help="Optional target function/symbol name")
    parser.add_argument("--spec", default=None, help="Optional specification markdown file")
    parser.add_argument("--workspace", default=".", help="Workspace root directory (default: current directory)")
    parser.add_argument("--base-url", default="http://localhost:3000", help="Base URL for safety gate & live checks")
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Print a concise ~5-line summary instead of the full Markdown report",
    )
    args = parser.parse_args()

    ws_root = Path(args.workspace).resolve()
    effective_target = args.target
    if not Path(args.target).is_absolute() and not (ws_root / args.target).exists():
        src_root = resolve_source_root(None, ws_root)
        if (src_root / args.target).exists():
            effective_target = str((src_root / args.target).resolve())

    auditor = FastTrackQAAuditor(
        workspace_root=ws_root,
        module_name=args.module,
        base_url=args.base_url,
    )
    result = auditor.run_audit(
        target_path=effective_target,
        target_symbol=args.symbol,
        spec_path=args.spec,
    )
    if args.compact:
        counts = {
            status: sum(1 for item in result["findings"] if item.get("verification_status") == status)
            for status in ("CONFIRMED_BUG", "CONFIRMED_GUARD", "SUSPECTED")
        }
        fsm_state = auditor.state_mgr.get_field("current_state") or "UNKNOWN"
        report_path = result.get("report_path")
        _safe_print(f"[QA QUICK AUDIT] module={args.module} status={result['status']} state={fsm_state}")
        _safe_print(
            f"Findings: CONFIRMED_BUG={counts['CONFIRMED_BUG']} | "
            f"CONFIRMED_GUARD={counts['CONFIRMED_GUARD']} | SUSPECTED={counts['SUSPECTED']}"
        )
        _safe_print(f"Runtime: {result['timings']['total']:.2f}s | Repro scripts: {len(result['repro_scripts'])}")
        if report_path:
            _safe_print(f"Report: {report_path}")
            _safe_print("Next: Inspect the Markdown report file above for full details.")
        else:
            _safe_print("Report: [WARN] not written to disk")
            _safe_print("Next: Check write permissions/logs; Markdown report was not saved.")
    else:
        _safe_print(result["report"])


if __name__ == "__main__":
    run_quick_audit_cli()
