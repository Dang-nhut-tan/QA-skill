#!/usr/bin/env python3
"""
scripts/workspace_config.py
Dual-root workspace & per-project Quality Gate configuration loader (`qa-workspace.json`).
Enables separating an isolated QA repo (`qa_root`) from a read-only Dev repo (`source_root`),
and toggling project-specific rules such as `PW-006` (`no_comments`) without modifying plugin code.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

CONFIG_FILENAME = "qa-workspace.json"
PLUGIN_ROOT = Path(__file__).resolve().parent.parent
CI_TEMPLATE_PATH = PLUGIN_ROOT / "templates" / "github-actions-playwright.yml"
DEFAULT_CI_WORKFLOW_REL = Path(".github") / "workflows" / "playwright.yml"
DEFAULT_COMMENT_SUFFIXES: Tuple[str, ...] = (
    ".spec.ts",
    ".spec.js",
    ".test.ts",
    ".test.js",
    ".page.ts",
    ".page.js",
)
NON_DISABLEABLE_RULES = frozenset({
    "SEC-001", "SEC-002", "IO-001",
    "PW-001", "PW-002", "PW-003", "PW-004",
    "QA-001", "QA-002", "QA-003", "QA-004", "QA-005", "QA-006",
    "PY-001", "PY-002", "PY-003",
    "ARCH-001", "PERF-001", "C2-001", "C3-001",
})

_DIRECTIVE_PATTERN = re.compile(
    r"^\s*(?:@ts-(?:check|nocheck|ignore|expect-error)\b|"
    r"eslint-(?:disable|enable)(?:-(?:next-)?line)?\b|"
    r"prettier-ignore\b|istanbul\s+ignore\b|(?:v8|c8)\s+ignore\b)",
    re.IGNORECASE,
)
_REGEX_PREV_CHARS = frozenset("=(,:![!&|?{};~+-*%^<>")
_REGEX_PREV_WORDS = frozenset({"return", "case", "throw", "in", "of", "typeof", "void", "delete", "yield", "await"})


def default_workspace_config(base_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Return normalized default workspace configuration."""
    resolved_base = (base_dir or Path.cwd()).resolve()
    return {
        "version": 1,
        "config_path": None,
        "config_dir": str(resolved_base),
        "source_root": str(resolved_base),
        "qa_root": str(resolved_base),
        "is_dual_root": False,
        "quality_gate": {
            "no_comments": False,
            "allow_comment_directives": True,
            "comment_check_suffixes": list(DEFAULT_COMMENT_SUFFIXES),
            "disabled_rules": [],
        },
        "excel": {
            "language": "vi",
        },
    }


def find_workspace_config(start_dir: Optional[Path] = None) -> Optional[Path]:
    """Walk upward from start_dir (or cwd) to find the nearest `qa-workspace.json`."""
    try:
        current = (start_dir or Path.cwd()).resolve()
    except OSError:
        return None
    if current.is_file():
        current = current.parent
    for candidate_dir in (current, *current.parents):
        if not candidate_dir.is_dir():
            continue
        cfg_file = candidate_dir / CONFIG_FILENAME
        if cfg_file.is_file():
            return cfg_file
    return None


def _resolve_dir(raw_value: Optional[str], anchor_dir: Path) -> Path:
    if not raw_value or not str(raw_value).strip():
        return anchor_dir.resolve()
    p = Path(str(raw_value).strip()).expanduser()
    return (p if p.is_absolute() else (anchor_dir / p)).resolve()


