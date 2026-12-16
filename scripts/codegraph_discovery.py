#!/usr/bin/env python3
"""
scripts/codegraph_discovery.py
Intelligent method discovery, framework reuse validator, and progressive context
retrieval engine for the QA Agent System using CodeGraph.

Supports:
- Multi-declaration patterns (classes, functions, arrow functions, nested object methods).
- Method reuse classification: DIRECT_REUSE, CONDITIONAL_REUSE, NOT_REUSABLE, NOT_FOUND.
- 5-Level progressive context retrieval.
- Fallback search across Page Objects, exported object literals, and helpers.
- Prevention of duplicate automation methods.
"""

import sys
import os
import re
import ast
import json
import sqlite3
import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

try:
    from scripts.workspace_config import resolve_source_root
except ImportError:
    from workspace_config import resolve_source_root

logger = logging.getLogger(__name__)

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError) as exc:
        logger.debug("Unable to reconfigure stdout encoding: %s", exc)

SYSTEM_ROOT = Path(__file__).resolve().parent.parent

# Token Optimization: Central constant bounding CodeGraph Level 4 implementation snippets
MAX_SNIPPET_LINES = 60

def extract_bounded_snippet(
    lines: List[str],
    start_line: int,
    end_line: int,
    file_path: str = "",
    max_lines: int = MAX_SNIPPET_LINES,
    requested_start_line: Optional[int] = None
) -> Dict[str, Any]:
    """
    Extracts a bounded snippet from source lines, capping at max_lines.
    Supports requesting a continuation slice starting at requested_start_line.
    """
    effective_start = requested_start_line if requested_start_line is not None else start_line
    effective_start = max(start_line, effective_start)

    s_idx = max(0, effective_start - 1)
    e_idx = min(len(lines), end_line)

    total_candidate_lines = max(0, end_line - start_line + 1)
    remaining_lines = max(0, e_idx - s_idx)

    if remaining_lines <= max_lines:
        slice_lines = lines[s_idx:e_idx]
        returned_count = len(slice_lines)
        return {
            "snippet": "\n".join(slice_lines),
            "truncated": False,
            "original_line_count": total_candidate_lines,
            "returned_line_count": returned_count,
            "continuation_hint": None,
            "start_line": effective_start,
            "end_line": effective_start + returned_count - 1 if returned_count > 0 else effective_start
        }
    else:
        slice_end_idx = s_idx + max_lines
        slice_lines = lines[s_idx:slice_end_idx]
        returned_count = len(slice_lines)
        next_line = effective_start + returned_count
        return {
            "snippet": "\n".join(slice_lines),
            "truncated": True,
            "original_line_count": total_candidate_lines,
            "returned_line_count": returned_count,
            "continuation_hint": {
                "file": file_path,
                "next_start_line": next_line
            },
            "start_line": effective_start,
            "end_line": effective_start + returned_count - 1
        }

def find_block_end(content: str, start_pos: int) -> int:
    """
    Finds the line number where the code block starting at start_pos closes its matching curly brace.
    Handles nested braces, single-line/multi-line comments, and string literals.
    Falls back gracefully if braces are unbalanced.
    """
    brace_open_idx = content.find('{', start_pos)
    if brace_open_idx == -1:
        return content[:start_pos].count('\n') + 30
    
    depth = 0
    in_string = False
    string_char = None
    in_comment = False
    in_block_comment = False
    i = brace_open_idx
    length = len(content)
    
    while i < length:
        ch = content[i]
        if in_block_comment:
            if ch == '*' and i + 1 < length and content[i + 1] == '/':
                in_block_comment = False
                i += 1
        elif in_comment:
            if ch == '\n':
                in_comment = False
        elif in_string:
            if ch == '\\':
                i += 1
            elif ch == string_char:
                in_string = False
        else:
            if ch in ('"', "'", '`'):
                in_string = True
                string_char = ch
            elif ch == '/' and i + 1 < length:
                if content[i + 1] == '/':
                    in_comment = True
                    i += 1
                elif content[i + 1] == '*':
                    in_block_comment = True
                    i += 1
            elif ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0:
                    return content[:i].count('\n') + 1
        i += 1
    return content[:start_pos].count('\n') + 30

def evaluate_spec_completeness(spec_text: str) -> bool:
    """
    Evaluates whether the requirement specification contains structured acceptance criteria
    or is an informal, underspecified summary requiring adaptive inspection.
    Returns True if the spec is complete (keeps Level 2), False if underspecified (triggers Adaptive Level 4).
    Supports bilingual English & Vietnamese markers.
    """
    if not spec_text or len(spec_text.strip().split()) < 10:
        return False
    text_lower = spec_text.lower()
    gherkin_re = re.compile(
        r'^\s*(?:[-*]\s*)?(given|when|then|scenario|kịch\s+bản|giả\s+sử|khi|thì|quy\s+tắc)\b',
        re.IGNORECASE | re.MULTILINE,
    )
    matched_markers = {re.sub(r'\s+', ' ', m.lower()) for m in gherkin_re.findall(spec_text)}
    if len(matched_markers) >= 3:
        return True
    ac_markers = [
        "acceptance criteria", "tiêu chí nghiệm thu", "điều kiện chấp nhận", 
        "preconditions", "tiền điều kiện", "kỳ vọng", "expected result"
    ]
    has_ac = any(m in text_lower for m in ac_markers)
    has_quantitative = bool(re.search(r'(\d+\s*(phút|giờ|ngày|tháng|năm|vnđ|%|\$|ms|s|items|lần))|[><=!]=?', text_lower))
    return has_ac and has_quantitative

PAGE_OBJECT_DIRS = ["pages", "api", "fixtures", "tests/pages", "e2e/pages", "page-objects", "src/pages", "playwright/pages", "cypress/pages", "04-src/tests/pages", "admin/tests/pages"]


