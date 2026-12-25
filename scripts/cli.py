#!/usr/bin/env python3
"""
scripts/cli.py
Unified cross-workspace CLI entry point (`qa-agent`) for the QA Agent System plugin.
Allows invoking all plugin utilities from any project workspace without copying `scripts/`.
"""

import os
import sys
import runpy
from pathlib import Path
from typing import Dict, List, Optional

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PLUGIN_ROOT / "scripts"

SUBCOMMANDS: Dict[str, str] = {
    "state": "state_manager.py",
    "quality-gate": "quality_gate.py",
    "lint": "lint_test_code.py",
    "export-testcases": "export_testcases.py",
    "read-approved": "read_approved_testcases.py",
    "traceability": "traceability_validator.py",
    "path-coverage": "path_coverage_validator.py",
    "verify-images": "verify_and_embed_images.py",
    "discover": "codegraph_discovery.py",
    "preflight": "codegraph_preflight.py",
    "quick-audit": "quick_audit.py",
    "scan-bugs": "bug_scanner.py",
    "learn": "learn_manager.py",
    "benchmark": "token_benchmark.py",
    "eval": "eval_runner.py",
    "workspace": "workspace_config.py",
    "validate": "validate_system.py",
    "hook": "antigravity_hook.py",
}


def _print_help() -> None:
    lines = [
        "Usage: qa-agent <subcommand> [args...]",
        "",
        "QA Agent System — Unified Cross-Workspace CLI",
        f"Plugin Root: {PLUGIN_ROOT}",
        "",
        "Available subcommands:",
    ]
    for name, script in SUBCOMMANDS.items():
        lines.append(f"  {name:<18} -> scripts/{script}")
    lines.append(f"  {'path':<18} -> print plugin root or resolve asset path")
    lines.append("")
    lines.append("Example: qa-agent state validate")
    lines.append("Example: qa-agent quality-gate tests/specs/order.spec.ts")
    lines.append("Example: qa-agent path rules/AGENTS.md")
    print("\n".join(lines))


def _handle_path_subcommand(args: List[str]) -> int:
    """Resolve PLUGIN_ROOT or a relative asset inside PLUGIN_ROOT with path-traversal guard."""
    plugin_root = PLUGIN_ROOT.resolve()
    if not args:
        print(plugin_root)
        return 0
    if args[0] in ("-h", "--help"):
        print("Usage: qa-agent path [relative_asset]")
        return 0
    if len(args) > 1:
        print("[ERROR] Usage: qa-agent path [relative_asset]", file=sys.stderr)
        return 2

    rel = args[0]
    if Path(rel).is_absolute():
        print(f"[ERROR] Path traversal rejected: '{rel}' must be relative to plugin root.", file=sys.stderr)
        return 1

    target = (plugin_root / rel).resolve()
    try:
        target.relative_to(plugin_root)
    except ValueError:
        print(f"[ERROR] Path traversal rejected: '{rel}' escapes plugin root.", file=sys.stderr)
        return 1

    if not target.exists():
        print(f"[ERROR] Missing plugin asset: {target}", file=sys.stderr)
        return 1

    print(target)
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    """Dispatch `qa-agent <subcommand>` while preserving the caller's working directory."""
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help", "help"):
        if "--compact" in args or "-c" in args:
            print(f"qa-agent subcommands: {', '.join([*SUBCOMMANDS.keys(), 'path'])}")
            return 0
        _print_help()
        return 0

    subcmd = args[0].strip().lower()
    if subcmd == "path":
        return _handle_path_subcommand(args[1:])

    if subcmd not in SUBCOMMANDS:
        valid = ", ".join([*SUBCOMMANDS.keys(), "path"])
        print(f"[ERROR] Unknown subcommand '{args[0]}'. Available: {valid}", file=sys.stderr)
        return 2

    script_path = SCRIPTS_DIR / SUBCOMMANDS[subcmd]
    if not script_path.is_file():
        print(f"[ERROR] Missing plugin script: {script_path}", file=sys.stderr)
        return 1

    # Ensure imports inside individual scripts work regardless of caller cwd
    for import_root in (str(SCRIPTS_DIR), str(PLUGIN_ROOT)):
        if import_root not in sys.path:
            sys.path.insert(0, import_root)

    prev_argv = sys.argv
    sys.argv = [str(script_path), *args[1:]]
    try:
        runpy.run_path(str(script_path), run_name="__main__")
        return 0
    except SystemExit as exc:
        if isinstance(exc.code, int):
            return exc.code
        if exc.code is None:
            return 0
        print(str(exc.code), file=sys.stderr)
        return 1
    finally:
        sys.argv = prev_argv


if __name__ == "__main__":
    sys.exit(main())
