#!/usr/bin/env python3
"""
scripts/codegraph_preflight.py
Preflight verification and auto-recovery engine for CodeGraph integration
in the QA Agent System.

Validates:
1. CodeGraph CLI availability.
2. Target repository validity & write permissions.
3. CodeGraph database initialization (.codegraph/codegraph.db). Auto-recovers via `codegraph init`.
4. Database health: SQLite PRAGMA integrity_check and required schema tables.
5. Index freshness: compares source file mtime against DB index epoch; auto-syncs if needed.
"""

import sys
import os
import shutil
import sqlite3
import subprocess
import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional, Tuple, List

try:
    from scripts.workspace_config import ensure_git_info_exclude, is_path_inside, load_workspace_config, resolve_source_root
except ImportError:
    from workspace_config import ensure_git_info_exclude, is_path_inside, load_workspace_config, resolve_source_root

logger = logging.getLogger(__name__)

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError) as exc:
        logger.debug("Unable to reconfigure stdout encoding: %s", exc)

CORE_TABLES = {"nodes", "edges", "files", "schema_versions"}
PROJECT_MARKERS = {
    "package.json", "tsconfig.json", "pyproject.toml",
    "requirements.txt", "go.mod", "pom.xml", ".git"
}

class CodeGraphPreflight:
    def __init__(self, repo_path: Optional[Path] = None):
        self.repo_path = Path(repo_path or ".").resolve()
        self.codegraph_dir = self.repo_path / ".codegraph"
        self.db_path = self.codegraph_dir / "codegraph.db"
        self.version = ""
        self.cli_bin = ""
        self.results: Dict[str, Any] = {
            "cli_available": False,
            "repo_valid": False,
            "db_initialized": False,
            "db_healthy": False,
            "index_freshness": False,
            "status": "NOT_READY",
            "read_only_fallback": False,
            "git_sync": "skipped",
            "diagnostics": [],
            "checks": {}
        }
        self._force_resync = False

    def _find_codegraph_cli(self) -> Optional[str]:
        # 1. System PATH
        cmd = shutil.which("codegraph")
        if cmd:
            return cmd
        
        # 2. Windows Local AppData default location
        appdata_cmd = Path.home() / "AppData" / "Local" / "codegraph" / "current" / "bin" / "codegraph.cmd"
        if appdata_cmd.exists():
            return str(appdata_cmd)

        return None

    @staticmethod
    def _cli_command(cli_bin: str, *args: str) -> List[str]:
        """Build a shell-free, cross-platform command for native or .cmd CLIs."""
        if os.name == "nt" and Path(cli_bin).suffix.lower() in {".cmd", ".bat"}:
            return [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/s", "/c", cli_bin, *args]
        return [cli_bin, *args]

    def check_cli(self) -> bool:
        has_cli, _ = self.check_cli_available()
        return has_cli

    def check_cli_available(self) -> Tuple[bool, str]:
        cli_bin = self._find_codegraph_cli()
        if not cli_bin:
            msg = "CodeGraph CLI not found in PATH or AppData. Install via: npm install -g @colbymchenry/codegraph"
            self.results["diagnostics"].append(msg)
            return False, msg

        try:
            res = subprocess.run(
                self._cli_command(cli_bin, "--version"),
                capture_output=True,
                text=True,
                timeout=10,
                shell=False
            )
            if res.returncode == 0:
                self.results["cli_available"] = True
                self.cli_bin = cli_bin
                self.version = res.stdout.strip()
                return True, self.version
            else:
                msg = f"CodeGraph CLI returned error: {res.stderr.strip()}"
                self.results["diagnostics"].append(msg)
                return False, msg
        except (OSError, subprocess.SubprocessError) as e:
            msg = f"Failed to execute CodeGraph CLI: {str(e)}"
            self.results["diagnostics"].append(msg)
            return False, msg

    def check_repository(self) -> bool:
        valid, _ = self.check_repo_validity()
        return valid

    def _resolve_active_workspace_cfg(self) -> Dict[str, Any]:
        ws_cfg = load_workspace_config()
        if not ws_cfg.get("is_dual_root"):
            repo_cfg = load_workspace_config(self.repo_path)
            if repo_cfg.get("is_dual_root"):
                return repo_cfg
        return ws_cfg

    def _is_dual_root_source_repo(self) -> bool:
        ws_cfg = self._resolve_active_workspace_cfg()
        return bool(ws_cfg.get("is_dual_root")) and is_path_inside(self.repo_path, Path(ws_cfg["source_root"]))

    def check_repo_validity(self) -> Tuple[bool, str]:
        if not self.repo_path.exists() or not self.repo_path.is_dir():
            msg = f"Target repository path does not exist or is not a directory: {self.repo_path}"
            self.results["diagnostics"].append(msg)
            return False, msg

        if not os.access(self.repo_path, os.W_OK):
            has_existing_db = self.db_path.exists() and self.db_path.stat().st_size > 0
            ws_cfg = self._resolve_active_workspace_cfg()
            if has_existing_db:
                self.results["read_only_fallback"] = True
                self.results["diagnostics"].append("Source repo is read-only; using existing .codegraph/codegraph.db")
            elif ws_cfg.get("is_dual_root"):
                self.results["read_only_fallback"] = True
                self.results["diagnostics"].append(
                    "Source repo is read-only and has no .codegraph/codegraph.db; using Python AST fallback without writing to source_root."
                )
            else:
                msg = f"Target repository path is not writable: {self.repo_path}"
                self.results["diagnostics"].append(msg)
                return False, msg

        # Check for standard project markers to prevent initializing random folders
        has_marker = any((self.repo_path / m).exists() for m in PROJECT_MARKERS)
        if not has_marker:
            has_src = any(self.repo_path.glob("*.ts")) or any(self.repo_path.glob("*.js")) or any(self.repo_path.glob("*.py"))
            if not has_src:
                msg = f"Directory does not appear to be a recognized project repository: {self.repo_path}"
                self.results["diagnostics"].append(msg)
                return False, msg

        self.results["repo_valid"] = True
        return True, "Valid repository"

    def check_db_initialized(self) -> Tuple[bool, str]:
        if self.db_path.exists() and self.db_path.stat().st_size > 0:
            self.results["db_initialized"] = True
            return True, f"Database present at {self.db_path}"
        return False, f"Database missing at {self.db_path}"

    def check_and_recover_initialization(self, auto_init: bool = True) -> bool:
        has_db, msg = self.check_db_initialized()
        if has_db:
            ensure_git_info_exclude(self.repo_path, ".codegraph/")
            return True

        if self.results.get("read_only_fallback"):
            return False

        if self._is_dual_root_source_repo():
            git_info = self.repo_path.resolve() / ".git" / "info"
            if not (git_info.is_dir() and ensure_git_info_exclude(self.repo_path, ".codegraph/")):
                self.results["read_only_fallback"] = True
                self.results["diagnostics"].append(
                    "Dual-root source repo cannot locally exclude .codegraph/ via .git/info/exclude; skipping codegraph init to keep source_root clean."
                )
                return False

        if not auto_init:
            self.results["diagnostics"].append(f"{msg} and auto-init is disabled.")
            return False

        # Auto-initialize CodeGraph inside verified repository
        if not self.cli_bin:
            cli_bin = self._find_codegraph_cli()
            if not cli_bin:
                self.results["diagnostics"].append("Cannot auto-init: CLI is unavailable.")
                return False
            self.cli_bin = cli_bin

        try:
            self.results["diagnostics"].append(f"Initializing CodeGraph in {self.repo_path} via 'codegraph init'...")
            res = subprocess.run(
                self._cli_command(self.cli_bin, "init", str(self.repo_path)),
                capture_output=True,
                text=True,
                timeout=60,
                shell=False
            )
            if res.returncode == 0 and self.db_path.exists() and self.db_path.stat().st_size > 0:
                self.results["db_initialized"] = True
                ensure_git_info_exclude(self.repo_path, ".codegraph/")
                return True
            else:
                err_msg = res.stderr.strip() or res.stdout.strip()
                self.results["diagnostics"].append(f"CodeGraph init failed: {err_msg}")
                return False
        except (OSError, subprocess.SubprocessError) as e:
            self.results["diagnostics"].append(f"Exception during CodeGraph auto-init: {str(e)}")
            return False

    def check_database_health(self) -> bool:
        healthy, _, _ = self.check_db_health()
        return healthy

    def check_db_health(self) -> Tuple[bool, str, Dict[str, Any]]:
        details: Dict[str, Any] = {"node_count": 0, "integrity": "unknown"}
        if not self.db_path.exists():
            return False, "Database file does not exist", details

        conn = None
        try:
            conn = sqlite3.connect(str(self.db_path), timeout=5)
            cur = conn.cursor()
            
            # 1. Integrity check
            integrity = cur.execute("PRAGMA quick_check").fetchone()
            if not integrity or integrity[0] != "ok":
                msg = f"SQLite integrity check failed: {integrity}"
                self.results["diagnostics"].append(msg)
                return False, msg, details
            details["integrity"] = "ok"

            # 2. Verify schema tables
            tables = {row[0] for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            missing = {"nodes", "edges", "files"} - tables
            if missing:
                msg = f"Database missing required CodeGraph tables: {missing}"
                self.results["diagnostics"].append(msg)
                return False, msg, details

            # 3. Check node count
            node_count = cur.execute("SELECT count(*) FROM nodes").fetchone()[0]
            self.results["node_count"] = node_count
            details["node_count"] = node_count

            self.results["db_healthy"] = True
            return True, "Database is healthy", details
        except (sqlite3.Error, OSError) as e:
            msg = f"Database health check error: {str(e)}"
            self.results["diagnostics"].append(msg)
            return False, msg, details
        finally:
            if conn:
                try:
                    conn.close()
                except sqlite3.Error as exc:
                    logger.warning("Failed to close CodeGraph database cleanly: %s", exc)

    def check_and_sync_freshness(self, auto_sync: bool = True) -> bool:
        if not self.results["db_healthy"]:
            return False

        try:
            conn = sqlite3.connect(str(self.db_path), timeout=5)
            cur = conn.cursor()
            res = None
            try:
                res = cur.execute("SELECT max(modified_at) FROM files").fetchone()
            except sqlite3.Error as exc:
                logger.warning("CodeGraph files table does not expose modified_at: %s", exc)
            last_indexed_epoch = res[0] if res and res[0] else 0
            conn.close()
            if last_indexed_epoch == 0 and self.db_path.exists():
                last_indexed_epoch = int(self.db_path.stat().st_mtime * 1000)

            newest_src_mtime = 0
            ignored_dirs = {
                ".git", "node_modules", "dist", "build", ".codegraph", "test-results",
                ".venv", "venv", "env", ".next", ".turbo", ".output", "vendor", "__pycache__"
            }
            for root, dirs, files in os.walk(self.repo_path):
                dirs[:] = [d for d in dirs if d not in ignored_dirs]
                for f in files:
                    if f.endswith((".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".py", ".go", ".java", ".cs", ".php")):
                        try:
                            m = int((Path(root) / f).stat().st_mtime * 1000)
                            if m > newest_src_mtime:
                                newest_src_mtime = m
                        except OSError as exc:
                            logger.warning("Unable to inspect source timestamp for %s: %s", Path(root) / f, exc)

            is_outdated = getattr(self, "_force_resync", False) or (
                (newest_src_mtime > (last_indexed_epoch + 15000))
                if newest_src_mtime > 0 and last_indexed_epoch > 0
                else False
            )

            if not is_outdated:
                self.results["index_freshness"] = True
                return True

            if not auto_sync:
                self.results["diagnostics"].append("CodeGraph index is older than source files, but auto_sync is disabled.")
                self.results["index_freshness"] = False
                return False

            if self.cli_bin:
                sync_res = subprocess.run(
                    self._cli_command(self.cli_bin, "sync", str(self.repo_path)),
                    capture_output=True,
                    text=True,
                    timeout=30,
                    shell=False
                )
                if sync_res.returncode == 0:
                    self.results["index_freshness"] = True
                    return True
                else:
                    self.results["diagnostics"].append(f"codegraph sync returned non-zero: {sync_res.stderr.strip()}")
                    self.results["index_freshness"] = False
                    return False
            else:
                self.results["diagnostics"].append("CodeGraph CLI binary not available for sync.")
                self.results["index_freshness"] = False
                return False

        except (sqlite3.Error, OSError, subprocess.SubprocessError) as e:
            self.results["diagnostics"].append(f"Freshness check warning: {str(e)}")
            self.results["index_freshness"] = False
            return False

    def sync_source_git_if_clean(self, auto_git_pull: bool = True) -> Dict[str, Any]:
        """Fast-forward pull dual-root dev source_root when working tree is clean (fail-open)."""
        if not auto_git_pull or not self._is_dual_root_source_repo():
            self.results["git_sync"] = "local"
            return {"status": "local"}
        if not (self.repo_path / ".git").exists():
            self.results["git_sync"] = "no_git"
            return {"status": "no_git"}
        git_bin = shutil.which("git")
        if not git_bin:
            self.results["git_sync"] = "no_git"
            return {"status": "no_git"}

        def _git(*git_args: str, timeout: int = 3) -> subprocess.CompletedProcess:
            return subprocess.run(
                [git_bin, *git_args],
                cwd=str(self.repo_path),
                capture_output=True,
                text=True,
                timeout=timeout,
                stdin=subprocess.DEVNULL,
                shell=False,
            )

        try:
            rem_res = _git("remote", timeout=3)
            if rem_res.returncode != 0 or not rem_res.stdout.strip():
                self.results["git_sync"] = "no_remote"
                return {"status": "no_remote"}

            st_res = _git("status", "--porcelain", timeout=3)
            if st_res.returncode != 0 or st_res.stdout.strip():
                self.results["diagnostics"].append(
                    "Dev source_root has uncommitted local changes; skipped git pull --ff-only."
                )
                self.results["git_sync"] = "dirty_skipped"
                return {"status": "dirty_skipped"}

            br_res = _git("rev-parse", "--abbrev-ref", "HEAD", timeout=3)
            branch = br_res.stdout.strip() if br_res.returncode == 0 else ""
            if not branch or branch == "HEAD":
                self.results["git_sync"] = "detached_skipped"
                return {"status": "detached_skipped"}

            old_res = _git("rev-parse", "--short", "HEAD", timeout=3)
            old_head = old_res.stdout.strip() if old_res.returncode == 0 else ""

            pull_res = _git("pull", "--ff-only", "--quiet", timeout=6)
            if pull_res.returncode == 0:
                new_res = _git("rev-parse", "--short", "HEAD", timeout=3)
                new_head = new_res.stdout.strip() if new_res.returncode == 0 else old_head
                if old_head and new_head and old_head != new_head:
                    self._force_resync = True
                    status_str = f"pulled:{old_head}->{new_head}"
                else:
                    status_str = f"up_to_date:{new_head or 'ok'}"
                self.results["git_sync"] = status_str
                return {"status": status_str}

            self.results["diagnostics"].append(
                "git pull --ff-only skipped (offline or diverged); using local source_root."
            )
            self.results["git_sync"] = "pull_skipped"
            return {"status": "pull_skipped"}
        except (OSError, subprocess.SubprocessError) as exc:
            logger.debug("Git pull skipped for %s: %s", self.repo_path, exc)
            self.results["diagnostics"].append(
                "git pull --ff-only skipped (offline or diverged); using local source_root."
            )
            self.results["git_sync"] = "pull_skipped"
            return {"status": "pull_skipped"}

    def run_preflight(self, auto_init: bool = True, auto_sync: bool = True, auto_git_pull: bool = True) -> Dict[str, Any]:
        c1 = self.check_cli()
        self.results["checks"]["cli"] = c1
        if not c1:
            return self._finalize()

        c2 = self.check_repository()
        self.results["checks"]["repo"] = c2
        if not c2:
            return self._finalize()

        self.results["checks"]["git_sync"] = self.sync_source_git_if_clean(auto_git_pull=auto_git_pull)

        c3 = self.check_and_recover_initialization(auto_init=auto_init)
        self.results["checks"]["db_initialized"] = c3
        if not c3:
            return self._finalize()

        c4 = self.check_database_health()
        self.results["checks"]["db_healthy"] = {
            "passed": c4,
            "node_count": self.results.get("node_count", 0)
        }
        if not c4:
            return self._finalize()

        c5 = self.check_and_sync_freshness(auto_sync=auto_sync)
        self.results["checks"]["index_freshness"] = c5
        if not c5:
            return self._finalize()

        self.results["status"] = "READY"
        return self._finalize()

    def _finalize(self) -> Dict[str, Any]:
        if (
            self.results["cli_available"]
            and self.results["repo_valid"]
            and self.results["db_initialized"]
            and self.results["db_healthy"]
            and self.results["index_freshness"]
        ):
            self.results["status"] = "READY"
        elif self.results.get("read_only_fallback") and self.results["repo_valid"] and not self.results["db_initialized"]:
            self.results["status"] = "FALLBACK_AST_ONLY"
        else:
            self.results["status"] = "BLOCKED"
        return self.results

    def format_compact_report(self) -> str:
        r = self.results
        summary = (
            f"[PREFLIGHT] status={r['status']} nodes={r.get('node_count', 0)} "
            f"git={r.get('git_sync', 'local')} repo={self.repo_path}"
        )
        intake = r.get("intake")
        if isinstance(intake, dict):
            summary += f" | state={intake.get('state', 'INITIALIZED')} benchmark={intake.get('benchmark_cache', 'MISS')}"
            if "hotspots" in intake:
                summary += f" hotspots={intake['hotspots']}(HIGH={intake.get('high_hotspots', 0)})"
        lines = [summary]
        if r["status"] != "READY" and r.get("diagnostics"):
            lines.append("Diagnostics: " + " | ".join(str(d) for d in r["diagnostics"][:3]))
        return "\n".join(lines)

    def format_report(self) -> str:
        r = self.results
        s_cli = "PASS" if r["cli_available"] else "FAIL"
        s_repo = "PASS" if r["repo_valid"] else "FAIL"
        s_init = "PASS" if r["db_initialized"] else "FAIL"
        s_hlth = "PASS" if r["db_healthy"] else "FAIL"
        s_frsh = "PASS" if r["index_freshness"] else "FAIL"
        if r["status"] == "READY":
            s_ctx = "READY"
        elif r["status"] == "FALLBACK_AST_ONLY":
            s_ctx = "FALLBACK_AST_ONLY (DEGRADED — AST regex only; no CodeGraph DB)"
        else:
            s_ctx = "BLOCKED"

        lines = [
            "[CodeGraph Preflight]",
            f"CLI Available       : {s_cli}",
            f"Repository Valid    : {s_repo}",
            f"Database Initialized: {s_init}",
            f"Database Healthy    : {s_hlth}",
            f"Index Freshness     : {s_frsh}",
            f"Context Discovery   : {s_ctx}"
        ]
        if r.get("node_count") is not None:
            lines.append(f"Indexed AST Nodes   : {r['node_count']:,}")
        if r["diagnostics"]:
            lines.append("\nDiagnostics / Recovery Notes:")
            for d in r["diagnostics"]:
                lines.append(f"  * {d}")
        return "\n".join(lines)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="CodeGraph Preflight & Health Verification")
    parser.add_argument("repo", nargs="?", default=None, help="Target repository path (default: qa-workspace.json source_root or current directory)")
    parser.add_argument("--no-init", action="store_true", help="Do not auto-initialize if database is missing")
    parser.add_argument("--no-sync", action="store_true", help="Do not auto-sync if database is outdated")
    parser.add_argument("--no-git-pull", action="store_true", help="Skip automatic git pull --ff-only on clean dual-root source_root")
    parser.add_argument("--init-module", default=None, help="Optionally initialize .qa-state-<module>.json and check benchmark cache in one turn")
    parser.add_argument("--mode", default="standard", choices=["quick", "standard", "critical"], help="Workflow execution mode for --init-module (default: standard)")
    parser.add_argument("--scan-target", default=None, help="Optional relative or absolute source path to pre-scan with scan-bugs during --init-module")
    parser.add_argument("--json", action="store_true", help="Output raw JSON result")
    parser.add_argument("--compact", "-c", action="store_true", help="Emit concise 1-line summary (or minified JSON with --json)")

    args = parser.parse_args()
    target_repo = resolve_source_root(args.repo)
    pf = CodeGraphPreflight(target_repo)
    res = pf.run_preflight(
        auto_init=not args.no_init,
        auto_sync=not args.no_sync,
        auto_git_pull=not args.no_git_pull,
    )

    if args.init_module and res["status"] in ("READY", "FALLBACK_AST_ONLY"):
        from scripts.state_manager import WorkflowStateManager
        mgr = WorkflowStateManager(module_name=args.init_module)
        mgr.init_state(
            args.init_module,
            {"cwd": str(Path.cwd()), "repo": str(target_repo)},
            execution_mode=args.mode,
        )
        bm_status = "HIT" if (Path.cwd() / "industry-benchmark-flows.md").is_file() else "MISS"
        intake_info: Dict[str, Any] = {
            "module": args.init_module,
            "mode": args.mode,
            "state": "INITIALIZED",
            "benchmark_cache": bm_status,
        }
        if args.scan_target:
            from scripts.bug_scanner import scan_targets
            scan_cand = Path(args.scan_target)
            if not scan_cand.is_absolute():
                cwd_cand = (Path.cwd() / scan_cand).resolve()
                scan_cand = cwd_cand if cwd_cand.exists() else (target_repo / scan_cand).resolve()
            scan_rep = scan_targets([scan_cand], base_root=target_repo)
            intake_info["hotspots"] = scan_rep["total_hotspots"]
            intake_info["high_hotspots"] = scan_rep["severity_counts"]["HIGH"]
        res["intake"] = intake_info

    if args.json:
        if args.compact:
            print(json.dumps(res, separators=(",", ":"), ensure_ascii=False))
        else:
            print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.compact:
        print(pf.format_compact_report())
    else:
        print(pf.format_report())
    sys.exit(0 if res["status"] in ("READY", "FALLBACK_AST_ONLY") else 1)
