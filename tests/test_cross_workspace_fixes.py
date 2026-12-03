"""
tests/test_cross_workspace_fixes.py
Regression tests for cross-workspace CLI, Quality Gate, Learn Manager, and packaging fixes:
- D1.1: quality_gate.py workspace_root isolation (--staged, --check-state, default scan)
- D1.2: learn_manager.py workspace-local .qa-learnings.json & merged query/list without mutating SYSTEM_ROOT
- D1.3: qa-agent path subcommand (root, valid asset, missing asset, path traversal)
- D3.1/D3.2: pyproject.toml & requirements.txt dependency decoupling + qa_agent_system package layout
"""

import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.cli import PLUGIN_ROOT, main as cli_main
from scripts.learn_manager import (
    SYSTEM_ROOT,
    approve_learning,
    list_learnings,
    propose_learning,
    query_learnings,
    resolve_skills_root,
)
from scripts.quality_gate import get_git_files, get_workspace_root, run_quality_gate


def test_quality_gate_get_workspace_root_defaults_to_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert get_workspace_root() == tmp_path.resolve()
    sub = tmp_path / "nested"
    sub.mkdir()
    assert get_workspace_root(sub) == sub.resolve()


def test_quality_gate_default_scan_and_check_state_from_tmp_path(tmp_path, monkeypatch):
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir(parents=True)
    bad_sleep = "await page." + "waitForTimeout(1000);"
    bad_spec = tests_dir / "bad.spec.ts"
    bad_spec.write_text(
        f"test('TC-001: sleep', async ({{ page }}) => {{\n  {bad_sleep}\n}});\n",
        encoding="utf-8",
    )
    bad_state = tmp_path / ".qa-state.json"
    bad_state.write_text(
        json.dumps(
            {
                "module_name": "Demo",
                "current_state": "COMPLETED",
                "artifacts": {},
                "test_runs": [],
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.chdir(tmp_path)
    code, report = run_quality_gate(target_paths=None, check_state=True)
    assert code == 1
    assert report["total_files"] == 2
    assert report["block_count"] >= 2
    expected_spec_key = str(Path("tests") / "bad.spec.ts")
    assert expected_spec_key in report["results"]
    assert ".qa-state.json" in report["results"]


def test_quality_gate_staged_from_tmp_path(tmp_path, monkeypatch):
    subprocess.run(["git", "init"], cwd=str(tmp_path), check=True, capture_output=True, text=True)
    subprocess.run(["git", "config", "user.email", "qa@example.com"], cwd=str(tmp_path), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "QA Tester"], cwd=str(tmp_path), check=True, capture_output=True)

    tests_dir = tmp_path / "tests"
    tests_dir.mkdir(parents=True)
    bad_sleep = "await page." + "waitForTimeout(1500);"
    staged_spec = tests_dir / "staged.spec.ts"
    staged_spec.write_text(
        f"test('TC-002: staged sleep', async ({{ page }}) => {{\n  {bad_sleep}\n}});\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "add", "tests/staged.spec.ts"], cwd=str(tmp_path), check=True, capture_output=True)

    monkeypatch.chdir(tmp_path)
    staged_files = get_git_files("staged")
    assert staged_files == [staged_spec.resolve()]

    rc = cli_main(["quality-gate", "--staged", "--json"])
    assert rc == 1


def test_learn_manager_clean_workspace_no_global_mutation(tmp_path, monkeypatch, capsys):
    global_learnings = SYSTEM_ROOT / "references" / "project-learnings.json"
    global_skill = SYSTEM_ROOT / "skills" / "playwright-investigation" / "SKILL.md"
    before_learnings = global_learnings.read_text(encoding="utf-8")
    before_skill = global_skill.read_text(encoding="utf-8")

    monkeypatch.delenv("QA_PROJECT_ROOT", raising=False)
    monkeypatch.chdir(tmp_path)

    # Explicit unverified root must remain strictly rejected
    with pytest.raises(RuntimeError, match="does not have a valid skills layout"):
        resolve_skills_root(explicit_root=str(tmp_path))

    proposal = propose_learning(
        title="Workspace Local Fix",
        issue="Client checkout timeout",
        root_cause="Missing response wait",
        solution="Wait for /api/checkout response",
        target_skill="playwright-investigation",
        module="Checkout",
    )
    local_file = tmp_path / ".qa-learnings.json"
    assert local_file.is_file()
    assert global_learnings.read_text(encoding="utf-8") == before_learnings

    approved = approve_learning(proposal["id"])
    assert approved["status"] == "APPLIED"
    assert global_learnings.read_text(encoding="utf-8") == before_learnings
    assert global_skill.read_text(encoding="utf-8") == before_skill

    queried = query_learnings(module_name="Checkout", target_skill="playwright-investigation", limit=20)
    ids = [item["id"] for item in queried]
    assert len(ids) == len(set(ids))
    assert any(item["title"] == "Workspace Local Fix" for item in queried)
    # Bundled global General learnings for playwright-investigation are also merged
    assert any(item["id"] == "LRN-005" for item in queried)

    capsys.readouterr()
    list_learnings(as_json=True)
    listed = json.loads(capsys.readouterr().out)
    applied_ids = [item["id"] for item in listed.get("applied", [])]
    assert len(applied_ids) == len(set(applied_ids))
    assert any(item["title"] == "Workspace Local Fix" for item in listed.get("applied", []))


def test_cli_path_subcommand_valid_missing_and_traversal(capsys):
    assert cli_main(["--help"]) == 0
    help_out = capsys.readouterr().out
    assert "path" in help_out

    assert cli_main(["path"]) == 0
    root_out = capsys.readouterr().out.strip()
    assert Path(root_out) == PLUGIN_ROOT.resolve()

    assert cli_main(["path", "rules/AGENTS.md"]) == 0
    asset_out = capsys.readouterr().out.strip()
    assert Path(asset_out) == (PLUGIN_ROOT / "rules" / "AGENTS.md").resolve()

    rc_missing = cli_main(["path", "does/not/exist.md"])
    err_missing = capsys.readouterr().err
    assert rc_missing == 1
    assert "Missing plugin asset" in err_missing

    rc_traversal = cli_main(["path", "../../etc/passwd"])
    err_traversal = capsys.readouterr().err
    assert rc_traversal == 1
    assert "Path traversal rejected" in err_traversal

    rc_abs = cli_main(["path", str(Path("/absolute/outside.txt"))])
    err_abs = capsys.readouterr().err
    assert rc_abs == 1
    assert "Path traversal rejected" in err_abs


def test_pyproject_and_requirements_packaging_hygiene():
    pyproject = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    deps = pyproject["project"]["dependencies"]
    assert all("markitdown" not in d.lower() for d in deps)
    assert "openpyxl>=3.1.2,<4" in deps

    docs_deps = pyproject["project"]["optional-dependencies"]["docs"]
    assert "markitdown[all]>=0.1.2,<1" in docs_deps

    scripts_ep = pyproject["project"]["scripts"]
    assert scripts_ep["qa-agent"] == "qa_agent_system.scripts.cli:main"
    assert scripts_ep["qa-agent-hook"] == "qa_agent_system.scripts.antigravity_hook:main"

    packages = pyproject["tool"]["setuptools"]["packages"]
    assert "scripts" not in packages
    assert "qa_agent_system" in packages
    assert "qa_agent_system.scripts" in packages

    req_lines = [
        line.strip()
        for line in (PROJECT_ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert req_lines == ["openpyxl>=3.1.2,<4"]
