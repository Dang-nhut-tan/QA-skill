#!/usr/bin/env python3
"""
tests/test_p0_security_and_gates.py
Regression suite for P0 security, Gate 2 enforcement, crash safety, dual-root preflight,
and bidirectional Step 3A <-> 3B FSM transitions.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_p0_gate2_bypass_control_fields_and_critical_mode(tmp_path):
    from scripts.quality_gate import validate_qa_workflow_state
    from scripts.state_manager import WorkflowStateManager, classify_environment

    # 1. Gate 2 bypass via BLOCKED -> AUTOMATION_EXECUTION and BLOCKED -> COMPLETED blocked
    mgr = WorkflowStateManager(str(tmp_path), module_name="Pay")
    mgr.init_state("Pay", {"root": str(tmp_path)}, execution_mode="standard")
    mgr.transition("BLOCKED", "Temporary halt")

    with pytest.raises(ValueError):
        mgr.transition("AUTOMATION_EXECUTION", "Skip gate 2")
    with pytest.raises(ValueError):
        mgr.transition("COMPLETED", "Skip work completely")

    # 2. Protected control fields cannot be mutated via set_field
    for field in ("approval_token", "completed_steps", "test_runs", "gaps", "execution_mode"):
        with pytest.raises(PermissionError):
            mgr.set_field(field, "tampered")

    # 3. QA-004 blocks state completed via AUTOMATION_EXECUTION, redacted token, or forged history note
    bad_state_1 = tmp_path / ".qa-state-bad1.json"
    bad_state_1.write_text(
        json.dumps({
            "current_state": "COMPLETED",
            "completed_steps": ["INITIALIZED", "BLOCKED", "AUTOMATION_EXECUTION"],
            "artifacts": {"test_summary": "summary.md"},
            "approval": {"approved": True, "approved_by": "human", "artifact_hash": "***REDACTED***"},
            "approval_token": "***REDACTED***",
            "history": [{"to_state": "AUTOMATION_IMPLEMENTATION", "note": "human approved"}],
        }),
        encoding="utf-8",
    )
    assert any(v.rule_id == "QA-004" for v in validate_qa_workflow_state(bad_state_1))

    # 4. classify_environment rejects arbitrary dev-* / *-dev hostnames; init_state honors allowlist
    prod_res = classify_environment("https://dev-billing.company.com")
    assert prod_res["tier"] == "production"
    assert prod_res["allowlist_verified"] is False

    mgr_allow = WorkflowStateManager(str(tmp_path), module_name="Allow")
    st_allow = mgr_allow.init_state(
        "Allow",
        {"root": str(tmp_path)},
        base_url="https://dev-billing.company.com",
        allowlist=["dev-billing.company.com"],
    )
    assert st_allow["environment"]["tier"] == "test"
    assert st_allow["environment"]["allowlist_verified"] is True

    # 5. critical mode blocks skipping CONTEXT_DISCOVERY
    mgr_crit = WorkflowStateManager(str(tmp_path), module_name="Crit")
    mgr_crit.init_state("Crit", {"root": str(tmp_path)}, execution_mode="critical")
    with pytest.raises(ValueError, match="Critical Mode"):
        mgr_crit.transition("GAP_ANALYSIS", "Try skipping AST discovery")


def test_p0_fsm_3a_3b_bidirectional_and_staged_check_state(tmp_path):
    from scripts.state_manager import WorkflowStateManager

    # 1. Step 3A <-> 3B bidirectional FSM transitions succeed
    mgr = WorkflowStateManager(str(tmp_path), module_name="Checkout")
    mgr.init_state("Checkout", {"root": str(tmp_path)}, execution_mode="standard")
    mgr.transition("CONTEXT_DISCOVERY", "Step 1")
    mgr.transition("GAP_ANALYSIS", "Step 2")
    mgr.transition("RUNTIME_INVESTIGATION", "Step 3A UI")
    mgr.transition("API_INVESTIGATION", "Step 3B API")
    mgr.transition("RUNTIME_INVESTIGATION", "Back to 3A")
    st = mgr.transition("TESTCASE_GENERATION", "Step 4")
    assert st["current_state"] == "TESTCASE_GENERATION"

    # 2. quality-gate --staged --check-state does NOT return 0 early when 0 staged files exist
    repo_dir = tmp_path / "git-repo"
    repo_dir.mkdir()
    subprocess.run(["git", "init"], cwd=str(repo_dir), capture_output=True, check=True)
    bad_state = repo_dir / ".qa-state.json"
    bad_state.write_text(
        json.dumps({"current_state": "COMPLETED", "artifacts": {}, "test_runs": []}),
        encoding="utf-8",
    )
    qg_proc = subprocess.run(
        [sys.executable, "-B", str(PROJECT_ROOT / "scripts" / "cli.py"), "quality-gate", "--staged", "--check-state", "--compact"],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert qg_proc.returncode == 1
    assert "QA-001" in qg_proc.stdout


def test_p0_diagnostics_crash_secret_redaction_and_image_traversal(tmp_path):
    from scripts.api_workload_manager import format_api_chat_summary
    from scripts.playwright_diagnostics import filter_diagnostics, redact_headers
    from scripts.verify_and_embed_images import verify_and_fix_report_images

    # 1. status=None no longer throws TypeError; tokens & basic auth redacted
    tok = "ghp_" + "AbCdEfGhIjKlMnOpQrSt1234"
    bearer_tok = "Bearer " + "eyJhbGciOiJIUzI1NiJ9.payload.sig"
    diag = filter_diagnostics([
        {"event": "response", "status": None, "url": "https://user1:realPass9@api.example.test/ok"},
        {"event": "response", "status": 500, "url": "https://user1:realPass9@api.example.test/fail?api_key=realKey99", "headers": {"x-auth-token": "secretVal", "proxy-authorization": bearer_tok}},
        {"event": "console", "type": "error", "text": f"Auth failed with {bearer_tok} and {tok}"},
    ])
    assert diag["total_distinct_errors"] == 2
    assert "realPass9" not in json.dumps(diag)
    assert "realKey99" not in json.dumps(diag)
    assert "payload.sig" not in json.dumps(diag)
    assert tok not in json.dumps(diag)
    hdrs = redact_headers({"x-access-token": "myAccTok", "x-auth-token": "myAuthTok"})
    assert hdrs["x-access-token"] == "***REDACTED***"
    assert hdrs["x-auth-token"] == "***REDACTED***"

    # 2. format_api_chat_summary redacts access_token, code, Bearer, and user:pass@
    summary = format_api_chat_summary(
        401,
        f"https://svc:myPass@api.example.test/cb?access_token=abc123&code=xyz789",
        42.0,
        "scratch/api.json",
    )
    assert "myPass" not in summary
    assert "abc123" not in summary
    assert "xyz789" not in summary

    # 3. verify_and_embed_images rejects path traversal outside workspace/report root
    outside = tmp_path / "secret.png"
    outside.write_bytes(b"\x89PNG\r\n\x1a\nfake")
    qa_dir = tmp_path / "qa-ws"
    qa_dir.mkdir()
    report = qa_dir / "auth-gaps.md"
    report.write_text("![Leak](../secret.png)\n", encoding="utf-8")
    res = verify_and_fix_report_images(report, qa_dir, auto_fix_links=False)
    assert res["success"] is False
    assert len(res["missing_images"]) == 1


def test_p0_codegraph_preflight_blocks_unignored_dual_root_init_and_skills():
    import tempfile
    from scripts.codegraph_preflight import CodeGraphPreflight

    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        dev_repo = base / "dev-src"  # Intentionally no .git/info dir
        qa_repo = base / "qa-ws"
        dev_repo.mkdir()
        qa_repo.mkdir()
        (dev_repo / "package.json").write_text('{"name":"dev"}\n', encoding="utf-8")
        (qa_repo / "qa-workspace.json").write_text(
            json.dumps({"version": 1, "source_root": str(dev_repo), "qa_root": "."}),
            encoding="utf-8",
        )
        pf = CodeGraphPreflight(dev_repo)
        pf.cli_bin = "codegraph"
        # Even if cwd is qa_repo or dev_repo has qa-workspace config nearby, load from qa_repo
        import os
        old_cwd = Path.cwd()
        try:
            os.chdir(qa_repo)
            ok_init = pf.check_and_recover_initialization(auto_init=True)
        finally:
            os.chdir(old_cwd)
        assert ok_init is False
        assert pf.results.get("read_only_fallback") is True
        assert not (dev_repo / ".codegraph").exists()

    req_md = (PROJECT_ROOT / "skills" / "requirement-gap-analysis" / "SKILL.md").read_text(encoding="utf-8")
    pw_md = (PROJECT_ROOT / "skills" / "playwright-investigation" / "SKILL.md").read_text(encoding="utf-8")
    api_md = (PROJECT_ROOT / "skills" / "api-investigation" / "SKILL.md").read_text(encoding="utf-8")
    assert "API_INVESTIGATION" in req_md
    assert "API_INVESTIGATION" in pw_md
    assert "RUNTIME_INVESTIGATION" in api_md