def load_workspace_config(start_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Load and normalize the nearest `qa-workspace.json`, falling back safely to defaults."""
    cfg_file = find_workspace_config(start_dir)
    if cfg_file is None:
        return default_workspace_config(start_dir)

    anchor_dir = cfg_file.parent.resolve()
    defaults = default_workspace_config(anchor_dir)
    try:
        raw = json.loads(cfg_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        logger.debug("Invalid %s ignored (%s); using defaults.", cfg_file, exc)
        return defaults

    if not isinstance(raw, dict):
        return defaults

    source_root = _resolve_dir(raw.get("source_root"), anchor_dir)
    qa_root = _resolve_dir(raw.get("qa_root"), anchor_dir)

    raw_qg = raw.get("quality_gate") if isinstance(raw.get("quality_gate"), dict) else {}
    raw_suffixes = raw_qg.get("comment_check_suffixes")
    if isinstance(raw_suffixes, list) and all(isinstance(s, str) and s.strip() for s in raw_suffixes):
        suffixes = [s.strip().lower() for s in raw_suffixes]
    else:
        suffixes = list(DEFAULT_COMMENT_SUFFIXES)

    raw_disabled = raw_qg.get("disabled_rules")
    disabled_rules: List[str] = []
    if isinstance(raw_disabled, list):
        for r in raw_disabled:
            code = str(r).strip().upper()
            if code and code not in NON_DISABLEABLE_RULES and code not in disabled_rules:
                disabled_rules.append(code)

    raw_excel = raw.get("excel") if isinstance(raw.get("excel"), dict) else {}
    excel_lang = str(raw_excel.get("language") or "vi").strip().lower() or "vi"

    return {
        "version": int(raw.get("version", 1)),
        "config_path": str(cfg_file),
        "config_dir": str(anchor_dir),
        "source_root": str(source_root),
        "qa_root": str(qa_root),
        "is_dual_root": source_root != qa_root,
        "quality_gate": {
            "no_comments": bool(raw_qg.get("no_comments", False)),
            "allow_comment_directives": bool(raw_qg.get("allow_comment_directives", True)),
            "comment_check_suffixes": suffixes,
            "disabled_rules": disabled_rules,
        },
        "excel": {
            "language": excel_lang,
        },
    }


def resolve_source_root(explicit_repo: Optional[str] = None, start_dir: Optional[Path] = None) -> Path:
    """Resolve target source repository: explicit CLI arg overrides `qa-workspace.json` `source_root`."""
    if explicit_repo is not None and str(explicit_repo).strip():
        return Path(str(explicit_repo).strip()).expanduser().resolve()
    cfg = load_workspace_config(start_dir)
    return Path(cfg["source_root"]).resolve()


def resolve_qa_root(explicit_root: Optional[Path] = None, start_dir: Optional[Path] = None) -> Path:
    """Resolve QA output workspace root: explicit path overrides `qa-workspace.json` `qa_root` or cwd."""
    if explicit_root is not None:
        return Path(explicit_root).expanduser().resolve()
    cfg = load_workspace_config(start_dir)
    if cfg.get("config_path") is not None:
        return Path(cfg["qa_root"]).resolve()
    return (start_dir or Path.cwd()).resolve()


def is_path_inside(target_path: Path, root_dir: Path) -> bool:
    """Return True when target_path resolves inside root_dir."""
    try:
        target_path.resolve().relative_to(root_dir.resolve())
        return True
    except (ValueError, OSError):
        return False


def ensure_git_info_exclude(repo_dir: Path, entry: str = ".codegraph/") -> bool:
    """Locally hide `entry` in `<repo_dir>/.git/info/exclude` without touching tracked `.gitignore`."""
    git_info_dir = repo_dir.resolve() / ".git" / "info"
    if not git_info_dir.is_dir() or not os.access(git_info_dir, os.W_OK):
        return False
    exclude_file = git_info_dir / "exclude"
    normalized = entry.strip().rstrip("/")
    try:
        existing = exclude_file.read_text(encoding="utf-8") if exclude_file.is_file() else ""
        lines = [line.strip().rstrip("/") for line in existing.splitlines() if line.strip() and not line.strip().startswith("#")]
        if normalized in lines:
            return True
        prefix = "" if (not existing or existing.endswith("\n")) else "\n"
        exclude_file.write_text(f"{existing}{prefix}{entry.strip()}\n", encoding="utf-8")
        return True
    except OSError as exc:
        logger.debug("Unable to update %s: %s", exclude_file, exc)
        return False


def _can_start_regex(prefix_before_slash: str) -> bool:
    stripped = prefix_before_slash.rstrip()
    if not stripped:
        return True
    last_char = stripped[-1]
    if last_char in _REGEX_PREV_CHARS:
        return True
    word_match = re.search(r"([a-zA-Z_$][a-zA-Z0-9_$]*)$", stripped)
    return bool(word_match and word_match.group(1) in _REGEX_PREV_WORDS)


def _is_allowed_directive(comment_body: str, allow_directives: bool) -> bool:
    return allow_directives and bool(_DIRECTIVE_PATTERN.match(comment_body))


def find_js_ts_comment_lines(content: str, allow_directives: bool = True) -> List[Tuple[int, str]]:
    """
    Scan JS/TS source text and return `(line_no, snippet)` for every comment (`//` or `/* ... */`)
    outside string literals, template literals, and regex literals (never flags `https://` in strings).
    """
    hits: List[Tuple[int, str]] = []
    in_block = False
    block_start_line = 0
    block_buf: List[str] = []
    in_quote: Optional[str] = None

    for line_no, raw_line in enumerate(content.splitlines(), start=1):
        i = 0
        n = len(raw_line)
        in_regex = False
        in_regex_class = False
        while i < n:
            ch = raw_line[i]
            nxt = raw_line[i + 1] if i + 1 < n else ""

            if in_block:
                if ch == "*" and nxt == "/":
                    in_block = False
                    body = "".join(block_buf).strip()
                    if not _is_allowed_directive(body, allow_directives):
                        hits.append((block_start_line, f"/* {body[:60]} */".strip()))
                    block_buf = []
                    i += 2
                    continue
                block_buf.append(ch)
                i += 1
                continue

            if in_quote is not None:
                if ch == "\\" and i + 1 < n:
                    i += 2
                    continue
                if ch == in_quote:
                    in_quote = None
                i += 1
                continue

            if in_regex:
                if ch == "\\" and i + 1 < n:
                    i += 2
                    continue
                if ch == "[":
                    in_regex_class = True
                elif ch == "]":
                    in_regex_class = False
                elif ch == "/" and not in_regex_class:
                    in_regex = False
                i += 1
                continue

            if ch in ("'", '"', "`"):
                in_quote = ch
                i += 1
                continue

            if ch == "/" and nxt == "/":
                body = raw_line[i + 2:]
                if not _is_allowed_directive(body, allow_directives):
                    hits.append((line_no, raw_line[i:].strip()[:80]))
                break

            if ch == "/" and nxt == "*":
                in_block = True
                block_start_line = line_no
                block_buf = []
                i += 2
                continue

            if ch == "/" and _can_start_regex(raw_line[:i]):
                in_regex = True
                in_regex_class = False
                i += 1
                continue

            i += 1

        if in_block:
            block_buf.append(" ")
        if in_quote in ("'", '"'):
            in_quote = None

    if in_block:
        body = "".join(block_buf).strip()
        if not _is_allowed_directive(body, allow_directives):
            hits.append((block_start_line, f"/* {body[:60]}"))

    return hits


def find_github_workflows(target_dir: Path) -> List[Path]:
    """Return sorted existing GitHub Actions workflow files (.yml/.yaml) under target_dir."""
    workflows_dir = target_dir.resolve() / ".github" / "workflows"
    if not workflows_dir.is_dir():
        return []
    return sorted(
        [
            p
            for p in workflows_dir.iterdir()
            if p.is_file() and p.suffix.lower() in (".yml", ".yaml")
        ],
        key=lambda p: p.name.lower(),
    )


def init_workspace(
    target_dir: Path,
    source_root: str,
    no_comments: bool = False,
    allow_directives: bool = True,
    write_agents_md: bool = False,
    git_init: bool = False,
    write_ci: bool = False,
    force: bool = False,
) -> Path:
    """Create `qa-workspace.json` (and optional `AGENTS.md` / `.git` repo / CI workflow) inside target_dir."""
    target_dir = target_dir.resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = target_dir / CONFIG_FILENAME
    if cfg_path.exists() and not force:
        raise FileExistsError(f"{cfg_path} already exists (use --force to overwrite).")

    payload = {
        "version": 1,
        "source_root": source_root,
        "qa_root": ".",
        "quality_gate": {
            "no_comments": bool(no_comments),
            "allow_comment_directives": bool(allow_directives),
            "comment_check_suffixes": list(DEFAULT_COMMENT_SUFFIXES),
            "disabled_rules": [],
        },
        "excel": {
            "language": "vi",
        },
    }
    cfg_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if write_agents_md:
        agents_md = target_dir / "AGENTS.md"
        if not agents_md.exists() or force:
            agents_md.write_text(
                "# QA Workspace Instructions (Dual-Root)\n\n"
                f"- **Dev Source Repo (READ-ONLY):** `{source_root}` — NEVER write QA artifacts or edit code there.\n"
                "- **QA Artifacts Repo (WRITE HERE):** `.` — Store `.qa-state*.json`, `*-context.md`, `*-gaps.md`, `evidence/`, `*-testcases.xlsx`, and `tests/` here.\n"
                f"- **Project Rules:** Managed in `{CONFIG_FILENAME}` (`qa-agent preflight` and `qa-agent discover` auto-resolve `source_root`).\n",
                encoding="utf-8",
            )

    if git_init:
        if not (target_dir / ".git").exists():
            try:
                subprocess.run(["git", "init"], cwd=str(target_dir), capture_output=True, text=True, check=True)
            except (OSError, subprocess.SubprocessError) as exc:
                logger.warning("git init failed in %s: %s", target_dir, exc)
        gitignore = target_dir / ".gitignore"
        if not gitignore.exists():
            gitignore.write_text(
                "node_modules/\nplaywright-report/\ntest-results/\nblob-report/\n"
                "playwright/.auth/\n.codegraph/\n.env\n.env.*\n!.env.example\n*.bak\n",
                encoding="utf-8",
            )

    if write_ci:
        existing_workflows = find_github_workflows(target_dir)
        if not existing_workflows or force:
            if not CI_TEMPLATE_PATH.is_file():
                raise FileNotFoundError(f"Missing CI workflow template: {CI_TEMPLATE_PATH}")
            ci_target = target_dir / DEFAULT_CI_WORKFLOW_REL
            ci_target.parent.mkdir(parents=True, exist_ok=True)
            ci_target.write_text(CI_TEMPLATE_PATH.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            logger.info(
                "Existing GitHub Actions workflow(s) preserved in %s: %s",
                target_dir,
                ", ".join(p.name for p in existing_workflows),
            )

    return cfg_path


def _print_workspace_summary(target_dir: Path, as_json: bool = False, compact: bool = False) -> None:
    cfg = load_workspace_config(target_dir)
    cfg["source_root_exists"] = Path(cfg["source_root"]).is_dir()
    qa_root_path = Path(cfg["qa_root"])
    workflows = find_github_workflows(qa_root_path)
    rel_workflows = [w.relative_to(qa_root_path).as_posix() for w in workflows]
    cfg["has_github_ci"] = bool(rel_workflows)
    cfg["github_workflows"] = rel_workflows
    if as_json:
        if compact:
            print(json.dumps(cfg, separators=(",", ":"), ensure_ascii=False))
        else:
            print(json.dumps(cfg, indent=2, ensure_ascii=False))
    else:
        print(f"Config File       : {cfg['config_path'] or '(none — using defaults)'}")
        print(f"Dual-Root Active  : {cfg['is_dual_root']}")
        print(f"Source Root (Dev) : {cfg['source_root']} ({'OK' if cfg['source_root_exists'] else 'MISSING'})")
        print(f"QA Root (Output)  : {cfg['qa_root']}")
        print(f"PW-006 no_comments: {cfg['quality_gate']['no_comments']} (allow_directives={cfg['quality_gate']['allow_comment_directives']})")
        print(f"Disabled Rules    : {cfg['quality_gate']['disabled_rules'] or 'none'}")
        ci_display = ", ".join(rel_workflows) if rel_workflows else "missing (use --write-ci)"
        print(f"GitHub Actions CI : {ci_display}")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="qa-agent workspace",
        description="Manage dual-root `qa-workspace.json` (separate QA repo from read-only Dev source repo).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Create qa-workspace.json in the target QA workspace")
    p_init.add_argument("--source", required=True, help="Path to read-only Dev source repository")
    p_init.add_argument("--dir", default=".", help="Target QA workspace directory (default: current directory)")
    p_init.add_argument("--no-comments", action="store_true", help="Enable PW-006: block comments in Playwright test files")
    p_init.add_argument("--strict-comments", action="store_true", help="When --no-comments is enabled, also disallow @ts-/eslint directives")
    p_init.add_argument("--write-agents-md", action="store_true", help="Also generate a concise dual-root AGENTS.md pointer")
    p_init.add_argument("--git-init", action="store_true", help="Initialize git repository and QA .gitignore in target directory")
    p_init.add_argument("--write-ci", action="store_true", help="Generate .github/workflows/playwright.yml if no GitHub Actions workflow exists")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing qa-workspace.json")

    p_show = sub.add_parser("show", help="Print effective resolved workspace configuration")
    p_show.add_argument("--dir", default=".", help="Directory to resolve from (default: current directory)")
    p_show.add_argument("--json", action="store_true", help="Output machine-readable JSON")
    p_show.add_argument("--compact", "-c", action="store_true", help="Minify JSON output when --json is set")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "init":
        try:
            cfg_path = init_workspace(
                target_dir=Path(args.dir),
                source_root=args.source,
                no_comments=args.no_comments,
                allow_directives=not args.strict_comments,
                write_agents_md=args.write_agents_md,
                git_init=args.git_init,
                write_ci=args.write_ci,
                force=args.force,
            )
        except FileExistsError as exc:
            print(f"[ERROR] {exc}", file=sys.stderr)
            return 1
        print(f"[OK] Created {cfg_path}")
        _print_workspace_summary(Path(args.dir), as_json=False)
        return 0

    _print_workspace_summary(Path(args.dir), as_json=args.json, compact=getattr(args, "compact", False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
