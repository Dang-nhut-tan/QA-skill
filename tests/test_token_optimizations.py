#!/usr/bin/env python3
"""
tests/test_token_optimizations.py
Regression tests verifying safe token optimizations across hooks and CLI scripts.
"""

import json
import subprocess
import sys
from pathlib import Path

from scripts.antigravity_hook import handle_pre_tool_guard, handle_session_start
from scripts.export_testcases import export_to_excel
from scripts.state_manager import WorkflowStateManager

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _run_cli(*args: str, cwd: Path = PROJECT_ROOT) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-B", "-m", "scripts.cli", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_hook_groups_repeated_violations_and_avoids_state_reread(tmp_path, monkeypatch):
    bad_lines = "\n".join(
        [f"await page.{'waitForTimeout'}(100{i});" for i in range(5)]
    )
    res = handle_pre_tool_guard(
        {
            "toolCall": {
                "name": "write_file",
                "args": {
                    "Path": "tests/pages/order.page.ts",
                    "Content": bad_lines,
                },
            }
        }
    )
    assert res["decision"] == "deny"
    assert "[PW-001]" in res["reason"]
    assert "L1, L2, L3, L4, L5" in res["reason"]
    assert res["reason"].count("[PW-001]") == 1
    assert len(res["reason"]) < 300

    mgr = WorkflowStateManager(str(tmp_path), module_name="Cart")
    mgr.init_state("Cart", {"root": str(tmp_path)}, execution_mode="standard")

    read_calls = 0
    orig_load = WorkflowStateManager.load

    def counting_load(self):
        nonlocal read_calls
        read_calls += 1
        return orig_load(self)

    monkeypatch.setattr(WorkflowStateManager, "load", counting_load)

    hook_res = handle_session_start({"workspacePaths": [str(tmp_path)]})
    assert read_calls == 0
    assert "MODULE: Cart" in hook_res["injectSteps"][0]["systemMessage"]["systemMessage"]


def test_read_approved_bounded_summary_and_json_compact(tmp_path):
    cases = [
        {
            "id": f"TC-CHK-{i:03d}",
            "module": "Checkout",
            "name": f"Test case {i}",
            "preconditions": "Logged in",
            "test_data": "item=1",
            "steps": "1. Open\n2. Submit",
            "expected_result": "Success",
            "severity": "Medium",
            "automation_ready": "Yes" if i <= 15 else "No",
            "automation_blocker": "" if i <= 15 else "Manual hardware step",
            "requirement_ref": "REQ-01",
            "notes": "",
            "status": "Pending",
        }
        for i in range(1, 21)
    ]
    xlsx = tmp_path / "approved.xlsx"
    export_to_excel(
        {
            "summary": {"module_name": "Checkout"},
            "testcases": cases,
            "gaps": [],
        },
        xlsx,
    )

    summary_proc = _run_cli("read-approved", str(xlsx), "--summary")
    assert summary_proc.returncode == 0
    non_empty = [line for line in summary_proc.stdout.splitlines() if line.strip()]
    assert len(non_empty) <= 10
    assert "more ready test cases" in summary_proc.stdout

    compact_proc = _run_cli("read-approved", str(xlsx), "--ready-only", "--json", "--compact")
    assert compact_proc.returncode == 0
    assert "\n" not in compact_proc.stdout.strip()
    parsed = json.loads(compact_proc.stdout)
    assert parsed["total_ready"] == 15
    first = parsed["ready_testcases"][0]
    assert "row_number" not in first
    assert "automation_blocker" not in first
    assert "notes" not in first


def test_quality_gate_traceability_and_lint_compact(tmp_path):
    bad_spec = tmp_path / "bad.spec.ts"
    bad_spec.write_text(
        "test('TC-X-001', async ({ page }) => {\n"
        f"  await page.{'waitForTimeout'}(500);\n"
        f"  await page.{'waitForTimeout'}(800);\n"
        "});\n",
        encoding="utf-8",
    )

    qg_full = _run_cli("quality-gate", str(bad_spec), "--json")
    qg_compact = _run_cli("quality-gate", str(bad_spec), "--json", "--compact")
    assert qg_full.returncode == 1 and qg_compact.returncode == 1
    assert "\n" not in qg_compact.stdout.strip()
    assert len(qg_compact.stdout) < len(qg_full.stdout)
    compact_data = json.loads(qg_compact.stdout)
    assert "remediations" in compact_data
    for v in compact_data["results"][str(bad_spec.resolve())]:
        assert "remediation" not in v

    lint_full = subprocess.run(
        [sys.executable, "-B", "scripts/lint_test_code.py", str(bad_spec)],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    lint_compact = subprocess.run(
        [sys.executable, "-B", "scripts/lint_test_code.py", str(bad_spec), "--compact"],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert lint_full.returncode == 1 and lint_compact.returncode == 1
    assert lint_compact.stdout.count("--> Fix (PW-001):") == 1
    assert len(lint_compact.stdout) < len(lint_full.stdout)

    trace_payload = tmp_path / "trace.json"
    trace_payload.write_text(
        json.dumps(
            {
                "requirements": [{"id": "REQ-01", "name": "Checkout", "source": "spec.md#L1"}],
                "testcases": [
                    {
                        "id": "TC-01",
                        "name": "Valid checkout",
                        "requirement_ref": "REQ-01",
                        "steps": "1. Submit",
                        "expected_result": "OK",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    tr_proc = _run_cli("traceability", str(trace_payload), "--json", "--compact")
    assert tr_proc.returncode == 0
    assert "\n" not in tr_proc.stdout.strip()
    tr_data = json.loads(tr_proc.stdout)
    assert tr_data["valid"] is True
    assert "covered_requirements" not in tr_data


def test_eval_learn_and_discover_json_compact(tmp_path):
    gaps_md = PROJECT_ROOT / "examples" / "order-management" / "order-gaps.md"
    eval_out = tmp_path / "eval.json"
    eval_proc = _run_cli("eval", "--gaps", str(gaps_md), "--json", "--compact", "-o", str(eval_out))
    assert eval_proc.returncode == 0
    assert eval_proc.stdout.strip().startswith("[SAVED]")
    assert len(eval_proc.stdout.splitlines()) == 1
    saved_txt = eval_out.read_text(encoding="utf-8")
    assert "\n" not in saved_txt.strip()
    assert json.loads(saved_txt)["label"] == "candidate"

    learn_full = _run_cli("learn", "list", "--json")
    learn_compact = _run_cli("learn", "list", "--json", "--compact")
    assert learn_full.returncode == 0 and learn_compact.returncode == 0
    assert "\n" not in learn_compact.stdout.strip()
    assert len(learn_compact.stdout) < len(learn_full.stdout)
    learn_data = json.loads(learn_compact.stdout)
    assert "rejected" not in learn_data
    assert set(learn_data["applied"][0].keys()) == {"id", "title", "solution", "skills"}

    fixture_repo = PROJECT_ROOT / "tests" / "fixtures" / "golden-sample-project"
    disc_full = _run_cli("discover", "login", "--repo", str(fixture_repo), "--level", "5", "--json")
    disc_compact = _run_cli("discover", "login", "--repo", str(fixture_repo), "--level", "5", "--json", "--compact")
    assert disc_full.returncode == 0 and disc_compact.returncode == 0
    assert "\n" not in disc_compact.stdout.strip()
    assert len(disc_compact.stdout) < len(disc_full.stdout)
    disc_data = json.loads(disc_compact.stdout)
    pctx = disc_data["progressive_context"]
    assert "full_source" in pctx
    assert "implementation" not in pctx
    assert "signature" not in pctx
