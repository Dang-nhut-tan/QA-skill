#!/usr/bin/env python3
"""
scripts/workspace_config.py
Dual-root workspace & per-project Quality Gate configuration loader (`qa-workspace.json`).
Enables separating an isolated QA repo (`qa_root`) from a read-only Dev repo (`source_root`),
and toggling project-specific rules such as `PW-006` (`no_comments`) without modifying plugin code.
"""

from __future__ import annotations

import argparse
import getpass
import json
import logging
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

CONFIG_FILENAME = "qa-workspace.json"
PLUGIN_ROOT = Path(__file__).resolve().parent.parent
CI_TEMPLATE_PATH = PLUGIN_ROOT / "templates" / "github-actions-playwright.yml"
ENV_TEMPLATE_PATH = PLUGIN_ROOT / "templates" / "env.local.example"
PRE_COMMIT_HOOK_PATH = PLUGIN_ROOT / "scripts" / "hooks" / "pre-commit"
DEFAULT_CI_WORKFLOW_REL = Path(".github") / "workflows" / "playwright.yml"
DEFAULT_COMMENT_SUFFIXES: Tuple[str, ...] = (
    ".spec.ts",
    ".spec.js",
    ".test.ts",
    ".test.js",
    ".page.ts",
    ".page.js",
    ".client.ts",
    ".client.js",
    ".fixture.ts",
    ".fixture.js",
    ".factory.ts",
    ".factory.js",
    ".model.ts",
    ".model.js",
    ".setup.ts",
    ".setup.js",
)


def is_comment_checked_path(target: Any, suffixes: Tuple[str, ...]) -> bool:
    """Return True when target matches comment_check_suffixes or is a JS/TS file under utils/."""
    if not suffixes:
        return False
    norm = str(target).replace("\\", "/").strip().lower()
    if norm.endswith(suffixes):
        return True
    if norm.endswith((".ts", ".tsx", ".js", ".mjs")):
        parts = [p for p in norm.split("/") if p]
        return "utils" in parts
    return False