class BaseLanguageASTAdapter(ABC):
    """Contract for language-specific source discovery fallbacks.

    CodeGraph remains the primary index. Adapters provide deterministic fallback
    discovery when an index is unavailable or incomplete.
    """

    language: str
    extensions: Tuple[str, ...]
    _IGNORED_DIRS = {".git", ".codegraph", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", "target"}

    def __init__(self, synonyms: Optional[Dict[str, List[str]]] = None):
        self.synonyms = synonyms or {}

    def get_search_terms(self, action_name: str) -> List[str]:
        action_clean = action_name.strip().lower()
        terms = {action_clean, action_clean.replace("_", ""), action_clean.replace("-", "")}
        for cat, syns in self.synonyms.items():
            cat_lower = cat.lower()
            syns_lower = [s.lower() for s in syns]
            if action_clean == cat_lower or action_clean in syns_lower or cat_lower in action_clean:
                terms.add(cat_lower)
                for s in syns_lower:
                    if len(s) >= 3:
                        terms.add(s)
                        terms.add(s.replace("_", ""))
        filtered = sorted((t for t in terms if len(t) >= 2), key=lambda t: (t != action_clean, len(t), t))
        return filtered or ([action_clean] if action_clean else [])

    @staticmethod
    def _matches_search_terms(symbol_name: str, search_terms: List[str]) -> bool:
        if not symbol_name or not search_terms:
            return False
        name_lower = symbol_name.lower()
        name_compact = name_lower.replace("_", "")
        return any(t in name_lower or t in name_compact for t in search_terms)

    def _iter_target_files(
        self,
        repo_path: Path,
        scope_hint: Optional[str] = None,
        extra_dirs: Tuple[str, ...] = (),
        include_root_files: bool = False,
    ) -> List[Path]:
        target_dirs: List[str] = []
        if scope_hint:
            target_dirs.append(scope_hint)
        target_dirs.extend(PAGE_OBJECT_DIRS)
        target_dirs.extend(extra_dirs)

        seen_files = set()
        results: List[Path] = []
        for td in target_dirs:
            dir_p = (repo_path / td).resolve()
            if dir_p.is_file():
                if dir_p.name.endswith(self.extensions) and dir_p not in seen_files:
                    seen_files.add(dir_p)
                    results.append(dir_p)
                continue
            if not dir_p.is_dir():
                continue
            for root, dirnames, files in os.walk(dir_p):
                dirnames[:] = sorted(d for d in dirnames if d not in self._IGNORED_DIRS)
                for fname in sorted(files):
                    if not fname.endswith(self.extensions):
                        continue
                    f_path = (Path(root) / fname).resolve()
                    if f_path not in seen_files:
                        seen_files.add(f_path)
                        results.append(f_path)

        if include_root_files and repo_path.is_dir():
            for f_path in sorted(repo_path.iterdir()):
                if f_path.is_file() and f_path.name.endswith(self.extensions):
                    resolved = f_path.resolve()
                    if resolved not in seen_files:
                        seen_files.add(resolved)
                        results.append(resolved)
        return results

    @abstractmethod
    def discover(self, repo_path: Path, action: str, scope_hint: Optional[str] = None) -> List[Dict[str, Any]]:
        """Return normalized candidate dictionaries for one business action."""
        raise NotImplementedError


class JavaScriptTypeScriptASTAdapter(BaseLanguageASTAdapter):
    """Active adapter for JavaScript/TypeScript fallback scanning."""

    language = "javascript-typescript"
    extensions = (".js", ".jsx", ".mjs", ".ts", ".tsx", ".vue")

    def discover(self, repo_path: Path, action: str, scope_hint: Optional[str] = None) -> List[Dict[str, Any]]:
        candidates = []
        search_terms = self.get_search_terms(action)
        action_pattern = "|".join(re.escape(t) for t in sorted(search_terms, key=len, reverse=True))

        resolved_repo = repo_path.resolve()
        p_patterns = [
            re.compile(rf'(?:async\s+)?([a-zA-Z0-9_$]*(?:{action_pattern})[a-zA-Z0-9_$]*)\s*\((.*?)\)\s*(?::\s*[^{{]+)?\{{', re.IGNORECASE | re.DOTALL),
            re.compile(rf'(?:export\s+)?(?:const|let|var)\s+([a-zA-Z0-9_$]*(?:{action_pattern})[a-zA-Z0-9_$]*)\s*=\s*(?:async\s*)?\((.*?)\)\s*(?::\s*[^=]+)?=>', re.IGNORECASE | re.DOTALL),
            re.compile(rf'([a-zA-Z0-9_$]*(?:{action_pattern})[a-zA-Z0-9_$]*)\s*\((.*?)\)\s*(?::\s*([^{{]+))?\{{', re.IGNORECASE | re.DOTALL)
        ]

        seen_candidates = set()

        for f_path in self._iter_target_files(
            resolved_repo,
            scope_hint=scope_hint,
            extra_dirs=("src", "app", "lib", "pages", "components", "services", "controllers", "routes", "api", "public"),
            include_root_files=True,
        ):
            try:
                content = f_path.read_text(encoding="utf-8", errors="ignore")
                rel_p = f_path.relative_to(resolved_repo).as_posix()
                total_lines = content.count("\n") + 1

                for p_regex in p_patterns:
                    for match in p_regex.finditer(content):
                        m_name = re.sub(r'^async\s+', '', match.group(1)).strip()
                        if not self._matches_search_terms(m_name, search_terms):
                            continue

                        start_pos = match.start()
                        start_line = content[:start_pos].count("\n") + 1
                        cand_key = f"{rel_p}:{m_name}:{start_line}"
                        if cand_key in seen_candidates:
                            continue
                        seen_candidates.add(cand_key)

                        sig_raw = match.group(0).rstrip("{").strip()
                        sig_compact = " ".join(line.strip() for line in sig_raw.splitlines())

                        candidates.append({
                            "id": f"fallback:{rel_p}:{start_line}",
                            "kind": "method/function",
                            "name": m_name,
                            "qualified_name": f"{rel_p}::{m_name}",
                            "file_path": rel_p,
                            "start_line": start_line,
                            "end_line": min(find_block_end(content, start_pos), total_lines),
                            "signature": sig_compact,
                            "docstring": "",
                            "is_exported": "export" in sig_compact,
                            "source": "fallback_ast_scan"
                        })
            except (OSError, UnicodeError) as exc:
                logger.warning("Unable to inspect fallback source %s: %s", f_path, exc)

        return candidates


class PythonASTAdapter(BaseLanguageASTAdapter):
    """AST-based fallback adapter for Python modules, Page Objects, and test helpers."""

    language = "python"
    extensions = (".py",)
    DEFAULT_SCAN_DIRS = ("src", "app", "tests")

    @staticmethod
    def _format_arg(arg: ast.arg, default: Optional[ast.expr] = None) -> str:
        rendered = arg.arg
        if arg.annotation is not None:
            rendered += f": {ast.unparse(arg.annotation)}"
        if default is not None:
            rendered += f" = {ast.unparse(default)}"
        return rendered

    @classmethod
    def _format_python_signature(cls, node: ast.AST) -> str:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return ""
        args = node.args
        params: List[str] = []

        positional = list(args.posonlyargs) + list(args.args)
        pad = len(positional) - len(args.defaults)
        padded_defaults: List[Optional[ast.expr]] = [None] * max(0, pad) + list(args.defaults)

        for idx, (arg, default) in enumerate(zip(positional, padded_defaults)):
            params.append(cls._format_arg(arg, default))
            if args.posonlyargs and idx == len(args.posonlyargs) - 1:
                params.append("/")

        if args.vararg is not None:
            params.append(f"*{cls._format_arg(args.vararg)}")
        elif args.kwonlyargs:
            params.append("*")

        for arg, default in zip(args.kwonlyargs, args.kw_defaults):
            params.append(cls._format_arg(arg, default))

        if args.kwarg is not None:
            params.append(f"**{cls._format_arg(args.kwarg)}")

        prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
        ret = f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""
        sig = f"{prefix} {node.name}({', '.join(params)}){ret}"
        return " ".join(sig.split())

    def _collect_nodes(
        self,
        stmts: List[ast.stmt],
        rel_p: str,
        search_terms: List[str],
        class_name: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        found: List[Dict[str, Any]] = []
        for node in stmts:
            if isinstance(node, ast.ClassDef):
                nested_cls = f"{class_name}.{node.name}" if class_name else node.name
                found.extend(self._collect_nodes(node.body, rel_p, search_terms, class_name=nested_cls))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if not self._matches_search_terms(node.name, search_terms):
                    continue
                start_line = node.lineno
                end_line = getattr(node, "end_lineno", None) or start_line
                qualified = f"{rel_p}::{class_name}.{node.name}" if class_name else f"{rel_p}::{node.name}"
                found.append({
                    "id": f"fallback:{rel_p}:{start_line}",
                    "kind": "method" if class_name else "function",
                    "name": node.name,
                    "qualified_name": qualified,
                    "file_path": rel_p,
                    "start_line": start_line,
                    "end_line": end_line,
                    "signature": self._format_python_signature(node),
                    "docstring": ast.get_docstring(node) or "",
                    "is_exported": not node.name.startswith("_"),
                    "source": "fallback_ast_scan",
                })
        return found

    def discover(self, repo_path: Path, action: str, scope_hint: Optional[str] = None) -> List[Dict[str, Any]]:
        candidates: List[Dict[str, Any]] = []
        search_terms = self.get_search_terms(action)
        if not search_terms:
            return candidates

        resolved_repo = repo_path.resolve()
        for f_path in self._iter_target_files(
            resolved_repo,
            scope_hint=scope_hint,
            extra_dirs=self.DEFAULT_SCAN_DIRS,
            include_root_files=True,
        ):
            try:
                content = f_path.read_text(encoding="utf-8", errors="ignore")
                tree = ast.parse(content, filename=str(f_path))
                rel_p = f_path.relative_to(resolved_repo).as_posix()
                candidates.extend(self._collect_nodes(tree.body, rel_p, search_terms))
            except SyntaxError as exc:
                logger.debug("Skipping Python file with syntax error %s: %s", f_path, exc)
            except (OSError, UnicodeError, ValueError) as exc:
                logger.warning("Unable to inspect Python fallback source %s: %s", f_path, exc)

        return candidates


class JVMGoPHPASTAdapter(BaseLanguageASTAdapter):
    """Fallback declaration scanner for Go, Java, C#, and PHP repositories."""

    language = "go-java-csharp-php"
    extensions = (".go", ".java", ".cs", ".php")
    DEFAULT_SCAN_DIRS = ("src", "app", "tests", "internal", "pkg", "cmd", "handlers", "controllers", "services")
    _CONTROL_KEYWORDS = {
        "if", "else", "for", "foreach", "while", "switch", "catch",
        "using", "lock", "synchronized", "return", "new", "throw", "try",
    }
    _PATTERNS_BY_EXT = {
        ".go": re.compile(
            r'^[ \t]*func\s+(?:\([^)]*\)\s*)?([a-zA-Z_]\w*)(?:\[[^\]]*\])?\s*\(([^)]*)\)[^{;]*?\{',
            re.MULTILINE | re.DOTALL,
        ),
        ".php": re.compile(
            r'^[ \t]*(?:(?:public|protected|private|static|final|abstract)\s+)*function\s+&?\s*([a-zA-Z_]\w*)\s*\(([^)]*)\)\s*(?::\s*[^{;]+?)?\{',
            re.MULTILINE | re.IGNORECASE,
        ),
        ".java": re.compile(
            r'^[ \t]*(?:(?:public|private|protected|static|final|abstract|synchronized|native|default)\s+)*(?:[\w<>\[\],.?]+\s+)+([a-zA-Z_]\w*)\s*(?:<[^>]+>)?\s*\(([^)]*)\)\s*(?:throws\s+[^{;]+?)?\{',
            re.MULTILINE,
        ),
        ".cs": re.compile(
            r'^[ \t]*(?:(?:public|private|protected|internal|static|virtual|override|abstract|async|sealed|extern|partial)\s+)*(?:[\w<>\[\],.?]+\s+)+([a-zA-Z_]\w*)\s*(?:<[^>]+>)?\s*\(([^)]*)\)\s*(?:where\s+[^{;]+?)?\{',
            re.MULTILINE,
        ),
    }

    def discover(self, repo_path: Path, action: str, scope_hint: Optional[str] = None) -> List[Dict[str, Any]]:
        candidates: List[Dict[str, Any]] = []
        search_terms = self.get_search_terms(action)
        if not search_terms:
            return candidates

        resolved_repo = repo_path.resolve()
        seen_candidates = set()

        for f_path in self._iter_target_files(
            resolved_repo,
            scope_hint=scope_hint,
            extra_dirs=self.DEFAULT_SCAN_DIRS,
            include_root_files=True,
        ):
            ext = f_path.suffix.lower()
            decl_regex = self._PATTERNS_BY_EXT.get(ext)
            if decl_regex is None:
                continue
            try:
                content = f_path.read_text(encoding="utf-8", errors="ignore")
                rel_p = f_path.relative_to(resolved_repo).as_posix()
                total_lines = content.count("\n") + 1

                for match in decl_regex.finditer(content):
                    m_name = match.group(1).strip()
                    if not m_name or m_name.lower() in self._CONTROL_KEYWORDS:
                        continue
                    if not self._matches_search_terms(m_name, search_terms):
                        continue

                    raw_match = match.group(0)
                    leading_ws = len(raw_match) - len(raw_match.lstrip())
                    actual_start = match.start() + leading_ws
                    start_line = content[:actual_start].count("\n") + 1
                    cand_key = f"{rel_p}:{m_name}:{start_line}"
                    if cand_key in seen_candidates:
                        continue
                    seen_candidates.add(cand_key)

                    sig_raw = raw_match[leading_ws:].rstrip("{").strip()
                    sig_compact = " ".join(line.strip() for line in sig_raw.splitlines())
                    if ext == ".go":
                        is_exported = m_name[0].isupper()
                    elif ext == ".php":
                        sig_lower = sig_compact.lower()
                        is_exported = not ("private " in sig_lower or "protected " in sig_lower)
                    else:
                        is_exported = "public" in sig_compact.lower()

                    candidates.append({
                        "id": f"fallback:{rel_p}:{start_line}",
                        "kind": "method/function",
                        "name": m_name,
                        "qualified_name": f"{rel_p}::{m_name}",
                        "file_path": rel_p,
                        "start_line": start_line,
                        "end_line": min(find_block_end(content, actual_start), total_lines),
                        "signature": sig_compact,
                        "docstring": "",
                        "is_exported": is_exported,
                        "source": "fallback_ast_scan",
                    })
            except (OSError, UnicodeError, ValueError) as exc:
                logger.warning("Unable to inspect fallback source %s: %s", f_path, exc)

        return candidates


class MethodDiscoveryEngine:
    def __init__(self, repo_path: Path):
        self.repo_path = Path(repo_path).resolve()
        self.db_path = self.repo_path / ".codegraph" / "codegraph.db"
        self.last_traversal_report: Dict[str, Any] = {
            "discovery_status": "NOT_RUN",
            "visited_nodes": 0,
            "unvisited_nodes": [],
        }
        self._conn = None
        self.synonyms = self._load_synonyms()
        self.adapters: List[BaseLanguageASTAdapter] = [
            JavaScriptTypeScriptASTAdapter(synonyms=self.synonyms),
            PythonASTAdapter(synonyms=self.synonyms),
            JVMGoPHPASTAdapter(synonyms=self.synonyms),
        ]

    def _load_synonyms(self) -> Dict[str, List[str]]:
        """
        Loads domain action synonyms from system reference or built-in dictionary,
        and merges with repository custom config overrides.
        """
        base_synonyms = {}

        # 1. Load base synonyms from system reference
        sys_ref = SYSTEM_ROOT / "references" / "domain-action-synonyms.json"
        if sys_ref.exists():
            try:
                with open(sys_ref, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    actions = data.get("actions", data)
                    if isinstance(actions, dict):
                        base_synonyms = dict(actions)
            except (OSError, json.JSONDecodeError, TypeError) as exc:
                logger.warning("Unable to load bundled domain synonyms from %s: %s", sys_ref, exc)

        if not base_synonyms:
            base_synonyms = {
                "login": ["login", "signin", "authenticate", "clicklogin", "log_in", "sign_in"],
                "logout": ["logout", "signout", "log_out", "sign_out"],
                "order": ["order", "placeorder", "createorder", "submitorder", "trackorder"],
                "checkout": ["checkout", "processcheckout", "gotocheckout", "submitorder"],
                "pay": ["pay", "makepayment", "processpayment", "charge"],
                "add": ["add", "additem", "insert", "append", "createitem"],
                "remove": ["remove", "removeitem", "deleteitem", "dropitem"],
                "clear": ["clear", "reset", "empty", "clearcart"],
                "submit": ["submit", "send", "confirm", "postform"],
                "cancel": ["cancel", "abort", "dismiss", "closemodal"],
                "search": ["search", "find", "query", "lookup"],
                "filter": ["filter", "applyfilter", "refineresults"],
                "select": ["select", "choose", "pickoption"],
                "export": ["export", "exportexcel", "exportcsv"],
                "approve": ["approve", "confirmrequest", "acceptrequest"],
                "reject": ["reject", "declinerequest", "denyapproval"]
            }

        # 2. Check and merge custom repo overrides
        custom_paths = [
            self.repo_path / ".codegraph" / "synonyms.json",
            self.repo_path / "domain-action-synonyms.json",
            self.repo_path / "qa-synonyms.json",
            self.repo_path / "references" / "domain-action-synonyms.json"
        ]
        for cp in custom_paths:
            if cp.exists():
                try:
                    with open(cp, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        custom_actions = data.get("actions", data)
                        if isinstance(custom_actions, dict):
                            base_synonyms.update(custom_actions)
                except (OSError, json.JSONDecodeError, TypeError) as exc:
                    logger.warning("Unable to load repository synonym overrides from %s: %s", cp, exc)

        return base_synonyms
    def _get_db(self) -> Optional[sqlite3.Connection]:
        if not self.db_path.exists():
            return None
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.db_path), timeout=5)
            self._conn.row_factory = sqlite3.Row
        return self._conn

    def close(self):
        if self._conn:
            self._conn.close()
            self._conn = None

    def _get_search_terms(self, action_name: str) -> List[str]:
        """
        Expands an action name into search variants including category name and synonyms.
        Enables multi-language and variant search (e.g. 'dang_nhap' -> ['dang_nhap', 'dangnhap', 'login', 'signin']).
        """
        action_clean = action_name.strip().lower()
        terms = {action_clean, action_clean.replace("_", ""), action_clean.replace("-", "")}
        
        for cat, syns in self.synonyms.items():
            cat_lower = cat.lower()
            syns_lower = [s.lower() for s in syns]
            if action_clean == cat_lower or action_clean in syns_lower or cat_lower in action_clean:
                terms.add(cat_lower)
                for s in syns_lower:
                    if len(s) >= 3:
                        terms.add(s)
                        terms.add(s.replace("_", ""))
        return sorted((t for t in terms if len(t) >= 2), key=lambda t: (t != action_clean, len(t), t))

    def discover_candidates(self, action_name: str, scope_hint: Optional[str] = None, fallback: bool = True, max_candidates: int = 30) -> List[Dict[str, Any]]:
        """
        Queries CodeGraph SQLite nodes for matching methods, functions, and object properties.
        Falls back to Page Object / helper file scanning if CodeGraph has no matches or DB is absent.
        """
        candidates = []
        action_clean = action_name.strip().lower()

        conn = self._get_db()
        if conn:
            cur = conn.cursor()
            search_terms = self._get_search_terms(action_name)[:25] or ([action_clean] if action_clean else [])
            term_clauses = []
            params: List[Any] = []
            for term in search_terms:
                term_clauses.append("(lower(name) = ? OR lower(name) LIKE ? OR lower(qualified_name) LIKE ?)")
                params.extend([term, f"%{term}%", f"%{term}%"])
            base_where = f"""
            WHERE (
                {' OR '.join(term_clauses)}
            )
            AND kind IN ('function', 'method', 'arrow_function', 'constant', 'property', 'class')
            """
            count_sql = "SELECT count(*) FROM nodes " + base_where
            query_sql = """
            SELECT id, kind, name, qualified_name, file_path, start_line, end_line, signature, docstring, is_exported
            FROM nodes
            """ + base_where

            if scope_hint:
                count_sql += " AND lower(file_path) LIKE ?"
                query_sql += " AND lower(file_path) LIKE ?"
                params.append(f"%{scope_hint.strip().lower()}%")

            count_params = list(params)
            raw_limit = max(int(max_candidates) * 3, 100)
            query_sql += (
                " ORDER BY CASE "
                "WHEN lower(file_path) LIKE '%page%' OR lower(file_path) LIKE '%pages%' THEN 0 "
                "WHEN lower(name) = ? THEN 1 ELSE 2 END, start_line "
                f"LIMIT {raw_limit}"
            )
            params.append(action_clean)

            try:
                total_matched = cur.execute(count_sql, count_params).fetchone()[0]
                rows = cur.execute(query_sql, params).fetchall()
                for r in rows:
                    candidates.append({
                        "id": r["id"],
                        "kind": r["kind"],
                        "name": r["name"],
                        "qualified_name": r["qualified_name"],
                        "file_path": r["file_path"],
                        "start_line": r["start_line"],
                        "end_line": r["end_line"],
                        "signature": r["signature"] or "",
                        "docstring": r["docstring"] or "",
                        "is_exported": bool(r["is_exported"]),
                        "source": "codegraph_index"
                    })
                if total_matched > max_candidates:
                    self.last_traversal_report.setdefault("warnings", []).append(
                        f"Candidate query for '{action_name}' matched {total_matched} items; truncated to top {max_candidates}."
                    )
            except sqlite3.Error as exc:
                logger.warning("CodeGraph candidate query failed; fallback scanning will be used: %s", exc)

        if not candidates and fallback:
            candidates = self.fallback_search(action_name, scope_hint)

        if candidates:
            candidates = sorted(
                candidates,
                key=lambda candidate: self.score_candidate(action_name, candidate),
                reverse=True,
            )[:max_candidates]

        return candidates

    def fallback_search(self, action_name: str, scope_hint: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Deterministic multi-language fallback scanner.
        Delegates to registered AST adapters (e.g. JavaScriptTypeScriptASTAdapter).
        """
        candidates = []
        for adapter in self.adapters:
            try:
                candidates.extend(adapter.discover(self.repo_path, action_name, scope_hint))
            except Exception as exc:
                logger.warning("Adapter %s failed: %s", getattr(adapter, 'language', 'unknown'), exc)
        return candidates
    def get_progressive_context(self, candidate: Dict[str, Any], level: int = 2, target_level: Optional[int] = None) -> Dict[str, Any]:
        """
        Progressive Context Retrieval (Levels 1 to 5):
        Level 1: Symbol Name & Location.
        Level 2: Signature & Return Type.
        Level 3: Dependency / Caller-Callee Relationships.
        Level 4: Implementation Snippet (bounded lines).
        Level 5: Full Source File.
        """
        if target_level is not None:
            level = target_level

        result = {
            "name": candidate["name"],
            "file": candidate["file_path"],
            "lines": f"L{candidate['start_line']}-L{candidate['end_line']}",
            "level_achieved": level
        }

        if level >= 2:
            result["signature"] = candidate.get("signature", "")
            result["kind"] = candidate.get("kind", "")
            result["is_exported"] = candidate.get("is_exported", False)

        if level >= 3:
            conn = self._get_db()
            relationships = {"callers": [], "callees": [], "imports": []}
            if conn and candidate.get("id"):
                cur = conn.cursor()
                try:
                    edges = cur.execute(
                        "SELECT kind, source, target FROM edges WHERE source = ? OR target = ?",
                        [candidate["id"], candidate["id"]]
                    ).fetchall()
                    for e in edges:
                        if e["source"] == candidate["id"]:
                            relationships["callees"].append(f"{e['kind']} -> {e['target']}")
                        else:
                            relationships["callers"].append(f"{e['source']} -> {e['kind']}")
                except sqlite3.Error as exc:
                    logger.warning("Unable to load relationships for node %s: %s", candidate.get("id"), exc)
            result["relationships"] = relationships

        if level >= 4:
            full_p = self.repo_path / candidate["file_path"]
            if full_p.exists():
                try:
                    all_lines = full_p.read_text(encoding="utf-8").splitlines()
                    s_line = candidate.get("start_line", 1)
                    e_line = candidate.get("end_line", len(all_lines))
                    req_start = candidate.get("requested_start_line")
                    bounded = extract_bounded_snippet(
                        lines=all_lines,
                        start_line=s_line,
                        end_line=e_line,
                        file_path=candidate["file_path"],
                        max_lines=MAX_SNIPPET_LINES,
                        requested_start_line=req_start
                    )
                    result["implementation"] = bounded["snippet"]
                    result["truncated"] = bounded["truncated"]
                    result["original_line_count"] = bounded["original_line_count"]
                    result["returned_line_count"] = bounded["returned_line_count"]
                    result["continuation_hint"] = bounded["continuation_hint"]
                except (OSError, UnicodeError, KeyError, TypeError) as ex:
                    result["implementation_error"] = str(ex)

        if level >= 5:
            full_p = self.repo_path / candidate["file_path"]
            if full_p.exists():
                try:
                    result["full_source"] = full_p.read_text(encoding="utf-8")
                except (OSError, UnicodeError) as ex:
                    result["full_source_error"] = str(ex)

        return result

    def _parse_params(self, sig: str) -> Dict[str, Any]:
        """
        Extracts and analyzes parameter signature.
        Handles destructured objects ({ user, pass }), regular parameters, and paramless calls.
        """
        m = re.search(r'\((.*?)\)', sig, re.DOTALL)
        if not m:
            return {"param_count": 0, "is_empty": True, "has_destructured": False, "raw": ""}
        raw = m.group(1).strip()
        if not raw:
            return {"param_count": 0, "is_empty": True, "has_destructured": False, "raw": ""}
        
        has_destructured = "{" in raw and "}" in raw
        # Remove destructured contents temporarily to count outer parameters accurately
        normalized = re.sub(r'\{.*?\}', 'DESTRUCTURED_OBJ', raw)
        parts = [p.strip() for p in normalized.split(',') if p.strip()]
        return {
            "param_count": len(parts),
            "is_empty": False,
            "has_destructured": has_destructured,
            "raw": raw
        }

    def classify_reuse(self, requirement_action: str, candidate: Dict[str, Any]) -> Tuple[str, str]:
        """
        Parameter-aware and AST-informed reuse classification.
        Classifies candidate into: DIRECT_REUSE, CONDITIONAL_REUSE, NOT_REUSABLE.
        """
        cand_name = candidate["name"]
        if cand_name.startswith("_"):
            return "NOT_REUSABLE", f"Method '{cand_name}' is private/internal and must not be reused directly in test automation."

        name = cand_name.lower()
        sig = candidate.get("signature", "")
        req = requirement_action.lower().strip()
        params_info = self._parse_params(sig)

        # Action component helpers (e.g. clickLogin() with 0 params) vs full action (e.g. login(u, p))
        is_click_button_only = (name.startswith("click") or name.startswith("press")) and params_info["is_empty"]

        # Check in synonyms dictionary
        syns = self.synonyms.get(req, [req])
        is_synonym_match = (name == req) or (name in syns)

        if is_synonym_match:
            # If it's a 0-parameter click button helper when requirement expects action (e.g. login)
            if is_click_button_only and req in ["login", "checkout", "pay", "submit", "register"]:
                return "CONDITIONAL_REUSE", f"Action component helper '{candidate['name']}' performs button interaction only; requires preceding form input actions."

            # Structured parameters or destructured options (e.g., login({ username, password }))
            if params_info["has_destructured"] or params_info["param_count"] >= 1:
                return "DIRECT_REUSE", f"Method '{candidate['name']}' directly matches required action '{req}' with contract parameters: ({params_info['raw']})"

            # If page fixture or browser context parameter is needed
            if "page:" in sig.lower() or "context:" in sig.lower():
                return "CONDITIONAL_REUSE", f"Method '{candidate['name']}' matches action '{req}' but requires injecting test fixture or page context."

            return "DIRECT_REUSE", f"Method '{candidate['name']}' is a direct match for action '{req}' with signature: {sig}"

        # Specialized variants (e.g. loginWithSso for login)
        if any(s in name for s in syns) and name not in syns:
            return "CONDITIONAL_REUSE", f"Method '{candidate['name']}' is a specialized variant for action '{req}' and may require specific options or credentials."

        if req in name:
            return "CONDITIONAL_REUSE", f"Method '{candidate['name']}' contains '{req}' but may require additional configuration."

        return "NOT_REUSABLE", f"Candidate '{candidate['name']}' does not fulfill the required action contract '{requirement_action}'."

    # Alias for flexibility
    classify_reusability = classify_reuse

    def score_candidate(self, action_name: str, cand: Dict[str, Any]) -> int:
        """
        Ranks candidate relevance for an action based on name match, parameters, and location.
        """
        score = 0
        name_lower = cand.get("name", "").lower()
        norm_action = action_name.lower().replace(" ", "").replace("_", "")

        # Exact match
        if name_lower == norm_action:
            score += 50
        elif norm_action in name_lower:
            score += 35
        elif any(syn in name_lower or name_lower in syn for syn in self.synonyms.get(norm_action, [])):
            score += 20

        # Location heuristic
        fpath = cand.get("file_path", "").lower()
        if any(k in fpath for k in ["page", "service", "action", "helper"]):
            score += 15
        if norm_action in fpath:
            score += 10

        # Parameter awareness
        sig = cand.get("signature", "")
        params = self._parse_params(sig)
        if params.get("param_count", 0) > 0:
            score += 15
        elif (name_lower.startswith("click") or name_lower.startswith("press")) and norm_action not in ["click", "press"]:
            # Action component penalty: click/press helper without params scored below direct action
            score -= 5

        if cand.get("is_exported"):
            score += 10

        return score
    def discover_and_evaluate(self, action_name: str, scope_hint: Optional[str] = None, level: int = 4) -> Dict[str, Any]:
        """
        Executes end-to-end discovery: CodeGraph -> Fallback -> Classification -> Progressive Context.
        """
        candidates = self.discover_candidates(action_name, scope_hint, fallback=True)
        discovery_source = "codegraph" if (candidates and candidates[0].get("source") == "codegraph_index") else "fallback_ast_scan"

        if not candidates:
            return {
                "action": action_name,
                "status": "NOT_FOUND",
                "classification": "NOT_FOUND",
                "reason": f"No existing method or function found for action '{action_name}' after querying CodeGraph and scanning fallback directories.",
                "candidate": None,
                "progressive_context": None
            }

        # Candidate ranking utilizing unified parameter-aware heuristics & domain synonyms
        ranked_candidates = sorted(candidates, key=lambda c: self.score_candidate(action_name, c), reverse=True)
        top_cand = ranked_candidates[0]
        classification, reason = self.classify_reuse(action_name, top_cand)
        prog_ctx = self.get_progressive_context(top_cand, level=level)

        return {
            "action": action_name,
            "status": "FOUND",
            "classification": classification,
            "reason": reason,
            "discovery_source": discovery_source,
            "total_candidates": len(candidates),
            "candidate": top_cand,
            "progressive_context": prog_ctx,
            "ranked_candidates_count": len(ranked_candidates)
        }

    def walk_call_tree_detailed(
        self,
        start_node_id: str,
        max_depth: int = 3,
        max_nodes: int = 500,
    ) -> Dict[str, Any]:
        """
        Performs bounded downstream BFS call-tree traversal starting from start_node_id.
        Cycle-safe using visited set. Traverses downstream calls: source = curr_id.
        """
        if max_depth < 0 or max_nodes < 1:
            raise ValueError("max_depth must be >= 0 and max_nodes must be >= 1")

        conn = self._get_db()
        if not conn:
            report = {
                "discovery_status": "DISCOVERY_INCOMPLETE",
                "reason": "CODEGRAPH_DATABASE_UNAVAILABLE",
                "nodes": [],
                "visited_nodes": 0,
                "unvisited_nodes": [start_node_id],
            }
            self.last_traversal_report = report
            return report
        cur = conn.cursor()
        visited = set()
        traversal_order = []
        queue = [(start_node_id, 0)]
        truncated_reasons = set()
        unvisited_nodes: List[str] = []
        while queue:
            curr_id, depth = queue.pop(0)
            if curr_id in visited:
                continue
            if depth > max_depth:
                truncated_reasons.add("MAX_DEPTH_REACHED")
                unvisited_nodes.append(curr_id)
                continue
            if len(visited) >= max_nodes:
                truncated_reasons.add("MAX_NODES_REACHED")
                unvisited_nodes.extend([curr_id] + [node_id for node_id, _ in queue])
                break
            visited.add(curr_id)
            if depth > 0:
                traversal_order.append(curr_id)
            try:
                rows = cur.execute(
                    "SELECT target FROM edges WHERE source = ? AND kind IN ('call', 'reference')",
                    [curr_id]
                ).fetchall()
                for r in rows:
                    target_id = r["target"]
                    if target_id not in visited:
                        queue.append((target_id, depth + 1))
            except sqlite3.Error as exc:
                logger.error("Call-tree query failed for node %s: %s", curr_id, exc)
                truncated_reasons.add("SQLITE_QUERY_FAILED")
                unvisited_nodes.extend([node_id for node_id, _ in queue])
                break
        report = {
            "discovery_status": "TRUNCATED" if truncated_reasons else "COMPLETE",
            "reason": sorted(truncated_reasons),
            "nodes": traversal_order,
            "visited_nodes": len(visited),
            "unvisited_nodes": list(dict.fromkeys(unvisited_nodes)),
            "max_depth": max_depth,
            "max_nodes": max_nodes,
        }
        self.last_traversal_report = report
        return report

    def walk_call_tree(self, start_node_id: str, max_depth: int = 3, max_nodes: int = 500) -> List[str]:
        """Compatibility wrapper returning nodes while retaining detailed status."""
        return self.walk_call_tree_detailed(start_node_id, max_depth=max_depth, max_nodes=max_nodes)["nodes"]

    def discover_adaptive_core_snippets(
        self, 
        spec_text: str, 
        entry_actions: Optional[List[str]] = None, 
        max_snippets: int = 5,
        max_depth: int = 3,
        max_nodes: int = 500,
    ) -> List[Dict[str, Any]]:
        """
        Adaptive Level 4 JIT Engine:
        When specification is incomplete, selectively extracts implementation bodies of core calculation
        methods or declarative rule matrices without token bloat (capped at max_snippets).
        """
        if evaluate_spec_completeness(spec_text):
            return []
            
        conn = self._get_db()
        if not conn:
            self.last_traversal_report = {
                "discovery_status": "DISCOVERY_INCOMPLETE",
                "reason": ["CODEGRAPH_DB_UNAVAILABLE"],
                "visited_nodes": 0,
                "unvisited_nodes": [],
            }
            return []
        cur = conn.cursor()
        
        # Step 1: Find entry candidate node IDs
        candidate_ids = []
        if entry_actions:
            for act in entry_actions:
                cands = self.discover_candidates(act, fallback=True)
                for c in cands:
                    if c.get("id"):
                        candidate_ids.append(c["id"])
        
        # If no explicit entry actions, locate exported functions/methods in relevant module files
        if not candidate_ids:
            try:
                total_exported = cur.execute(
                    "SELECT count(*) FROM nodes WHERE is_exported = 1 AND kind IN ('function', 'method', 'class', 'variable', 'constant', 'enum')"
                ).fetchone()[0]
                rows = cur.execute(
                    f"SELECT id FROM nodes WHERE is_exported = 1 AND kind IN ('function', 'method', 'class', 'variable', 'constant', 'enum') LIMIT {int(max_nodes)}"
                ).fetchall()
                candidate_ids = [r["id"] for r in rows]
                if total_exported > max_nodes:
                    self.last_traversal_report.setdefault("warnings", []).append(
                        f"Exported entry nodes matched {total_exported} items; truncated to top {max_nodes}."
                    )
            except sqlite3.Error as exc:
                logger.error("Unable to select adaptive discovery entry nodes: %s", exc)
                self.last_traversal_report = {
                    "discovery_status": "DISCOVERY_INCOMPLETE",
                    "reason": ["ENTRY_NODE_QUERY_FAILED"],
                    "visited_nodes": 0,
                    "unvisited_nodes": [],
                }
                
        # Step 2: Traverse call tree downstream (BFS)
        target_node_ids = []
        seen_targets = set()
        for cid in candidate_ids:
            downstream = self.walk_call_tree(cid, max_depth=max_depth, max_nodes=max_nodes)
            for d in downstream:
                if d not in seen_targets:
                    seen_targets.add(d)
                    target_node_ids.append(d)
            if cid not in seen_targets:
                seen_targets.add(cid)
                target_node_ids.append(cid)
            
        adaptive_snippets = []
        rule_matrix_pattern = re.compile(
            r'\b(penalty|grace|fee|rate|tax|discount|threshold|limit|multiplier|tier|rule|config)\w*\b\s*[:=]\s*(\d+|\{|\[)',
            re.IGNORECASE
        )
        branch_pattern = re.compile(r'\b(if|else|switch|case|catch|\?)\b')
        
        for nid in target_node_ids:
            if len(adaptive_snippets) >= max_snippets:
                break
            try:
                node = cur.execute(
                    "SELECT id, name, file_path, start_line, end_line, signature FROM nodes WHERE id = ?",
                    [nid]
                ).fetchone()
                if not node or not node["file_path"]:
                    continue
                fpath = self.repo_path / node["file_path"]
                if not fpath.exists():
                    continue
                lines = fpath.read_text(encoding="utf-8", errors="ignore").splitlines()
                s_line = max(0, node["start_line"] - 1)
                e_line = min(len(lines), node["end_line"])
                full_body = "\n".join(lines[s_line:e_line])
                
                branches = len(branch_pattern.findall(full_body))
                is_rule_matrix = bool(rule_matrix_pattern.search(full_body))
                
                # Dual-Factor Heuristic: Cyclomatic Complexity M >= 2 OR Declarative Rule Matrix
                if branches >= 2 or is_rule_matrix:
                    reason = f"Cyclomatic Complexity M={branches + 1}" if branches >= 2 else "Declarative Rule Matrix"
                    bounded = extract_bounded_snippet(
                        lines=lines,
                        start_line=node["start_line"],
                        end_line=node["end_line"],
                        file_path=str(node["file_path"]),
                        max_lines=MAX_SNIPPET_LINES
                    )
                    adaptive_snippets.append({
                        "id": node["id"],
                        "name": node["name"],
                        "file_path": str(node["file_path"]),
                        "start_line": node["start_line"],
                        "end_line": node["end_line"],
                        "signature": node["signature"],
                        "body": bounded["snippet"],
                        "reason": reason,
                        "truncated": bounded["truncated"],
                        "original_line_count": bounded["original_line_count"],
                        "returned_line_count": bounded["returned_line_count"],
                        "continuation_hint": bounded["continuation_hint"]
                    })
            except (sqlite3.Error, OSError, UnicodeError, KeyError, TypeError) as exc:
                logger.warning("Unable to inspect adaptive candidate %s: %s", nid, exc)
                continue
                
        return adaptive_snippets

    def get_snippet_slice(
        self,
        file_path: str,
        start_line: int,
        end_line: Optional[int] = None,
        max_lines: int = MAX_SNIPPET_LINES
    ) -> Dict[str, Any]:
        """
        Retrieves a continuation or targeted code slice by line range.
        Allows requesting the next segment of a truncated snippet.
        """
        repo_root = self.repo_path.resolve()
        full_p = (repo_root / file_path).resolve()
        if not full_p.is_relative_to(repo_root):
            return {
                "snippet": "",
                "truncated": False,
                "original_line_count": 0,
                "returned_line_count": 0,
                "continuation_hint": None,
                "error": f"Security Error: Path traversal outside repository blocked: {file_path}"
            }
        if not full_p.exists():
            return {
                "snippet": "",
                "truncated": False,
                "original_line_count": 0,
                "returned_line_count": 0,
                "continuation_hint": None,
                "error": f"File not found: {file_path}"
            }
        all_lines = full_p.read_text(encoding="utf-8", errors="ignore").splitlines()
        e_line = end_line if end_line is not None else len(all_lines)
        return extract_bounded_snippet(
            lines=all_lines,
            start_line=start_line,
            end_line=e_line,
            file_path=file_path,
            max_lines=max_lines
        )


def _compact_discovery_payload(res: Dict[str, Any]) -> Dict[str, Any]:
    """Strip duplicated progressive_context fields already in candidate (and implementation when full_source exists)."""
    compact = dict(res)
    prog = compact.get("progressive_context")
    if isinstance(prog, dict):
        p_copy = dict(prog)
        if compact.get("candidate"):
            for dup_key in ("name", "file", "lines", "signature", "kind", "is_exported"):
                p_copy.pop(dup_key, None)
        if "full_source" in p_copy:
            p_copy.pop("implementation", None)
        compact["progressive_context"] = p_copy
    return compact


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="CodeGraph Method Discovery & Reuse Engine")
    parser.add_argument("action", nargs="?", default=None, help="Action or method name to search (or comma-separated actions)")
    parser.add_argument("--actions", default=None, help="Comma-separated list of actions for single-process batch discovery")
    parser.add_argument("--repo", default=None, help="Repository root path (default: qa-workspace.json source_root or current directory)")
    parser.add_argument("--scope", help="Optional file or module scope hint")
    parser.add_argument("--level", type=int, default=2, choices=[1, 2, 3, 4, 5], help="Progressive context depth level (default: 2)")
    parser.add_argument("--adaptive-spec", default=None, help="Optional spec markdown file to run Adaptive Level 4 snippet discovery")
    parser.add_argument("--max-snippets", type=int, default=5, help="Max adaptive snippets when --adaptive-spec is provided (default: 5)")
    parser.add_argument("--json", action="store_true", help="Output raw JSON")
    parser.add_argument("--compact", "-c", action="store_true", help="Deduplicate fields and minify JSON when --json or -o is set")
    parser.add_argument("-o", "--output", help="Write JSON to file and print compact summary")

    args = parser.parse_args()
    raw_actions_str = args.actions or (args.action if args.action and "," in args.action else None)
    if not raw_actions_str and not args.action:
        parser.error("Provide positional <action> or --actions <a1,a2,...>")

    target_repo = resolve_source_root(args.repo)
    engine = MethodDiscoveryEngine(target_repo)
    if raw_actions_str:
        action_list = [a.strip() for a in raw_actions_str.split(",") if a.strip()]
        batch_results = [engine.discover_and_evaluate(act, args.scope, level=args.level) for act in action_list]
        res: Dict[str, Any] = {
            "batch": True,
            "count": len(batch_results),
            "results": batch_results,
        }
        is_batch = True
    else:
        res = engine.discover_and_evaluate(args.action, args.scope, level=args.level)
        if args.adaptive_spec:
            spec_p = Path(args.adaptive_spec)
            spec_txt = spec_p.read_text(encoding="utf-8", errors="ignore") if spec_p.is_file() else str(args.adaptive_spec)
            snippets = engine.discover_adaptive_core_snippets(
                spec_txt,
                entry_actions=[args.action] if args.action else None,
                max_snippets=args.max_snippets,
            )
            res["adaptive_snippets"] = snippets
            if engine.last_traversal_report:
                res["traversal_report"] = engine.last_traversal_report
        is_batch = False
    engine.close()

    def _to_compact_out(payload_obj: Dict[str, Any]) -> Dict[str, Any]:
        if is_batch:
            return {
                "batch": True,
                "count": payload_obj["count"],
                "results": [_compact_discovery_payload(item) for item in payload_obj["results"]],
            }
        return _compact_discovery_payload(payload_obj)

    if args.output:
        out_p = Path(args.output)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_payload = _to_compact_out(res) if args.compact else res
        with open(out_p, "w", encoding="utf-8") as f:
            if args.compact:
                json.dump(out_payload, f, separators=(",", ":"), ensure_ascii=False)
            else:
                json.dump(out_payload, f, indent=2, ensure_ascii=False)
        if is_batch:
            print(f"[SAVED] Batch discovery ({res['count']} actions) -> {out_p}")
        elif args.compact:
            print(f"[SAVED] {res['action']} | {res['classification']} -> {out_p}")
        else:
            print(f"[DISCOVERY] Action: '{res['action']}' | Result: {res['classification']} | Source: {res.get('discovery_source', 'N/A')}")
            print(f"Saved full discovery context to: {out_p}")
    elif args.json:
        if args.compact:
            print(json.dumps(_to_compact_out(res), separators=(",", ":"), ensure_ascii=False))
        else:
            print(json.dumps(res, indent=2, ensure_ascii=False))
    elif is_batch:
        for item in res["results"]:
            print(f"- {item['action']}: {item['classification']} ({item['status']})")
    else:
        print(f"=== METHOD DISCOVERY: '{res['action']}' ===")
        print(f"Classification : {res['classification']}")
        print(f"Reason         : {res['reason']}")
        if res.get("candidate"):
            c = res["candidate"]
            print(f"Candidate      : [{c['kind']}] {c['name']} ({c['file_path']}#L{c['start_line']}-L{c['end_line']})")
            if res.get("progressive_context", {}).get("signature"):
                print(f"Signature      : {res['progressive_context']['signature']}")
        sys.exit(0 if res["status"] == "FOUND" else 1)
