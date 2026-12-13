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

    dev_deps = pyproject["project"]["optional-dependencies"]["dev"]
    assert any(d.lower().startswith("pyyaml") for d in dev_deps)
    assert any(d.lower().startswith("jsonschema") for d in dev_deps)

    scripts_ep = pyproject["project"]["scripts"]
    assert scripts_ep["qa-agent"] == "qa_agent_system.scripts.cli:main"
    assert scripts_ep["qa-agent-hook"] == "qa_agent_system.scripts.antigravity_hook:main"

    packages = pyproject["tool"]["setuptools"]["packages"]
    assert "scripts" not in packages
    assert "qa_agent_system" in packages
    assert "qa_agent_system.scripts" in packages

    pkg_data = pyproject["tool"]["setuptools"]["package-data"]["qa_agent_system"]
    for required_glob in (
        "plugin.json",
        "hooks.json",
        "AGENTS.md",
        "rules/*.md",
        "agents/*.md",
        "skills/*/SKILL.md",
        "references/*",
        "templates/*",
        "evals/ground_truth.json",
    ):
        assert required_glob in pkg_data, f"Missing {required_glob} from wheel package-data"

    req_lines = [
        line.strip()
        for line in (PROJECT_ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert req_lines == ["openpyxl>=3.1.2,<4"]

    req_dev_lines = [
        line.strip()
        for line in (PROJECT_ROOT / "requirements-dev.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert any(line.lower().startswith("pyyaml") for line in req_dev_lines)
    assert any(line.lower().startswith("jsonschema") for line in req_dev_lines)


def test_project_learnings_not_gitignored():
    learnings_file = PROJECT_ROOT / "references" / "project-learnings.json"
    assert learnings_file.is_file()
    payload = json.loads(learnings_file.read_text(encoding="utf-8"))
    assert isinstance(payload.get("applied"), list) and len(payload["applied"]) >= 1

    res = subprocess.run(
        ["git", "check-ignore", "references/project-learnings.json"],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
    )
    assert res.returncode == 1


def test_validate_system_playwright_cli_falls_back_to_system_root(tmp_path, monkeypatch):
    from scripts import validate_system

    real_which = validate_system.shutil.which
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        validate_system.shutil,
        "which",
        lambda cmd: None if cmd in ("playwright", "npx") else real_which(cmd),
    )

    plugin_cli = Path(validate_system.SYSTEM_ROOT) / "node_modules" / "@playwright" / "test" / "cli.js"
    if plugin_cli.is_file():
        status, msg = validate_system.check_playwright_cli()
        assert status == "WARN"
        assert "plugin node_modules" in msg

    empty_plugin = tmp_path / "empty_plugin"
    empty_plugin.mkdir()
    monkeypatch.setattr(validate_system, "SYSTEM_ROOT", empty_plugin)
    status_blocked, msg_blocked = validate_system.check_playwright_cli()
    assert status_blocked == "BLOCKED"
    assert "local/plugin node_modules" in msg_blocked


def test_learn_manager_target_skills_list_and_default_general_module(tmp_path, monkeypatch):
    """Verify target_skills list matching and missing module defaulting to 'general'."""
    monkeypatch.delenv("QA_PROJECT_ROOT", raising=False)
    monkeypatch.chdir(tmp_path)

    # Local learning without 'module' field using target_skills list
    local_store = tmp_path / ".qa-learnings.json"
    local_store.write_text(
        json.dumps(
            {
                "proposals": [],
                "applied": [
                    {
                        "id": "LRN-LOCAL-01",
                        "title": "Cross-skill general rule without explicit module",
                        "issue": "Missing module key",
                        "root_cause": "Legacy entry",
                        "solution": "Treat missing module as general",
                        "target_skills": ["automation-implementation", "playwright-investigation"],
                        "status": "APPLIED",
                        "active": True,
                    }
                ],
                "_version": 1,
            }
        ),
        encoding="utf-8",
    )

    hits_auto = query_learnings(module_name="Checkout", target_skill="automation-implementation", limit=20)
    ids_auto = {item["id"] for item in hits_auto}
    assert "LRN-LOCAL-01" in ids_auto
    assert "LRN-015" in ids_auto  # Matched via bundled target_skills list

    hits_pw = query_learnings(module_name="AnyModule", target_skill="playwright-investigation", limit=20)
    ids_pw = {item["id"] for item in hits_pw}
    assert "LRN-001" in ids_pw  # Matched via bundled target_skills list
    assert "LRN-005" in ids_pw
    assert "LRN-007" in ids_pw


def test_quality_gate_compact_and_deduplicated_fix_lines(tmp_path, capsys):
    """Verify --compact prints 1-line PASS and deduplicates repeated --> Fix lines per rule_id."""
    clean_spec = tmp_path / "clean.spec.ts"
    clean_spec.write_text(
        "test('TC-001: ok', async ({ page }) => {\n"
        "  await expect(page.getByRole('button')).toBeVisible();\n"
        "});\n",
        encoding="utf-8",
    )
    capsys.readouterr()
    rc_pass = cli_main(["quality-gate", "--compact", str(clean_spec)])
    out_pass = capsys.readouterr().out.strip()
    assert rc_pass == 0
    assert len(out_pass.splitlines()) == 1
    assert "[PASS] Quality Gate:" in out_pass

    bad_sleep = "await page." + "waitForTimeout(500);"
    bad_spec = tmp_path / "double-sleep.spec.ts"
    bad_spec.write_text(
        "test('TC-002: sleeps', async ({ page }) => {\n"
        f"  {bad_sleep}\n"
        f"  {bad_sleep}\n"
        "});\n",
        encoding="utf-8",
    )
    capsys.readouterr()
    rc_fail = cli_main(["quality-gate", "--compact", str(bad_spec)])
    out_fail = capsys.readouterr().out
    assert rc_fail == 1
    assert out_fail.count("[PW-001]") == 2
    assert out_fail.count("--> Fix (PW-001):") == 1


def test_session_start_hook_caps_at_three_cards_with_priority_and_overflow(tmp_path):
    """Verify SessionStart caps full cards at 3, prioritizes invalid/blocked states, and lists overflow."""
    from scripts.antigravity_hook import handle_session_start
    from scripts.state_manager import WorkflowStateManager

    for mod in ("alpha", "beta", "gamma"):
        mgr = WorkflowStateManager(str(tmp_path), module_name=mod)
        mgr.init_state(mod, {"root": str(tmp_path)}, execution_mode="standard")

    waiting_mgr = WorkflowStateManager(str(tmp_path), module_name="delta")
    waiting_mgr.init_state("delta", {"root": str(tmp_path)}, execution_mode="standard")
    waiting_mgr.transition("CONTEXT_DISCOVERY", "ok")
    waiting_mgr.transition("GAP_ANALYSIS", "ok")
    waiting_mgr.transition("RUNTIME_INVESTIGATION", "ok")
    waiting_mgr.transition("TESTCASE_GENERATION", "ok")
    waiting_mgr.transition("TESTCASE_REVIEW", "ok")
    waiting_mgr.transition("WAITING_FOR_APPROVED_TESTCASES", "gate2")

    invalid_file = tmp_path / ".qa-state-zeta.json"
    invalid_file.write_text(
        json.dumps({"module_name": "zeta", "current_state": "BROKEN_STATE", "execution_mode": "standard"}),
        encoding="utf-8",
    )

    res = handle_session_start({"workspacePaths": [str(tmp_path)]})
    msg = res["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert msg.count("VALID:") == 3
    assert msg.index("MODULE: zeta") < msg.index("MODULE: delta")
    assert "Other active modules:" in msg
    assert "qa-agent state validate" in msg


def test_token_benchmark_ignores_build_and_vendor_dirs(tmp_path):
    """Verify audit_plugin_tokens excludes build/, dist/, node_modules/, and telemetry/."""
    from scripts.token_benchmark import audit_plugin_tokens

    plugin_dir = tmp_path / "demo-plugin"
    (plugin_dir / "skills" / "s1").mkdir(parents=True)
    (plugin_dir / "skills" / "s1" / "SKILL.md").write_text("# Real Skill\nContent\n", encoding="utf-8")
    (plugin_dir / "build" / "lib" / "skills" / "s1").mkdir(parents=True)
    (plugin_dir / "build" / "lib" / "skills" / "s1" / "SKILL.md").write_text("# Duplicate Build\n" * 200, encoding="utf-8")
    (plugin_dir / "node_modules" / "pkg").mkdir(parents=True)
    (plugin_dir / "node_modules" / "pkg" / "schema.json").write_text('{"huge": "' + "x" * 5000 + '"}', encoding="utf-8")
    (plugin_dir / "telemetry").mkdir(parents=True)
    (plugin_dir / "telemetry" / "run.json").write_text('{"log": "' + "y" * 5000 + '"}', encoding="utf-8")

    metrics = audit_plugin_tokens(tmp_path)
    assert metrics["demo-plugin"]["files"] == 1
    assert metrics["demo-plugin"]["tokens"] < 50


def test_bug_reporting_skill_contract_and_step3_isolation():
    """Verify Skill #15 bug-reporting provides sanitized GitHub-ready templates without re-introducing Step 3 bug-report.md."""
    skill_path = PROJECT_ROOT / "skills" / "bug-reporting" / "SKILL.md"
    assert skill_path.is_file()
    text = skill_path.read_text(encoding="utf-8")
    assert "name: bug-reporting" in text
    assert "CONFIRMED_GUARD" in text
    assert "<REDACTED>" in text
    assert "Steps to Reproduce" in text
    assert "Actual Result" in text
    assert "Expected Result" in text
    assert "Root Cause & Code Location" in text
    assert "File:Line" in text
    assert "<details>" in text
    assert "gh issue create" in text
    assert not (PROJECT_ROOT / "references" / "bug-report-template.md").exists()