REQUIRED_GITIGNORE_ENTRIES: Tuple[str, ...] = (
    "node_modules/",
    "playwright-report/",
    "test-results/",
    "blob-report/",
    "playwright/.auth/",
    ".codegraph/",
    ".env",
    ".env.*",
    "!.env.example",
    "*.bak",
)
ENV_LOCAL_SECRET_EXCLUDES: Tuple[str, ...] = (
    ".env",
    ".env.local",
    ".env.*.local",
    "playwright/.auth/",
)
ENV_KEYS_ORDER: Tuple[str, ...] = (
    "BASE_URL",
    "STAGING_URL",
    "API_BASE_URL",
    "AUTH_LOGIN_PATH",
    "TEST_USER",
    "TEST_PASSWORD",
    "PLAYWRIGHT_STORAGE_STATE",
)
_ENV_PLACEHOLDER_MARKERS = frozenset({
    "",
    "<set-local-or-staging-password>",
    "changeme",
    "your-password",
    "your_password",
    "placeholder",
    "example",
    "todo",
    "tbd",
    "xxx",
    "dummy",
})
NON_DISABLEABLE_RULES = frozenset({
    "SEC-001", "SEC-002", "SEC-003", "IO-001",
    "PW-001", "PW-002", "PW-003", "PW-004", "PW-007",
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


def ensure_qa_gitignore(target_dir: Path) -> Path:
    """Ensure `.gitignore` (and `.git/info/exclude` if repo initialized) blocks `.env.*` and `playwright/.auth/`."""
    target_dir = target_dir.resolve()
    gitignore = target_dir / ".gitignore"
    existing = gitignore.read_text(encoding="utf-8") if gitignore.is_file() else ""
    existing_lines = {line.strip() for line in existing.splitlines() if line.strip()}
    missing = [entry for entry in REQUIRED_GITIGNORE_ENTRIES if entry not in existing_lines]
    if not gitignore.exists() or missing:
        prefix = "" if (not existing or existing.endswith("\n")) else "\n"
        addition = "\n".join(missing) + ("\n" if missing else "")
        gitignore.write_text(f"{existing}{prefix}{addition}", encoding="utf-8")

    if (target_dir / ".git" / "info").is_dir():
        for entry in ENV_LOCAL_SECRET_EXCLUDES:
            ensure_git_info_exclude(target_dir, entry)

    return gitignore


def install_pre_commit_hook(target_dir: Path, force: bool = False) -> bool:
    """Install the QA pre-commit Quality Gate + SEC-003 hook when `.git/hooks` exists."""
    target_dir = target_dir.resolve()
    hooks_dir = target_dir / ".git" / "hooks"
    if not hooks_dir.is_dir() or not PRE_COMMIT_HOOK_PATH.is_file():
        return False
    hook_dest = hooks_dir / "pre-commit"
    if not hook_dest.exists() or force:
        hook_dest.write_text(PRE_COMMIT_HOOK_PATH.read_text(encoding="utf-8"), encoding="utf-8")
        if os.name != "nt":
            try:
                os.chmod(hook_dest, 0o755)
            except OSError as exc:
                logger.debug("Unable to chmod %s: %s", hook_dest, exc)
    return hook_dest.is_file()


def _parse_env_file(env_path: Path) -> Dict[str, str]:
    """Parse KEY=VALUE lines from an env file without logging values."""
    parsed: Dict[str, str] = {}
    if not env_path.is_file():
        return parsed
    try:
        lines = env_path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        logger.debug("Unable to read env file %s: %s", env_path, exc)
        return parsed

    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if not key:
            continue
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        parsed[key] = val
    return parsed


def is_env_gitignored(target_dir: Path) -> Tuple[bool, bool]:
    """Return `(is_ignored, is_tracked)` for `.env.local` in `target_dir`."""
    target_dir = target_dir.resolve()
    gitignore = target_dir / ".gitignore"
    text_ignored = False
    if gitignore.is_file():
        try:
            lines = {line.strip() for line in gitignore.read_text(encoding="utf-8").splitlines() if line.strip()}
            text_ignored = (
                ".env" in lines
                and (".env.*" in lines or ".env.local" in lines)
                and ("playwright/.auth/" in lines or "playwright/.auth" in lines)
            )
        except OSError as exc:
            logger.debug("Unable to read %s: %s", gitignore, exc)

    if not (target_dir / ".git").exists():
        return text_ignored, False

    try:
        tracked_res = subprocess.run(
            ["git", "ls-files", "--error-unmatch", ".env.local"],
            cwd=str(target_dir),
            capture_output=True,
            text=True,
        )
        if tracked_res.returncode == 0:
            return False, True

        ignored_res = subprocess.run(
            ["git", "check-ignore", "-q", ".env.local"],
            cwd=str(target_dir),
            capture_output=True,
            text=True,
        )
        return ignored_res.returncode == 0, False
    except (OSError, subprocess.SubprocessError) as exc:
        logger.debug("Git ignore inspection fallback in %s: %s", target_dir, exc)
        return text_ignored, False


def _is_real_env_value(raw_value: Optional[str]) -> bool:
    if raw_value is None:
        return False
    val = raw_value.strip()
    if not val:
        return False
    if val.lower() in _ENV_PLACEHOLDER_MARKERS:
        return False
    if val.startswith("<") and val.endswith(">"):
        return False
    return True


def inspect_env_status(target_dir: Path) -> Dict[str, Any]:
    """Inspect `.env.example` and `.env.local` readiness without ever returning secret values."""
    target_dir = target_dir.resolve()
    env_example = target_dir / ".env.example"
    env_local = target_dir / ".env.local"
    has_env_example = env_example.is_file()
    has_env_local = env_local.is_file()

    parsed = _parse_env_file(env_local) if has_env_local else {}
    configured_keys = [k for k in ENV_KEYS_ORDER if _is_real_env_value(parsed.get(k))]

    missing_keys: List[str] = []
    if not (_is_real_env_value(parsed.get("BASE_URL")) or _is_real_env_value(parsed.get("STAGING_URL"))):
        missing_keys.append("BASE_URL|STAGING_URL")
    if not _is_real_env_value(parsed.get("TEST_USER")):
        missing_keys.append("TEST_USER")
    if not _is_real_env_value(parsed.get("TEST_PASSWORD")):
        missing_keys.append("TEST_PASSWORD")

    env_gitignored, env_tracked_in_git = is_env_gitignored(target_dir)
    return {
        "has_env_example": has_env_example,
        "has_env_local": has_env_local,
        "env_local_configured": has_env_local and len(missing_keys) == 0,
        "configured_keys": configured_keys,
        "missing_keys": missing_keys,
        "env_gitignored": env_gitignored,
        "env_tracked_in_git": env_tracked_in_git,
        "has_playwright_local": (target_dir / "node_modules" / "@playwright" / "test").is_dir(),
    }


def write_env_files(
    target_dir: Path,
    force: bool = False,
    values: Optional[Dict[str, Optional[str]]] = None,
) -> Tuple[Path, Path]:
    """Create/update `.env.example` and gitignored `.env.local` after hardening git ignore & pre-commit."""
    target_dir = target_dir.resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    ensure_qa_gitignore(target_dir)
    install_pre_commit_hook(target_dir, force=False)

    env_example = target_dir / ".env.example"
    if not ENV_TEMPLATE_PATH.is_file():
        raise FileNotFoundError(f"Missing env template: {ENV_TEMPLATE_PATH}")
    if not env_example.exists() or force:
        env_example.write_text(ENV_TEMPLATE_PATH.read_text(encoding="utf-8"), encoding="utf-8")

    env_local = target_dir / ".env.local"
    header = (
        "# LOCAL ONLY — GITIGNORED — DO NOT COMMIT OR PUSH TO GITHUB\n"
        "# Only use local/test/staging credentials — NEVER production credentials.\n\n"
    )

    def _sanitize_env_value(raw: Optional[str]) -> str:
        if raw is None:
            return ""
        return str(raw).replace("\r", "").replace("\n", "")

    if values is None:
        if not env_local.exists() or force:
            defaults = {
                "BASE_URL": "",
                "STAGING_URL": "",
                "API_BASE_URL": "",
                "AUTH_LOGIN_PATH": "/login",
                "TEST_USER": "",
                "TEST_PASSWORD": "",
                "PLAYWRIGHT_STORAGE_STATE": "playwright/.auth/user.json",
            }
            body = "\n".join(f"{k}={defaults[k]}" for k in ENV_KEYS_ORDER) + "\n"
            env_local.write_text(header + body, encoding="utf-8")
    else:
        existing_map = _parse_env_file(env_local) if env_local.is_file() else {}
        merged: Dict[str, str] = {}
        for k, v in existing_map.items():
            merged[k] = _sanitize_env_value(v)
        if "AUTH_LOGIN_PATH" not in merged:
            merged["AUTH_LOGIN_PATH"] = "/login"
        if "PLAYWRIGHT_STORAGE_STATE" not in merged:
            merged["PLAYWRIGHT_STORAGE_STATE"] = "playwright/.auth/user.json"
        for k, v in values.items():
            if v is not None:
                merged[k] = _sanitize_env_value(v)

        lines_out: List[str] = []
        for k in ENV_KEYS_ORDER:
            lines_out.append(f"{k}={merged.get(k, '')}")
        for k, v in merged.items():
            if k not in ENV_KEYS_ORDER:
                lines_out.append(f"{k}={v}")
        env_local.write_text(header + "\n".join(lines_out) + "\n", encoding="utf-8")

    if os.name != "nt" and env_local.is_file():
        try:
            os.chmod(env_local, 0o600)
        except OSError as exc:
            logger.debug("Unable to chmod %s: %s", env_local, exc)

    return env_local, env_example


DEFAULT_TSCONFIG: Dict[str, Any] = {
    "compilerOptions": {
        "target": "ES2022",
        "module": "CommonJS",
        "esModuleInterop": True,
        "strict": True,
        "skipLibCheck": True,
        "noEmit": True,
        "types": ["node"],
    }
}


def install_playwright_local(target_dir: Path, install_browser: bool = True) -> Tuple[bool, str]:
    """Bootstrap local `package.json`, `@playwright/test`, `dotenv`, `typescript`, `@types/node`, `tsconfig.json`, and Chromium."""
    target_dir = target_dir.resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    npm_bin = shutil.which("npm")
    if not npm_bin:
        return False, "npm not found on PATH"

    try:
        if not (target_dir / "package.json").is_file():
            res_init = subprocess.run(
                [npm_bin, "init", "-y"],
                cwd=str(target_dir),
                capture_output=True,
                text=True,
                timeout=30,
            )
            if res_init.returncode != 0:
                err = (res_init.stderr or res_init.stdout or "npm init failed").strip().splitlines()[0][:120]
                return False, f"npm init -y failed: {err}"

        pw_pkg_dir = target_dir / "node_modules" / "@playwright" / "test"
        ts_pkg_dir = target_dir / "node_modules" / "typescript"
        types_node_dir = target_dir / "node_modules" / "@types" / "node"
        if not (pw_pkg_dir.is_dir() and ts_pkg_dir.is_dir() and types_node_dir.is_dir()):
            res_pkg = subprocess.run(
                [npm_bin, "install", "-D", "@playwright/test", "dotenv", "typescript", "@types/node"],
                cwd=str(target_dir),
                capture_output=True,
                text=True,
                timeout=180,
            )
            if res_pkg.returncode != 0:
                err = (res_pkg.stderr or res_pkg.stdout or "npm install failed").strip().splitlines()[0][:120]
                return False, f"npm install -D @playwright/test dotenv typescript @types/node failed: {err}"

        tsconfig_path = target_dir / "tsconfig.json"
        if not tsconfig_path.exists():
            tsconfig_path.write_text(
                json.dumps(DEFAULT_TSCONFIG, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )

        if install_browser:
            npx_bin = shutil.which("npx")
            if npx_bin:
                res_br = subprocess.run(
                    [npx_bin, "playwright", "install", "chromium"],
                    cwd=str(target_dir),
                    capture_output=True,
                    text=True,
                    timeout=180,
                )
                if res_br.returncode != 0:
                    err = (res_br.stderr or res_br.stdout or "browser install failed").strip().splitlines()[0][:120]
                    return False, f"npx playwright install chromium failed: {err}"

        return True, "Playwright CLI, TypeScript & @playwright/test ready"
    except (OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)


def init_workspace(
    target_dir: Path,
    source_root: str,
    no_comments: bool = False,
    allow_directives: bool = True,
    write_agents_md: bool = False,
    git_init: bool = False,
    write_ci: bool = False,
    write_env: bool = False,
    install_playwright: bool = False,
    force: bool = False,
) -> Path:
    """Create `qa-workspace.json` (and optional `AGENTS.md` / `.git` repo / CI workflow / `.env.local`) inside target_dir."""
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
                "- **QA Artifacts Repo (WRITE HERE):** `.` — Store `.qa-state*.json`, module deliverables in `reports/<module>/` (`module-context.md`, `<module>-gaps.md`, `<module>-testcases.xlsx`, `automation-summary.md`, `evidence/`), and automation code in `tests/`, `pages/`, `api/`, `fixtures/`, `data/`, `utils/`.\n"
                f"- **Project Rules:** Managed in `{CONFIG_FILENAME}` (`qa-agent preflight` and `qa-agent discover` auto-resolve `source_root`).\n",
                encoding="utf-8",
            )

    if git_init and not (target_dir / ".git").exists():
        try:
            subprocess.run(["git", "init"], cwd=str(target_dir), capture_output=True, text=True, check=True)
        except (OSError, subprocess.SubprocessError) as exc:
            logger.warning("git init failed in %s: %s", target_dir, exc)

    if (target_dir / ".git").exists() or git_init:
        ensure_qa_gitignore(target_dir)
        install_pre_commit_hook(target_dir, force=force)

    if write_env:
        write_env_files(target_dir, force=force)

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

    if install_playwright:
        ok_pw, msg_pw = install_playwright_local(target_dir)
        if not ok_pw:
            logger.warning("Playwright local bootstrap skipped/failed in %s: %s", target_dir, msg_pw)

    return cfg_path


def _print_workspace_summary(target_dir: Path, as_json: bool = False, compact: bool = False) -> None:
    cfg = load_workspace_config(target_dir)
    cfg["source_root_exists"] = Path(cfg["source_root"]).is_dir()
    qa_root_path = Path(cfg["qa_root"])
    workflows = find_github_workflows(qa_root_path)
    rel_workflows = [w.relative_to(qa_root_path).as_posix() for w in workflows]
    cfg["has_github_ci"] = bool(rel_workflows)
    cfg["github_workflows"] = rel_workflows
    env_status = inspect_env_status(qa_root_path)
    cfg.update(env_status)
    has_git = (qa_root_path / ".git").exists()
    has_pre_commit = (qa_root_path / ".git" / "hooks" / "pre-commit").is_file()
    cfg["has_pre_commit_hook"] = has_pre_commit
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
        if env_status["env_tracked_in_git"]:
            cred_display = f"[WARN: TRACKED IN GIT] Run `git rm --cached .env.local` | missing={env_status['missing_keys'] or 'none'}"
        elif env_status["env_local_configured"]:
            cred_display = f"configured | gitignored={env_status['env_gitignored']}"
        elif env_status["has_env_local"]:
            missing_str = ", ".join(env_status["missing_keys"])
            cred_display = f"template (fill: {missing_str}) | gitignored={env_status['env_gitignored']}"
        else:
            cred_display = "missing (use --write-env)"
        print(f"Credentials (.env): {cred_display}")
        pw_display = "ready" if env_status["has_playwright_local"] else "missing (run: npm init -y && npm i -D @playwright/test dotenv typescript @types/node && npx playwright install chromium)"
        print(f"Playwright Local  : {pw_display}")
        if not has_git:
            hook_display = "no .git repo"
        elif has_pre_commit:
            hook_display = "installed"
        else:
            hook_display = "missing (run: qa-agent workspace install-hook)"
        print(f"Pre-commit Hook   : {hook_display}")


def handle_set_env(args: argparse.Namespace) -> int:
    """Safely configure `.env.local` credentials without ever exposing secrets or committing to Git."""
    try:
        from scripts.state_manager import classify_environment
    except ImportError:
        from state_manager import classify_environment

    target_dir = Path(args.dir).resolve()
    has_flag_value = any([
        args.base_url is not None,
        args.staging_url is not None,
        args.api_url is not None,
        args.login_path is not None,
        args.user is not None,
        args.password_env is not None,
        args.password_stdin,
        args.storage_state is not None,
    ])
    interactive = bool(args.interactive or (not has_flag_value and sys.stdin.isatty()))

    updates: Dict[str, Optional[str]] = {}
    if interactive:
        print("[SECURITY] Enter LOCAL/TEST/STAGING credentials only (NEVER production). `.env.local` stays gitignored.")
        base_in = input("BASE_URL (e.g. http://localhost:5173, blank to keep): ").strip()
        if base_in:
            updates["BASE_URL"] = base_in
        staging_in = input("STAGING_URL (optional, blank to keep): ").strip()
        if staging_in:
            updates["STAGING_URL"] = staging_in
        api_in = input("API_BASE_URL (e.g. http://localhost:3001, blank to keep): ").strip()
        if api_in:
            updates["API_BASE_URL"] = api_in
        login_in = input("AUTH_LOGIN_PATH (default /login, blank to keep): ").strip()
        if login_in:
            updates["AUTH_LOGIN_PATH"] = login_in
        user_in = input("TEST_USER (blank to keep): ").strip()
        if user_in:
            updates["TEST_USER"] = user_in
        pw_in = getpass.getpass("TEST_PASSWORD (hidden, blank to keep): ")
        if pw_in:
            updates["TEST_PASSWORD"] = pw_in

    if args.base_url is not None:
        updates["BASE_URL"] = args.base_url.strip()
    if args.staging_url is not None:
        updates["STAGING_URL"] = args.staging_url.strip()
    if args.api_url is not None:
        updates["API_BASE_URL"] = args.api_url.strip()
    if args.login_path is not None:
        updates["AUTH_LOGIN_PATH"] = args.login_path.strip()
    if args.user is not None:
        updates["TEST_USER"] = args.user.strip()
    if args.storage_state is not None:
        updates["PLAYWRIGHT_STORAGE_STATE"] = args.storage_state.strip()

    if args.password_env is not None:
        env_var_name = args.password_env.strip()
        env_secret = os.environ.get(env_var_name)
        if env_secret is None:
            print(f"[ERROR] Environment variable '{env_var_name}' is not set.", file=sys.stderr)
            return 1
        updates["TEST_PASSWORD"] = env_secret
    elif args.password_stdin:
        updates["TEST_PASSWORD"] = sys.stdin.readline().rstrip("\r\n")

    for url_key in ("BASE_URL", "STAGING_URL", "API_BASE_URL"):
        candidate_url = (updates.get(url_key) or "").strip()
        if candidate_url:
            env_info = classify_environment(candidate_url)
            if env_info.get("tier") == "production" and not args.allow_production:
                print(
                    f"[ERROR] Production-tier URL blocked by QA-005 for {url_key} ({candidate_url}). "
                    "Use local/test/staging URLs (or pass --allow-production only if explicitly intended).",
                    file=sys.stderr,
                )
                return 1

    _, is_tracked_before = is_env_gitignored(target_dir)
    if is_tracked_before:
        print(
            "[ERROR] .env.local is tracked in git! Run: git rm --cached .env.local",
            file=sys.stderr,
        )
        return 1

    env_local, _ = write_env_files(target_dir, values=updates)
    is_ignored, is_tracked = is_env_gitignored(target_dir)
    if is_tracked:
        print(
            "[ERROR] .env.local is tracked in git! Run: git rm --cached .env.local",
            file=sys.stderr,
        )
        return 1

    saved_map = _parse_env_file(env_local)
    pw_status = "***SET***" if _is_real_env_value(saved_map.get("TEST_PASSWORD")) else "(empty)"
    print(f"[OK] Updated {env_local}")
    print(f"BASE_URL          : {saved_map.get('BASE_URL') or '(empty)'}")
    print(f"STAGING_URL       : {saved_map.get('STAGING_URL') or '(empty)'}")
    print(f"API_BASE_URL      : {saved_map.get('API_BASE_URL') or '(empty)'}")
    print(f"AUTH_LOGIN_PATH   : {saved_map.get('AUTH_LOGIN_PATH') or '/login'}")
    print(f"TEST_USER         : {saved_map.get('TEST_USER') or '(empty)'}")
    print(f"TEST_PASSWORD     : {pw_status}")
    print(f"Git ignore verified: {is_ignored}")
    return 0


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
    p_init.add_argument("--write-env", action="store_true", help="Generate .env.example and gitignored .env.local for Step 3 test credentials")
    p_init.add_argument("--install-playwright", action="store_true", help="Bootstrap package.json, @playwright/test, dotenv, typescript, @types/node, tsconfig.json, and Chromium")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing qa-workspace.json")

    p_show = sub.add_parser("show", help="Print effective resolved workspace configuration")
    p_show.add_argument("--dir", default=".", help="Directory to resolve from (default: current directory)")
    p_show.add_argument("--json", action="store_true", help="Output machine-readable JSON")
    p_show.add_argument("--compact", "-c", action="store_true", help="Minify JSON output when --json is set")

    p_env = sub.add_parser("set-env", help="Configure gitignored .env.local test credentials safely")
    p_env.add_argument("--dir", default=".", help="Target QA workspace directory (default: current directory)")
    p_env.add_argument("--base-url", default=None, help="Target frontend BASE_URL (local/test/staging)")
    p_env.add_argument("--staging-url", default=None, help="Optional STAGING_URL")
    p_env.add_argument("--api-url", default=None, help="Optional API_BASE_URL")
    p_env.add_argument("--login-path", default=None, help="Login route path (default: /login)")
    p_env.add_argument("--user", default=None, help="TEST_USER login identifier")
    p_env.add_argument("--password-env", default=None, help="Name of env var containing TEST_PASSWORD")
    p_env.add_argument("--password-stdin", action="store_true", help="Read TEST_PASSWORD from stdin (first line)")
    p_env.add_argument("--storage-state", default=None, help="PLAYWRIGHT_STORAGE_STATE path")
    p_env.add_argument("--interactive", action="store_true", help="Prompt interactively using hidden password input")
    p_env.add_argument("--allow-production", action="store_true", help="Allow production-tier URLs (use with caution)")

    p_hook = sub.add_parser("install-hook", help="Install `.git/hooks/pre-commit` Quality Gate + SEC-003 hook")
    p_hook.add_argument("--dir", default=".", help="Target QA workspace directory (default: current directory)")
    p_hook.add_argument("--force", action="store_true", help="Overwrite an existing pre-commit hook")

    p_pw = sub.add_parser("install-playwright", help="Bootstrap local @playwright/test, dotenv, typescript, @types/node, tsconfig.json, and Chromium")
    p_pw.add_argument("--dir", default=".", help="Target QA workspace directory (default: current directory)")
    p_pw.add_argument("--skip-browser", action="store_true", help="Skip `npx playwright install chromium`")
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
                write_env=args.write_env,
                install_playwright=args.install_playwright,
                force=args.force,
            )
        except FileExistsError as exc:
            print(f"[ERROR] {exc}", file=sys.stderr)
            return 1
        print(f"[OK] Created {cfg_path}")
        _print_workspace_summary(Path(args.dir), as_json=False)
        return 0

    if args.command == "set-env":
        return handle_set_env(args)

    if args.command == "install-hook":
        target_dir = Path(args.dir).resolve()
        if not (target_dir / ".git" / "hooks").is_dir():
            print(f"[ERROR] No .git/hooks directory found in {target_dir}. Run `git init` first.", file=sys.stderr)
            return 1
        ensure_qa_gitignore(target_dir)
        installed = install_pre_commit_hook(target_dir, force=args.force)
        if not installed:
            print(f"[ERROR] Unable to install pre-commit hook in {target_dir}.", file=sys.stderr)
            return 1
        print(f"[OK] Installed pre-commit hook: {target_dir / '.git' / 'hooks' / 'pre-commit'}")
        return 0

    if args.command == "install-playwright":
        ok_pw, msg_pw = install_playwright_local(Path(args.dir), install_browser=not args.skip_browser)
        if not ok_pw:
            print(f"[ERROR] {msg_pw}", file=sys.stderr)
            return 1
        print(f"[OK] {msg_pw}")
        return 0

    _print_workspace_summary(Path(args.dir), as_json=args.json, compact=getattr(args, "compact", False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
