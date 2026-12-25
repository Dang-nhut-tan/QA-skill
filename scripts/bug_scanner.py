#!/usr/bin/env python3
"""
scripts/bug_scanner.py
Zero-token multi-file static defect & friction hotspot pre-scanner (`qa-agent scan-bugs`).
Detects high-signal real-world defect patterns (BUG-PAT-01..07) plus core friction hotspots
so agents inspect targeted L4 slices instead of reading entire source files blindly.
"""

import argparse
import json
import logging
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
for _p in (str(PLUGIN_ROOT), str(PLUGIN_ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from scripts.lint_test_code import _strip_line_comments
from scripts.workspace_config import resolve_source_root

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = frozenset({".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".py"})
SKIP_DIR_NAMES = frozenset({
    "node_modules", ".git", "dist", "build", ".next", ".turbo", ".codegraph",
    "__pycache__", ".venv", "venv", "coverage", "playwright-report", "test-results",
})
MAX_FILE_BYTES = 512 * 1024

_SEVERITY_RANK = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}

_INIT_COLLECTION_RE = re.compile(
    r"(?:const|let|var)\s*(?:\[\s*([A-Za-z_$]\w*)\s*(?:,\s*[A-Za-z_$]\w*)?\s*\]\s*=\s*(?:React\.)?useState\s*(?:<[^>]+>)?\s*\(\s*(?:\[\]|\{\})\s*\)"
    r"|([A-Za-z_$]\w*)\s*(?::[^=]+)?=\s*\[\s*\]\s*(?:;|$))"
)
_FORM_CMP_RE = re.compile(
    r"\b(?:data|form|values|body|payload|query)\.[A-Za-z_$]\w*\s*(?:<=|>=|<|>)\s*(?:data|form|values|body|payload|query)\.[A-Za-z_$]\w*"
)
_NUM_COERCE_RE = re.compile(r"\b(?:Number|parseFloat|parseInt|BigInt|bigint)\s*\(")
_SILENT_NEG_CLAMP_RE = re.compile(r"(?:Math\.max\s*\(\s*0\s*,|<\s*0\s*\?\s*0\b)")
_NUMERIC_FN_HINT_RE = re.compile(r"(?:price|amount|qty|quantity|total|toInt|parse|discount|cost|fee|balance)", re.IGNORECASE)
_API_DIR_HINT_RE = re.compile(r"(?:^|/)(?:services?|controllers?|routes?|api|backend)(?:/|$)", re.IGNORECASE)
_ERROR_GUARD_HINT_RE = re.compile(r"\b(?:400|422|Error|throw|BadRequest|HttpException)\b")

_PARTIAL_UPDATE_CTX_RE = re.compile(
    r"(?:\.(?:put|patch)\s*\(|(?:function|const|let|var)\s+(?:update|patch|edit)[A-Za-z0-9_$]*\b|async\s+(?:update|patch|edit)[A-Za-z0-9_$]*\s*\()",
    re.IGNORECASE,
)
_CLOBBER_FALLBACK_RE = re.compile(
    r"\b(?:body|data|payload|dto|input)\.(?:status|state|role|isActive|active|published|visible|isPublic)\s*"
    r"(?:\|\|\s*['\"][A-Za-z0-9_-]+['\"]|\?\?\s*(?:true|['\"](?:show|active|published|public|open)['\"]))"
)

_SCOPE_FILTER_RE = re.compile(
    r"where\s*:\s*\{[^}]{0,220}\b(?:userId|ownerId|operatorId|assignedToId|tenantId|organizationId|partnerId|authorId)\b",
    re.DOTALL,
)
_SCOPE_IDENT_RE = re.compile(
    r"\b(?:userId|ownerId|operatorId|assignedToId|tenantId|organizationId|partnerId|authorId|role|isAdmin|scopeWhere|checkOwner)\b"
)
_UNSCOPED_SINGLE_ID_RE = re.compile(
    r"(?:\.(?:findUnique|findFirst|update|delete)\s*\(\s*\{\s*where\s*:\s*\{\s*id\s*(?::|,|\})"
    r"|\.(?:findById|findByIdAndUpdate|findByIdAndDelete)\s*\()"
)

_DYNAMIC_ORDER_BY_RE = re.compile(r"\borderBy\s*:\s*\{\s*\[[^\]]+\]\s*:")
_ALLOWLIST_HINT_RE = re.compile(r"\b(?:allow\w*|valid\w*|includes\s*\(|new\s+Set\s*\()", re.IGNORECASE)
_DESTRUCTURE_FILTER_RE = re.compile(
    r"\b(?:const|let)\s*\{([^}]*)\}\s*=\s*(?:req\.query|query|params|searchParams)\b"
)
_FILTER_KEY_RE = re.compile(r"\b(q|search|keyword)\b")
_HARDCODED_LIMIT_RE = re.compile(r"\blimit\s*:\s*(?:50|100|200|500|1000|2000)\b")
_PAGINATION_HINT_RE = re.compile(r"\b(?:page|offset|cursor|Pagination|setPage|nextPage)\b")

_SET_LOADING_TRUE_RE = re.compile(
    r"(?:\bset(?:Is)?[A-Z]\w*(?:Submitting|Loading|Saving|Pending)\s*\(\s*true\s*\)"
    r"|\b(?:isSubmitting|isLoading|loading|submitting)\s*=\s*true\b)"
)
_IF_RETURN_RE = re.compile(r"\bif\s*\([^)]+\)\s*(?:\{[^}]{0,160}\breturn\b|[^{;\n]*\breturn\b)")

_SLUG_ASCII_RE = re.compile(r"\.replace\s*\(\s*/\[\^(?:a-z0-9|A-Z0-9)\]")
_CSV_JOIN_RE = re.compile(r"\.join\s*\(\s*['\"],['\"]\s*\)")

_FIND_ASSIGN_RE = re.compile(
    r"\b(?:const|let|var)\s+([A-Za-z_$]\w*)\s*=\s*[^;\n]+\.find\s*\([^;\n]+\)"
)

_FORM_RESET_RE = re.compile(r"\b(?:form\.reset\s*\(|reset\s*\(\s*\))")
_DRAFT_PERSIST_RE = re.compile(r"\b(?:localStorage|sessionStorage|draft|autoSave)\b", re.IGNORECASE)
_EMPTY_CATCH_RE = re.compile(r"\bcatch\s*(?:\([^)]*\))?\s*\{\s*\}")
_UI_GEOMETRY_HINT_RE = re.compile(
    r"\b(?:Math\.min\s*\(|left|top|right|bottom|width|height|offset[XY]?|scroll[XY]?|tile|zoom|canvas|frame(?:Left|Top)?|badge|rect|px)\b",
    re.IGNORECASE,
)

# BUG-PAT-08: Partial 4xx HTTP error check without !res.ok or 5xx guard before success UI path
_PARTIAL_4XX_RE = re.compile(
    r"(?:\b(?:res|response)\.status\s*>=\s*400\s*&&\s*(?:res|response)\.status\s*<\s*500\b|\b400\s*<=\s*(?:res|response)\.status\s*<\s*500\b)"
)
_FULL_HTTP_OK_GUARD_RE = re.compile(
    r"(?:!\s*(?:res|response)\.ok\b|\b(?:res|response)\.status\s*>=\s*500\b|\b(?:res|response)\.status\s*>\s*399\b|\b(?:res|response)\.status\s*>=\s*400\b(?!\s*&&))"
)
_SUCCESS_UI_RE = re.compile(r"""(?:['"]success['"]|\btoast\.success\b|\bshowBanner\s*\(\s*['"]success['"])""")

# BUG-PAT-09: Unchecked negative/zero quantity arithmetic & unit-vs-total balance asymmetry
_QTY_ARITH_RE = re.compile(r"(?:\*\s*(?:quantity|qty)\b|-=\s*(?:quantity|qty|total_cost|totalCost)\b)")
_QTY_POS_GUARD_RE = re.compile(
    r"(?:\b(?:quantity|qty)\s*(?:<=|<|>=|>)\s*[01]\b|\bMath\.max\s*\(\s*1\b|\bmin\s*=\s*1\b|\bgt\s*=\s*0\b|\bge\s*=\s*1\b|\bpositive\s*\(\s*\))"
)
_UNIT_BALANCE_CMP_RE = re.compile(
    r"""(?:\[["'](?:points|balance)["']\]|\.(?:points|balance))\s*<\s*[A-Za-z_$]\w*(?:\[["'](?:cost|price)["']\]|\.(?:cost|price))"""
)

# BUG-PAT-10: Stock/quota decrement without pre-mutation floor or expiry guard
_STOCK_DECREMENT_RE = re.compile(
    r"""(?:\[["'](?:stock|quota|inventory)["']\]|\.(?:stock|quota|inventory))\s*-="""
)
_STOCK_FLOOR_GUARD_RE = re.compile(
    r"""(?:\[["'](?:stock|quota|inventory)["']\]|\.(?:stock|quota|inventory))\s*(?:<=|<)"""
)
_EXPIRY_FIELD_RE = re.compile(r"""(?:["']expired["']|\.expired\b|\bexpiresAt\b|\bexpires_at\b)""")


def _excerpt(line: str, max_len: int = 90) -> str:
    trimmed = line.strip()
    if len(trimmed) > max_len:
        return trimmed[: max_len - 3] + "..."
    return trimmed


def _line_for_offset(text: str, offset: int) -> int:
    return text.count("\n", 0, max(0, offset)) + 1


def _add_finding(
    findings: List[Dict[str, Any]],
    seen: set,
    pattern_id: str,
    severity: str,
    file_label: str,
    line_no: int,
    message: str,
    snippet: str,
) -> None:
    key = (pattern_id, file_label, line_no)
    if key in seen:
        return
    seen.add(key)
    findings.append({
        "pattern_id": pattern_id,
        "severity": severity,
        "file": file_label,
        "line": line_no,
        "message": message,
        "snippet": _excerpt(snippet),
    })


def scan_source_text(source: str, file_label: str) -> List[Dict[str, Any]]:
    """Scan a single source string for BUG-PAT-01..07 and core friction hotspots."""
    if not source:
        return []
    is_python = file_label.lower().endswith(".py")
    raw_lines = source.splitlines()
    cleaned_lines: List[str] = []
    in_block = False
    for raw_line in raw_lines:
        clean_line, in_block = _strip_line_comments(raw_line, in_block, is_python=is_python)
        cleaned_lines.append(clean_line)
    cleaned_text = "\n".join(cleaned_lines)
    norm_label = file_label.replace("\\", "/")

    findings: List[Dict[str, Any]] = []
    seen = set()

    # BUG-PAT-01a: Truthy check on array/object initialized as [] or {}
    collection_vars = set()
    for m in _INIT_COLLECTION_RE.finditer(cleaned_text):
        var_name = m.group(1) or m.group(2)
        if var_name:
            collection_vars.add(var_name)
    for var_name in sorted(collection_vars):
        falsy_re = re.compile(rf"\bif\s*\(\s*!\s*{re.escape(var_name)}\b(?!\s*\.)")
        m_falsy = falsy_re.search(cleaned_text)
        if m_falsy:
            ln = _line_for_offset(cleaned_text, m_falsy.start())
            _add_finding(
                findings, seen, "BUG-PAT-01", "HIGH", norm_label, ln,
                f"Truthy check `!{var_name}` on []/{{}} state is always false (dead validation)",
                raw_lines[ln - 1] if 0 < ln <= len(raw_lines) else "",
            )

    # BUG-PAT-01b: Uncoerced relational comparison on form/payload fields
    for idx, line in enumerate(cleaned_lines, start=1):
        if _FORM_CMP_RE.search(line) and not _NUM_COERCE_RE.search(line):
            _add_finding(
                findings, seen, "BUG-PAT-01", "HIGH", norm_label, idx,
                "Relational comparison on form/payload fields without Number()/parseFloat()",
                raw_lines[idx - 1],
            )

    # BUG-PAT-01c: Silent clamping of negative numeric inputs to 0 in API/numeric helpers
    in_api_file = bool(_API_DIR_HINT_RE.search(norm_label))
    for m in _SILENT_NEG_CLAMP_RE.finditer(cleaned_text):
        ln = _line_for_offset(cleaned_text, m.start())
        ctx_start = max(0, ln - 8)
        ctx_end = min(len(cleaned_lines), ln + 4)
        ctx_block = "\n".join(cleaned_lines[ctx_start:ctx_end])
        expr_block = "\n".join(raw_lines[max(0, ln - 2) : min(len(raw_lines), ln + 1)])
        if _UI_GEOMETRY_HINT_RE.search(expr_block):
            continue
        if (in_api_file or _NUMERIC_FN_HINT_RE.search(ctx_block)) and not _ERROR_GUARD_HINT_RE.search(ctx_block):
            _add_finding(
                findings, seen, "BUG-PAT-01", "HIGH", norm_label, ln,
                "Silent clamping of negative value to 0 without HTTP 400/error rejection",
                raw_lines[ln - 1],
            )

    # BUG-PAT-02: Partial update state clobbering (PUT/PATCH default fallback)
    if _PARTIAL_UPDATE_CTX_RE.search(cleaned_text):
        for m in _CLOBBER_FALLBACK_RE.finditer(cleaned_text):
            ln = _line_for_offset(cleaned_text, m.start())
            win_start = max(0, ln - 25)
            win_text = "\n".join(cleaned_lines[win_start:ln])
            if _PARTIAL_UPDATE_CTX_RE.search(win_text):
                _add_finding(
                    findings, seen, "BUG-PAT-02", "HIGH", norm_label, ln,
                    "Partial update fallback default may overwrite existing status/flag",
                    raw_lines[ln - 1],
                )

    # BUG-PAT-03: IDOR & cross-endpoint scope asymmetry within same file
    if _SCOPE_FILTER_RE.search(cleaned_text):
        _fn_boundary_re = re.compile(
            r"\b(?:export\s+|async\s+)?function\b"
            r"|^\s*(?:(?:public|private|protected|static|async)\s+)*(?!if\b|for\b|while\b|switch\b|catch\b)[A-Za-z_$]\w*\s*\([^)]*\)\s*(?::\s*[^{=;]+)?\{"
            r"|=>\s*\{"
            r"|\bfindMany\b|\bfindAll\b"
        )
        for m in _UNSCOPED_SINGLE_ID_RE.finditer(cleaned_text):
            ln = _line_for_offset(cleaned_text, m.start())
            win_start = max(0, ln - 10)
            for back_idx in range(ln - 2, max(-1, ln - 11), -1):
                if _fn_boundary_re.search(cleaned_lines[back_idx]):
                    win_start = back_idx + 1
                    break
            win_end = min(len(cleaned_lines), ln + 6)
            window = "\n".join(cleaned_lines[win_start:win_end])
            if not _SCOPE_IDENT_RE.search(window):
                _add_finding(
                    findings, seen, "BUG-PAT-03", "HIGH", norm_label, ln,
                    "Single-record query/mutation lacks ownership/role scope present in list query",
                    raw_lines[ln - 1],
                )

    # BUG-PAT-04a: Dynamic ORM orderBy without allowlist
    for m in _DYNAMIC_ORDER_BY_RE.finditer(cleaned_text):
        ln = _line_for_offset(cleaned_text, m.start())
        above = "\n".join(cleaned_lines[max(0, ln - 13) : ln])
        if not _ALLOWLIST_HINT_RE.search(above):
            _add_finding(
                findings, seen, "BUG-PAT-04", "HIGH", norm_label, ln,
                "Dynamic orderBy key without nearby allowlist check (risk of HTTP 500)",
                raw_lines[ln - 1],
            )

    # BUG-PAT-04b: Destructured q/search/keyword never used in next 35 lines
    for m in _DESTRUCTURE_FILTER_RE.finditer(cleaned_text):
        ln = _line_for_offset(cleaned_text, m.start())
        keys = _FILTER_KEY_RE.findall(m.group(1))
        tail = "\n".join(cleaned_lines[ln : min(len(cleaned_lines), ln + 35)])
        for k in keys:
            if not re.search(rf"\b{re.escape(k)}\b", tail):
                _add_finding(
                    findings, seen, "BUG-PAT-04", "MEDIUM", norm_label, ln,
                    f"Destructured query filter '{k}' appears unused in following query logic",
                    raw_lines[ln - 1],
                )

    # BUG-PAT-04c: Hardcoded fetch limit in UI page/component without pagination
    is_ui_file = norm_label.lower().endswith((".jsx", ".tsx", ".vue")) or "/pages/" in f"/{norm_label.lower()}"
    if is_ui_file and not _PAGINATION_HINT_RE.search(cleaned_text):
        for m in _HARDCODED_LIMIT_RE.finditer(cleaned_text):
            ln = _line_for_offset(cleaned_text, m.start())
            _add_finding(
                findings, seen, "BUG-PAT-04", "MEDIUM", norm_label, ln,
                "Hardcoded list limit in UI without pagination controls (older records hidden)",
                raw_lines[ln - 1],
            )

    # BUG-PAT-05: Early-return loading lock before try/finally or reset
    for m in _SET_LOADING_TRUE_RE.finditer(cleaned_text):
        ln = _line_for_offset(cleaned_text, m.start())
        after_lines = cleaned_lines[ln : min(len(cleaned_lines), ln + 20)]
        after_block = "\n".join(after_lines)
        m_try = re.search(r"\btry\b", after_block)
        m_fin = re.search(r"\bfinally\b", after_block)
        try_pos = m_try.start() if m_try else -1
        finally_pos = m_fin.start() if m_fin else -1
        cutoff = len(after_block)
        for pos in (try_pos, finally_pos):
            if pos != -1 and pos < cutoff:
                cutoff = pos
        scan_slice = after_block[:cutoff]
        if_ret = _IF_RETURN_RE.search(scan_slice)
        if if_ret and "false" not in if_ret.group(0):
            ret_ln = ln + scan_slice.count("\n", 0, if_ret.start()) + 1
            _add_finding(
                findings, seen, "BUG-PAT-05", "HIGH", norm_label, ret_ln,
                "Early return after setting loading/submitting=true without resetting to false",
                raw_lines[ret_ln - 1] if 0 < ret_ln <= len(raw_lines) else "",
            )

    # BUG-PAT-06a: ASCII-only slug replace missing .normalize('NFD')
    if ".normalize(" not in cleaned_text:
        for m in _SLUG_ASCII_RE.finditer(cleaned_text):
            ln = _line_for_offset(cleaned_text, m.start())
            _add_finding(
                findings, seen, "BUG-PAT-06", "MEDIUM", norm_label, ln,
                "Slug regex strips non-ASCII chars without .normalize('NFD') (breaks Vietnamese text)",
                raw_lines[ln - 1],
            )

    # BUG-PAT-06b: Raw CSV join(',') without quote/formula escaping
    if re.search(r"\b(?:csv|exportcsv|export_csv)\b", cleaned_text, re.IGNORECASE):
        has_formula_guard = bool(
            re.search(
                r"""(?:/\^?\[[^\]]*(?:=[+\-@]|[+\-@]=)[^\]]*\]|startsWith\s*\(\s*['"][=+\-@]['"]|['"][=+\-@]['"]\s*,\s*['"][=+\-@]['"])""",
                cleaned_text,
            )
        )
        if not has_formula_guard:
            for m in _CSV_JOIN_RE.finditer(cleaned_text):
                ln = _line_for_offset(cleaned_text, m.start())
                _add_finding(
                    findings, seen, "BUG-PAT-06", "MEDIUM", norm_label, ln,
                    "CSV join(',') lacks RFC-4180 quote escaping and formula injection neutralization",
                    raw_lines[ln - 1],
                )

    # BUG-PAT-07: Unchecked .find() result dereferenced within 5 lines
    for m in _FIND_ASSIGN_RE.finditer(cleaned_text):
        var_name = m.group(1)
        ln = _line_for_offset(cleaned_text, m.start())
        next_slice = "\n".join(cleaned_lines[ln : min(len(cleaned_lines), ln + 5)])
        guard_re = re.compile(
            rf"(?:\b{re.escape(var_name)}\s*(?:\?\.|&&|===\s*undefined|!==\s*undefined|==\s*null|!=\s*null)"
            rf"|\bif\s*\(\s*!?\s*{re.escape(var_name)}\b)"
        )
        deref_re = re.compile(rf"\b{re.escape(var_name)}\.(?!\?)[A-Za-z_$]\w*")
        if deref_re.search(next_slice) and not guard_re.search(next_slice):
            _add_finding(
                findings, seen, "BUG-PAT-07", "MEDIUM", norm_label, ln,
                f"Result '{var_name}' of .find() dereferenced without null/undefined guard",
                raw_lines[ln - 1],
            )

    # BUG-PAT-08: Partial 4xx HTTP error check without !res.ok or 5xx guard before success UI path
    for m in _PARTIAL_4XX_RE.finditer(cleaned_text):
        ln = _line_for_offset(cleaned_text, m.start())
        tail_block = "\n".join(cleaned_lines[ln - 1 : min(len(cleaned_lines), ln + 15)])
        tail_after = "\n".join(cleaned_lines[ln : min(len(cleaned_lines), ln + 15)])
        if _SUCCESS_UI_RE.search(tail_block) and not _FULL_HTTP_OK_GUARD_RE.search(tail_after):
            _add_finding(
                findings, seen, "BUG-PAT-08", "HIGH", norm_label, ln,
                "HTTP handler checks only 4xx status without !res.ok or 5xx guard before success UI path",
                raw_lines[ln - 1],
            )

    # BUG-PAT-09: Unchecked negative/zero quantity arithmetic & unit-vs-total balance asymmetry
    _pat09_reported_lines: List[int] = []
    for m in _UNIT_BALANCE_CMP_RE.finditer(cleaned_text):
        ln = _line_for_offset(cleaned_text, m.start())
        tail_block = "\n".join(cleaned_lines[ln : min(len(cleaned_lines), ln + 12)])
        if re.search(r"\*\s*(?:quantity|qty)\b", tail_block) and "-=" in tail_block:
            _pat09_reported_lines.append(ln)
            _add_finding(
                findings, seen, "BUG-PAT-09", "HIGH", norm_label, ln,
                "Quantity/amount arithmetic or unit-vs-total balance check lacks >= 1 and total-cost guard",
                raw_lines[ln - 1],
            )
    if not _pat09_reported_lines:
        for m in _QTY_ARITH_RE.finditer(cleaned_text):
            ln = _line_for_offset(cleaned_text, m.start())
            win_block = "\n".join(cleaned_lines[max(0, ln - 25) : min(len(cleaned_lines), ln + 5)])
            if not _QTY_POS_GUARD_RE.search(win_block):
                _pat09_reported_lines.append(ln)
                _add_finding(
                    findings, seen, "BUG-PAT-09", "HIGH", norm_label, ln,
                    "Quantity/amount arithmetic or unit-vs-total balance check lacks >= 1 and total-cost guard",
                    raw_lines[ln - 1],
                )
                break

    # BUG-PAT-10: Stock/quota decrement without pre-mutation floor or expiry guard
    file_has_expiry = bool(_EXPIRY_FIELD_RE.search(cleaned_text))
    for m in _STOCK_DECREMENT_RE.finditer(cleaned_text):
        ln = _line_for_offset(cleaned_text, m.start())
        pre_block = "\n".join(cleaned_lines[max(0, ln - 30) : ln])
        missing_floor = not _STOCK_FLOOR_GUARD_RE.search(pre_block)
        missing_expiry = file_has_expiry and not _EXPIRY_FIELD_RE.search(pre_block)
        if missing_floor or missing_expiry:
            _add_finding(
                findings, seen, "BUG-PAT-10", "HIGH", norm_label, ln,
                "Inventory/stock decrement lacks pre-mutation stock floor or expiry check on server",
                raw_lines[ln - 1],
            )

    # FRIC-01: Form reset without persistence/draft guard (frontend UI files or explicit form.reset only)
    is_frontend_ui = not is_python and (
        norm_label.lower().endswith((".jsx", ".tsx", ".vue"))
        or bool(re.search(r"\bform\.reset\s*\(", cleaned_text))
    )
    if is_frontend_ui and not _DRAFT_PERSIST_RE.search(cleaned_text):
        m_reset = _FORM_RESET_RE.search(cleaned_text)
        if m_reset and not re.search(r"\b(?:self|store)\.reset\s*\(", raw_lines[_line_for_offset(cleaned_text, m_reset.start()) - 1]):
            ln = _line_for_offset(cleaned_text, m_reset.start())
            _add_finding(
                findings, seen, "FRIC-01", "LOW", norm_label, ln,
                "Form reset called without draft/autosave persistence guard",
                raw_lines[ln - 1],
            )

    # FRIC-03: Empty catch block in JS/TS
    if not is_python:
        for m in _EMPTY_CATCH_RE.finditer(cleaned_text):
            ln = _line_for_offset(cleaned_text, m.start())
            _add_finding(
                findings, seen, "FRIC-03", "MEDIUM", norm_label, ln,
                "Empty catch block silently swallows runtime/API errors",
                raw_lines[ln - 1],
            )

    return findings


def _collect_files(targets: List[Path], max_files: int) -> List[Path]:
    collected: List[Path] = []
    seen = set()
    for target in targets:
        if len(collected) >= max_files:
            break
        if target.is_file():
            resolved = target.resolve()
            name_low = resolved.name.lower()
            if (
                resolved not in seen
                and resolved.suffix.lower() in SUPPORTED_EXTENSIONS
                and not name_low.endswith((".min.js", ".d.ts"))
            ):
                seen.add(resolved)
                collected.append(resolved)
        elif target.is_dir():
            for sub in sorted(target.rglob("*")):
                if len(collected) >= max_files:
                    break
                if any(part in SKIP_DIR_NAMES for part in sub.parts):
                    continue
                if not sub.is_file():
                    continue
                name_low = sub.name.lower()
                if sub.suffix.lower() not in SUPPORTED_EXTENSIONS or name_low.endswith((".min.js", ".d.ts")):
                    continue
                resolved = sub.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    collected.append(resolved)
    return collected


def scan_targets(
    targets: List[Path],
    base_root: Optional[Path] = None,
    max_files: int = 60,
) -> Dict[str, Any]:
    """Scan files/directories for bug hotspots and return structured report."""
    files = _collect_files(targets, max_files=max_files)
    all_findings: List[Dict[str, Any]] = []
    root_resolved = base_root.resolve() if base_root else None
    scanned_count = 0

    for fp in files:
        try:
            if fp.stat().st_size > MAX_FILE_BYTES:
                continue
            text = fp.read_text(encoding="utf-8", errors="ignore")
        except OSError as exc:
            logger.debug("Skipping unreadable file %s: %s", fp, exc)
            continue
        scanned_count += 1
        if root_resolved is not None and fp.is_relative_to(root_resolved):
            label = fp.relative_to(root_resolved).as_posix()
        else:
            label = fp.as_posix()
        all_findings.extend(scan_source_text(text, label))

    all_findings.sort(
        key=lambda item: (_SEVERITY_RANK.get(item["severity"], 9), item["file"], item["line"])
    )
    counts = {
        "HIGH": sum(1 for f in all_findings if f["severity"] == "HIGH"),
        "MEDIUM": sum(1 for f in all_findings if f["severity"] == "MEDIUM"),
        "LOW": sum(1 for f in all_findings if f["severity"] == "LOW"),
    }
    return {
        "files_scanned": scanned_count,
        "total_hotspots": len(all_findings),
        "severity_counts": counts,
        "hotspots": all_findings,
    }


def _resolve_target_paths(raw_targets: List[str], repo_hint: Optional[str]) -> Tuple[List[Path], Path]:
    src_root = resolve_source_root(repo_hint)
    cwd = Path.cwd().resolve()
    resolved: List[Path] = []
    for raw in raw_targets:
        cand = Path(raw)
        if cand.is_absolute():
            resolved.append(cand)
        elif (cwd / cand).exists():
            resolved.append((cwd / cand).resolve())
        elif (src_root / cand).exists():
            resolved.append((src_root / cand).resolve())
        else:
            resolved.append((cwd / cand).resolve())
    base_root = src_root if (src_root.is_dir() and resolved and resolved[0].is_relative_to(src_root)) else cwd
    return resolved, base_root


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Zero-token static bug & friction hotspot pre-scanner (BUG-PAT-01..07 + FRIC)."
    )
    parser.add_argument("targets", nargs="+", help="Source file(s) or directory(ies) to scan")
    parser.add_argument("--repo", default=None, help="Optional source repo root for relative path resolution")
    parser.add_argument("--max-files", type=int, default=60, help="Maximum source files to scan (default: 60)")
    parser.add_argument("--max-findings", type=int, default=20, help="Maximum hotspots printed in text mode (default: 20)")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    parser.add_argument("--compact", "-c", action="store_true", help="Emit compact bounded output")
    parser.add_argument("-o", "--output", default=None, help="Write full JSON output to file")
    args = parser.parse_args(argv)

    targets, base_root = _resolve_target_paths(args.targets, args.repo)
    report = scan_targets(targets, base_root=base_root, max_files=max(1, args.max_files))

    if args.output:
        out_p = Path(args.output)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(
            json.dumps(
                report,
                separators=(",", ":") if args.compact else None,
                indent=None if args.compact else 2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        print(
            f"[SAVED] {out_p} (files={report['files_scanned']}, "
            f"hotspots={report['total_hotspots']}, HIGH={report['severity_counts']['HIGH']})"
        )
        return 0

    if args.json:
        if args.compact:
            slim = {
                **report,
                "hotspots": report["hotspots"][: max(1, args.max_findings)],
            }
            print(json.dumps(slim, separators=(",", ":"), ensure_ascii=False))
        else:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0

    sc = report["severity_counts"]
    print(
        f"[SCAN-BUGS] files={report['files_scanned']} hotspots={report['total_hotspots']} "
        f"(HIGH={sc['HIGH']}, MED={sc['MEDIUM']}, LOW={sc['LOW']})"
    )
    limit = max(1, min(args.max_findings, 24 if args.compact else args.max_findings))
    for h in report["hotspots"][:limit]:
        print(f"  [{h['severity']}] [{h['pattern_id']}] {h['file']}:{h['line']} — {h['message']} — {h['snippet']}")
    remaining = report["total_hotspots"] - min(limit, report["total_hotspots"])
    if remaining > 0:
        print(f"  ... (+{remaining} more hotspots; narrow targets or pass -o scratch/scan-bugs.json)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
