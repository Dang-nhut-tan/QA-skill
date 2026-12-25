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


def test_g3_compact_outputs_batch_discover_learn_id_and_ci_template(tmp_path):
    import yaml
    from scripts.learn_manager import propose_learning
    from scripts.read_approved_testcases import parse_approved_workbook

    # 1. read-approved: desanitize ID/Severity/Req/Status & --compact on -o / --id
    xlsx = tmp_path / "approved_formula.xlsx"
    export_to_excel(
        {
            "summary": {"module_name": "Checkout"},
            "testcases": [
                {
                    "id": "=TC-CHK-001",
                    "module": "Checkout",
                    "name": "Submit cart",
                    "preconditions": "Ready",
                    "test_data": "item=1",
                    "steps": "1. Click",
                    "expected_result": "OK",
                    "severity": "=Critical",
                    "automation_ready": "Yes",
                    "automation_blocker": "",
                    "requirement_ref": "+REQ-01",
                    "notes": "",
                    "status": "=Pending",
                }
            ],
            "gaps": [],
        },
        xlsx,
    )
    parsed_wb = parse_approved_workbook(xlsx)
    assert parsed_wb["success"] is True
    tc_row = parsed_wb["ready_testcases"][0]
    assert tc_row["id"] == "=TC-CHK-001"
    assert tc_row["severity"] == "=Critical"
    assert tc_row["requirement_ref"] == "+REQ-01"
    assert tc_row["status"] == "=Pending"

    ready_out = tmp_path / "ready-compact.json"
    ro_proc = _run_cli("read-approved", str(xlsx), "--ready-only", "--compact", "-o", str(ready_out))
    assert ro_proc.returncode == 0
    ro_text = ready_out.read_text(encoding="utf-8")
    assert "\n" not in ro_text.strip()
    ro_obj = json.loads(ro_text)
    assert "row_number" not in ro_obj["ready_testcases"][0]
    assert "notes" not in ro_obj["ready_testcases"][0]

    id_proc = _run_cli("read-approved", str(xlsx), "--id", "=TC-CHK-001", "--compact")
    assert id_proc.returncode == 0
    assert "\n" not in id_proc.stdout.strip()
    assert "row_number" not in json.loads(id_proc.stdout)

    # 2. discover: single-process --actions batch + --compact -o
    fixture_repo = PROJECT_ROOT / "tests" / "fixtures" / "golden-sample-project"
    batch_proc = _run_cli("discover", "--actions", "submitOrder,createOrder", "--repo", str(fixture_repo), "--json", "--compact")
    assert batch_proc.returncode == 0
    assert "\n" not in batch_proc.stdout.strip()
    batch_obj = json.loads(batch_proc.stdout)
    assert batch_obj["batch"] is True
    assert batch_obj["count"] == 2

    disc_out = tmp_path / "disc-compact.json"
    disc_o_proc = _run_cli("discover", "submitOrder", "--repo", str(fixture_repo), "--compact", "-o", str(disc_out))
    assert disc_o_proc.returncode == 0
    assert "\n" not in disc_out.read_text(encoding="utf-8").strip()

    # 3. state validate --json --compact
    st_dir = tmp_path / "st"
    st_dir.mkdir()
    mgr = WorkflowStateManager(str(st_dir), module_name="Orders")
    mgr.init_state("Orders", {"root": str(st_dir)}, execution_mode="standard")
    st_val = subprocess.run(
        [sys.executable, "-B", str(PROJECT_ROOT / "scripts" / "cli.py"), "state", "validate", "--json", "--compact", "--module", "Orders"],
        cwd=str(st_dir),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert st_val.returncode == 0
    assert "\n" not in st_val.stdout.strip()
    st_json = json.loads(st_val.stdout)
    assert st_json["valid"] is True
    assert "missing_documents" not in st_json

    # 4. learn_manager avoids LRN-008 collision when LRN-015 exists
    learn_root = tmp_path / "learn-proj"
    (learn_root / ".agent" / "skills").mkdir(parents=True)
    (learn_root / ".agent" / "references").mkdir(parents=True)
    (learn_root / ".agent" / "references" / "project-learnings.json").write_text(
        json.dumps({"proposals": [], "applied": [{"id": "LRN-015", "title": "Existing"}], "_version": 1}),
        encoding="utf-8",
    )
    prop = propose_learning(
        "New rule",
        "Issue",
        "Cause",
        "Solution",
        "playwright-investigation",
        project_root=str(learn_root),
    )
    assert prop["id"] == "LRN-016"

    # 5. export-testcases --schema omits dead question_for_ba
    exp_schema = _run_cli("export-testcases", "--schema", "--compact")
    assert exp_schema.returncode == 0
    assert "question_for_ba" not in exp_schema.stdout

    # 6. CI template checks package.json before setup-node and uses QA_AGENT_REF
    ci_text = (PROJECT_ROOT / "templates" / "github-actions-playwright.yml").read_text(encoding="utf-8")
    assert isinstance(yaml.safe_load(ci_text), dict)
    assert ci_text.index("id: check_pw") < ci_text.index("uses: actions/setup-node@v4")
    assert "QA_AGENT_REF" in ci_text


def test_export_verify_all_halt_gate2_and_read_approved_transition(tmp_path):
    """Verify single-turn export --verify-all --halt-gate2 and read-approved --approve-and-transition."""
    def _run_ws_cli(*args: str, cwd: Path) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-B", str(PROJECT_ROOT / "scripts" / "cli.py"), *args],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    ws = tmp_path / "qa-pipe"
    ws.mkdir()
    (ws / ".env.local").write_text("STAGING_URL=https://staging.example.com\n", encoding="utf-8")

    # 1. state init auto-detects STAGING_URL from .env.local without touching credentials
    init_res = _run_ws_cli("state", "init", "Billing", "--mode", "standard", cwd=ws)
    assert init_res.returncode == 0
    mgr = WorkflowStateManager(str(ws), module_name="Billing")
    assert mgr.get_field("environment.tier") == "staging"
    assert mgr.get_field("environment.base_url") == "https://staging.example.com"

    mgr.transition("CONTEXT_DISCOVERY", "Step 1")
    mgr.transition("GAP_ANALYSIS", "Step 2")
    mgr.transition("RUNTIME_INVESTIGATION", "Step 3")
    mgr.transition("TESTCASE_GENERATION", "Step 4")

    # 2. Export pipeline blocks banned dev jargon
    rep_dir = ws / "reports" / "Billing"
    rep_dir.mkdir(parents=True)
    ctx_md = rep_dir / "module-context.md"
    ctx_md.write_text(
        "```mermaid\n"
        "flowchart TD\n"
        "  A([Start]) --> B{Valid}\n"
        "  B -->|Yes| C([OK])\n"
        "  B -->|No| D([Err])\n"
        "```\n",
        encoding="utf-8",
    )
    bad_payload = rep_dir / "bad.json"
    bad_payload.write_text(
        json.dumps({
            "summary": {"module_name": "Billing"},
            "requirements": ["REQ-1"],
            "testcases": [
                {
                    "id": "TC-BIL-001",
                    "module": "Billing",
                    "name": "Chặn web_anon truy cập",
                    "preconditions": "Chưa đăng nhập",
                    "test_data": "amount=100",
                    "steps": "1. Mở trang",
                    "expected_result": "Báo lỗi",
                    "severity": "Critical",
                    "automation_ready": "Yes",
                    "requirement_ref": "PATH-01 / REQ-1",
                    "path_ref": "PATH-01",
                    "status": "Pending",
                },
                {
                    "id": "TC-BIL-002",
                    "module": "Billing",
                    "name": "Từ chối khi số tiền bằng 0",
                    "preconditions": "Đã đăng nhập",
                    "test_data": "amount=0",
                    "steps": "1. Nhập 0\n2. Bấm Thanh toán",
                    "expected_result": "Báo lỗi số tiền không hợp lệ",
                    "severity": "Major",
                    "automation_ready": "Yes",
                    "requirement_ref": "PATH-02 / REQ-1",
                    "path_ref": "PATH-02",
                    "status": "Pending",
                },
                {
                    "id": "TC-BIL-003",
                    "module": "Billing",
                    "name": "Kiểm tra biên âm -1 (BVA)",
                    "preconditions": "Đã đăng nhập",
                    "test_data": "amount=-1",
                    "steps": "1. Nhập -1\n2. Bấm Thanh toán",
                    "expected_result": "Báo lỗi số tiền phải lớn hơn 0",
                    "severity": "Major",
                    "automation_ready": "Yes",
                    "requirement_ref": "REQ-1",
                    "layer": "black-box",
                    "status": "Pending",
                },
            ],
            "gaps": [],
        }, ensure_ascii=False),
        encoding="utf-8",
    )
    out_xlsx = rep_dir / "Billing-testcases.xlsx"
    bad_exp = _run_ws_cli(
        "export-testcases", str(bad_payload), str(out_xlsx),
        "--verify-all", "--module-context", str(ctx_md), "--halt-gate2", "--compact",
        cwd=ws,
    )
    assert bad_exp.returncode == 1
    assert "jargon" in bad_exp.stdout.lower()

    # 3. Clean payload passes verify-all, writes xlsx, and halts at WAITING_FOR_APPROVED_TESTCASES
    good_payload = rep_dir / "good.json"
    good_payload.write_text(
        json.dumps({
            "summary": {"module_name": "Billing"},
            "requirements": ["REQ-1"],
            "testcases": [
                {
                    "id": "TC-BIL-001",
                    "module": "Billing",
                    "name": "Thanh toán hợp lệ",
                    "preconditions": "Đã đăng nhập",
                    "test_data": "amount=100",
                    "steps": "1. Nhập số tiền 100\n2. Bấm Thanh toán",
                    "expected_result": "Hiển thị thành công",
                    "severity": "Critical",
                    "automation_ready": "Yes",
                    "requirement_ref": "PATH-01 / REQ-1",
                    "path_ref": "PATH-01",
                    "status": "Pending",
                },
                {
                    "id": "TC-BIL-002",
                    "module": "Billing",
                    "name": "Từ chối khi số tiền bằng 0",
                    "preconditions": "Đã đăng nhập",
                    "test_data": "amount=0",
                    "steps": "1. Nhập 0\n2. Bấm Thanh toán",
                    "expected_result": "Báo lỗi số tiền không hợp lệ",
                    "severity": "Major",
                    "automation_ready": "Yes",
                    "requirement_ref": "PATH-02 / REQ-1",
                    "path_ref": "PATH-02",
                    "status": "Pending",
                },
                {
                    "id": "TC-BIL-003",
                    "module": "Billing",
                    "name": "Kiểm tra biên âm -1 (BVA)",
                    "preconditions": "Đã đăng nhập",
                    "test_data": "amount=-1",
                    "steps": "1. Nhập -1\n2. Bấm Thanh toán",
                    "expected_result": "Báo lỗi số tiền phải lớn hơn 0",
                    "severity": "Major",
                    "automation_ready": "Yes",
                    "requirement_ref": "REQ-1",
                    "layer": "black-box",
                    "status": "Pending",
                },
            ],
            "gaps": [],
        }, ensure_ascii=False),
        encoding="utf-8",
    )
    ok_exp = _run_ws_cli(
        "export-testcases", str(good_payload), str(out_xlsx),
        "--verify-all", "--module-context", str(ctx_md), "--halt-gate2", "--compact",
        cwd=ws,
    )
    assert ok_exp.returncode == 0, ok_exp.stdout + ok_exp.stderr
    assert out_xlsx.is_file()
    assert mgr.get_field("current_state") == "WAITING_FOR_APPROVED_TESTCASES"
    assert "Verify=PASS" in ok_exp.stdout

    # 4. read-approved --approve-and-transition requires token, then transitions atomically
    ready_json = rep_dir / "approved-ready.json"
    no_tok = _run_ws_cli(
        "read-approved", str(out_xlsx), "--ready-only", "-o", str(ready_json),
        "--compact", "--approve-and-transition", "--module", "Billing",
        cwd=ws,
    )
    assert no_tok.returncode == 1

    ok_ready = _run_ws_cli(
        "read-approved", str(out_xlsx), "--ready-only", "-o", str(ready_json),
        "--compact", "--approve-and-transition", "--module", "Billing",
        "--approval-token", "human-ok-123",
        cwd=ws,
    )
    assert ok_ready.returncode == 0, ok_ready.stdout + ok_ready.stderr
    assert ready_json.is_file()
    assert mgr.get_field("current_state") == "AUTOMATION_IMPLEMENTATION"
    assert "[GATE-2 OK]" in ok_ready.stdout

    # 5. Missing --module-context must print [ERROR] to stderr and exit 1
    missing_ctx = _run_ws_cli(
        "export-testcases", str(good_payload), str(out_xlsx),
        "--verify-all", "--module-context", str(rep_dir / "nonexistent.md"), "--compact",
        cwd=ws,
    )
    assert missing_ctx.returncode == 1
    assert "[ERROR]" in missing_ctx.stderr
    assert "nonexistent.md" in missing_ctx.stderr

    # 6. read-approved --approve-and-transition without -o keeps stdout valid JSON
    mgr_json = WorkflowStateManager(str(ws), module_name="BillingJson")
    mgr_json.init_state("BillingJson", {"root": str(ws)}, execution_mode="standard")
    mgr_json.transition("CONTEXT_DISCOVERY", "Step 1")
    mgr_json.transition("GAP_ANALYSIS", "Step 2")
    mgr_json.transition("RUNTIME_INVESTIGATION", "Step 3")
    mgr_json.transition("TESTCASE_GENERATION", "Step 4")
    mgr_json.transition("TESTCASE_REVIEW", "Step 5")
    mgr_json.transition("WAITING_FOR_APPROVED_TESTCASES", "Gate 2")
    json_stream = _run_ws_cli(
        "read-approved", str(out_xlsx), "--ready-only", "--json", "--compact",
        "--approve-and-transition", "--module", "BillingJson",
        "--approval-token", "human-ok-456",
        cwd=ws,
    )
    assert json_stream.returncode == 0, json_stream.stderr
    assert "[GATE-2 OK]" in json_stream.stderr
    parsed_stream = json.loads(json_stream.stdout)
    assert parsed_stream["total_ready"] >= 1

    # 7. register-guard accepts --evidence without a positional spec_path
    reg_proc = _run_ws_cli(
        "state", "register-guard", "GUARD-99", "JWT required",
        "--evidence", "HTTP 401", "--module", "Billing",
        cwd=ws,
    )
    assert reg_proc.returncode == 0, reg_proc.stdout + reg_proc.stderr
    saved_guards = mgr.get_field("guards") or []
    g99 = next(g for g in saved_guards if g.get("id") == "GUARD-99")
    assert g99["spec_path"] == ""
    assert g99["evidence"] == "HTTP 401"


def test_preflight_decision_3c_git_pull_clean_vs_dirty(tmp_path):
    """Decision 3C: preflight auto fast-forward pulls clean dual-root source_root and skips dirty tree."""
    from scripts.codegraph_preflight import CodeGraphPreflight

    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", str(origin)], capture_output=True, check=True)

    dev_a = tmp_path / "dev-a"
    subprocess.run(["git", "clone", str(origin), str(dev_a)], capture_output=True, check=True)
    subprocess.run(["git", "config", "user.email", "qa@example.test"], cwd=str(dev_a), check=True)
    subprocess.run(["git", "config", "user.name", "QA"], cwd=str(dev_a), check=True)
    (dev_a / "package.json").write_text('{"name":"app"}\n', encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=str(dev_a), check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=str(dev_a), check=True)
    subprocess.run(["git", "push", "-u", "origin", "HEAD"], cwd=str(dev_a), capture_output=True, check=True)

    dev_b = tmp_path / "dev-b"
    subprocess.run(["git", "clone", str(origin), str(dev_b)], capture_output=True, check=True)

    # Push a new commit from dev_a
    (dev_a / "feature.ts").write_text("export const v = 2;\n", encoding="utf-8")
    subprocess.run(["git", "add", "feature.ts"], cwd=str(dev_a), check=True)
    subprocess.run(["git", "commit", "-m", "feat"], cwd=str(dev_a), check=True)
    subprocess.run(["git", "push"], cwd=str(dev_a), capture_output=True, check=True)

    qa_dir = tmp_path / "qa-ws"
    qa_dir.mkdir()
    (qa_dir / "qa-workspace.json").write_text(
        json.dumps({"version": 1, "source_root": str(dev_b), "qa_root": "."}),
        encoding="utf-8",
    )

    pf = CodeGraphPreflight(dev_b)
    pf.results["repo_valid"] = True
    # Ensure dual-root config resolves from qa_dir
    import os
    old_cwd = Path.cwd()
    try:
        os.chdir(qa_dir)
        # 1. Dirty worktree -> skipped safely
        (dev_b / "uncommitted.txt").write_text("dirty\n", encoding="utf-8")
        res_dirty = pf.sync_source_git_if_clean(auto_git_pull=True)
        assert res_dirty["status"] == "dirty_skipped"
        assert not (dev_b / "feature.ts").exists()

        # 2. Clean worktree -> pulls ff-only and sets _force_resync
        (dev_b / "uncommitted.txt").unlink()
        res_clean = pf.sync_source_git_if_clean(auto_git_pull=True)
        assert res_clean["status"].startswith("pulled:")
        assert (dev_b / "feature.ts").exists()
        assert pf._force_resync is True
    finally:
        os.chdir(old_cwd)

    pf.results["status"] = "READY"
    pf.results["node_count"] = 123
    compact_out = pf.format_compact_report()
    assert compact_out.startswith("[PREFLIGHT] status=READY nodes=123")


def test_schema_blackbox_hint_preflight_init_verify_compact_and_help(tmp_path):
    """Verify export schema teaches black-box tagging, GATE_4 hint is explicit, and CLI compact/help flags exit 0."""
    from scripts.path_coverage_validator import validate_greybox_path_coverage

    # 1. export-testcases --schema --compact includes black-box example and omits question_for_ba
    schema_res = _run_cli("export-testcases", "--schema", "--compact")
    assert schema_res.returncode == 0
    assert "question_for_ba" not in schema_res.stdout
    schema_obj = json.loads(schema_res.stdout)
    assert any(tc.get("layer") == "black-box" for tc in schema_obj["testcases"])

    # 2. GATE_4_BLACKBOX_CONTRIBUTION message names exact JSON field hint
    md = "```mermaid\nflowchart TD\nA([Start]) --> B{Check}\nB -->|Yes| C([End])\nB -->|No| D([Err])\n```\n"
    cov = validate_greybox_path_coverage(
        md,
        {"testcases": [{"id": "TC-1", "path_ref": "PATH-01", "steps": "1. A", "expected_result": "B"}]},
    )
    g4 = [v for v in cov["violations"] if v.get("gate") == "GATE_4_BLACKBOX_CONTRIBUTION"]
    assert g4 and '"layer": "black-box"' in g4[0]["message"]

    # 3. cli --help --compact and state --help exit 0
    cli_help = _run_cli("--help", "--compact")
    assert cli_help.returncode == 0
    assert len(cli_help.stdout.strip().splitlines()) == 1
    assert "qa-agent subcommands:" in cli_help.stdout

    state_help = _run_cli("state", "--help")
    assert state_help.returncode == 0
    assert "Usage: qa-agent state" in state_help.stdout

    # 4. verify-images --compact exits 0 with 1 line
    img_dir = tmp_path / "evidence"
    img_dir.mkdir()
    (img_dir / "proof.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
    rep_md = tmp_path / "mod-gaps.md"
    rep_md.write_text("![Proof](evidence/proof.png)\n", encoding="utf-8")
    vi_res = _run_cli("verify-images", str(rep_md), "--compact")
    assert vi_res.returncode == 0
    assert len(vi_res.stdout.strip().splitlines()) == 1
    assert "[OK] verify-images: 1 valid" in vi_res.stdout

    # 5. preflight --init-module initializes state & benchmark cache in one call
    src_repo = tmp_path / "src"
    src_repo.mkdir()
    (src_repo / "app.js").write_text("export function ok() { return 1; }\n", encoding="utf-8")
    qa_ws = tmp_path / "qa"
    qa_ws.mkdir()
    (qa_ws / "qa-workspace.json").write_text(
        json.dumps({"version": 1, "source_root": str(src_repo), "qa_root": "."}),
        encoding="utf-8",
    )
    pf_res = subprocess.run(
        [
            sys.executable, "-B", str(PROJECT_ROOT / "scripts" / "cli.py"),
            "preflight", str(src_repo),
            "--init-module", "Voucher",
            "--mode", "standard",
            "--scan-target", str(src_repo),
            "--no-git-pull",
            "--compact",
        ],
        cwd=str(qa_ws),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert pf_res.returncode == 0
    assert "state=INITIALIZED" in pf_res.stdout
    assert "benchmark=MISS" in pf_res.stdout
    assert "hotspots=0(HIGH=0)" in pf_res.stdout
    assert (qa_ws / ".qa-state-voucher.json").is_file()

