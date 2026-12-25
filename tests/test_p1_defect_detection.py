#!/usr/bin/env python3
"""
tests/test_p1_defect_detection.py
Regression suite for P1 defect-detection fixes across linter, hooks, CodeGraph,
Quick Audit, API workload triggers, Excel/validators, eval runner, annotate helper, and skills.
"""

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_p1_non_disableable_block_rules_and_lint_hardening(tmp_path):
    from scripts.lint_test_code import lint_file
    from scripts.workspace_config import NON_DISABLEABLE_RULES

    for rule in ("PW-001", "PW-002", "PW-003", "PW-004", "QA-006", "PY-001", "SEC-001", "C2-001"):
        assert rule in NON_DISABLEABLE_RULES
    assert "PW-005" not in NON_DISABLEABLE_RULES
    assert "PW-006" not in NON_DISABLEABLE_RULES

    spec = tmp_path / "hardened.spec.ts"
    cfg = {"quality_gate": {"disabled_rules": ["PW-002", "QA-006", "PW-005"]}}

    expect_tok = "expect"
    click_tok = "click"
    spec.write_text(
        "test.describe('TC-AUTH-001: Auth suite', () => {\n"
        "  test('TC-AUTH-002: valid flow', async ({ page }) => {\n"
        f"    const leaked = page.{click_tok}('#submit');\n"
        f"    page.{click_tok}('#no-await'); // await comment bypass attempt\n"
        f"    {expect_tok}(\n"
        "      page.getByText('Hello')\n"
        "    ).toBeVisible();\n"
        "  });\n"
        "});\n"
        "test('missing id after describe closed', async ({ page }) => {\n"
        f"  // {expect_tok}(page.getByText('fake assertion')).toBeVisible();\n"
        "});\n",
        encoding="utf-8",
    )

    violations = lint_file(spec, workspace_config=cfg)
    pw002_lines = [v.line for v in violations if v.rule_id == "PW-002"]
    pw003_lines = [v.line for v in violations if v.rule_id == "PW-003"]
    assert 3 in pw002_lines
    assert 4 in pw002_lines
    assert 5 in pw002_lines
    assert 10 in pw003_lines

    only_comment_assert = tmp_path / "no_assert.spec.ts"
    only_comment_assert.write_text(
        "test('TC-X-001: only comment assertion', async ({ page }) => {\n"
        "  await page.goto('/home');\n"
        f"  // {expect_tok}(page.getByRole('heading')).toBeVisible();\n"
        "});\n",
        encoding="utf-8",
    )
    assert any(v.rule_id == "QA-006" for v in lint_file(only_comment_assert, workspace_config=cfg))


def test_p1_quick_audit_empty_catch_and_budget_blocked(tmp_path):
    from scripts.quick_audit import FastTrackQAAuditor

    src_dir = tmp_path / "src"
    src_dir.mkdir()
    target = src_dir / "order.ts"
    target.write_text(
        "export async function submitOrder(id: string) {\n"
        "  try {\n"
        "    await fetch('/api/order/' + id);\n"
        "  } catch (err) {}\n"
        "}\n",
        encoding="utf-8",
    )

    auditor = FastTrackQAAuditor(tmp_path, module_name="OrderEmptyCatch", base_url="http://localhost:3000")
    auditor.run_audit(target_path=str(target), target_symbol="submitOrder")
    by_group = {f["group_key"]: f for f in auditor.findings}
    assert by_group["ASYNC_RECOVERY"]["verification_status"] != "CONFIRMED_GUARD"
    assert by_group["ERROR_CONTRACT"]["id"] == "GAP-QUICK-004"

    timed_auditor = FastTrackQAAuditor(tmp_path, module_name="OrderTimeout", timeout_budget_sec=0.001)
    res = timed_auditor.run_audit(target_path=str(target), target_symbol="submitOrder")
    state = timed_auditor.state_mgr.load()
    assert state["current_state"] == "BLOCKED"
    assert res["status"] == "INCOMPLETE"


def test_p1_codegraph_discovery_and_preflight_freshness(tmp_path):
    from scripts.codegraph_discovery import (
        JavaScriptTypeScriptASTAdapter,
        MethodDiscoveryEngine,
        evaluate_spec_completeness,
    )
    from scripts.codegraph_preflight import CodeGraphPreflight

    casual_vi = (
        "Người dùng có thể bấm nút hủy đơn khi muốn đổi ý, còn thì mọi quy tắc "
        "tính phí chi tiết hiện chưa được chốt rõ trong tài liệu mô tả sơ bộ này."
    )
    assert evaluate_spec_completeness(casual_vi) is False

    app_repo = tmp_path / "js-app"
    (app_repo / "src" / "services").mkdir(parents=True)
    svc_file = app_repo / "src" / "services" / "checkout.ts"
    svc_file.write_text(
        "export async function asyncSubmitOrder(id: string) {\n"
        "  return id.trim();\n"
        "}\n",
        encoding="utf-8",
    )
    adapter = JavaScriptTypeScriptASTAdapter()
    cands_default = adapter.discover(app_repo, "SubmitOrder")
    assert any(c["name"] == "asyncSubmitOrder" for c in cands_default)
    cands_file_scope = adapter.discover(app_repo, "SubmitOrder", scope_hint="src/services/checkout.ts")
    assert any(c["name"] == "asyncSubmitOrder" for c in cands_file_scope)

    engine_no_db = MethodDiscoveryEngine(app_repo)
    assert engine_no_db.discover_adaptive_core_snippets(casual_vi) == []
    assert engine_no_db.last_traversal_report.get("discovery_status") == "DISCOVERY_INCOMPLETE"
    engine_no_db.close()

    cg_dir = app_repo / ".codegraph"
    cg_dir.mkdir()
    db_file = cg_dir / "codegraph.db"
    conn = sqlite3.connect(str(db_file))
    conn.execute(
        "CREATE TABLE nodes (id TEXT, kind TEXT, name TEXT, qualified_name TEXT, file_path TEXT, "
        "start_line INT, end_line INT, signature TEXT, docstring TEXT, is_exported INT)"
    )
    conn.execute("CREATE TABLE files (path TEXT)")
    conn.execute(
        "INSERT INTO nodes VALUES ('n1', 'function', 'handleLogin', 'auth.handleLogin', "
        "'src/auth.ts', 1, 5, 'handleLogin()', '', 1)"
    )
    conn.commit()
    conn.close()

    engine_db = MethodDiscoveryEngine(app_repo)
    synonym_hits = engine_db.discover_candidates("dang_nhap", fallback=False)
    engine_db.close()
    assert any(h["name"] == "handleLogin" for h in synonym_hits)

    vue_file = app_repo / "src" / "Login.vue"
    vue_file.write_text("<template><div>Login</div></template>\n", encoding="utf-8")
    db_mtime = db_file.stat().st_mtime
    os.utime(vue_file, (db_mtime + 30, db_mtime + 30))

    pf = CodeGraphPreflight(app_repo)
    pf.results["db_healthy"] = True
    assert pf.check_and_sync_freshness(auto_sync=False) is False
    assert any("older than source files" in d for d in pf.results["diagnostics"])


def test_p1_api_workload_export_validators_and_quality_gate(tmp_path):
    from scripts.api_workload_manager import determine_api_investigation_strategy
    from scripts.path_coverage_validator import parse_mermaid_flowchart, validate_greybox_path_coverage
    from scripts.quality_gate import validate_qa_workflow_state
    from scripts.traceability_validator import validate_traceability

    space_res = determine_api_investigation_strategy(["Check multi role access and large payload handling"])
    assert space_res["action"] == "DELEGATE_SUBAGENT"
    assert "multi_role" in space_res["early_triggers"]
    assert "large_payload" in space_res["early_triggers"]

    false_race = determine_api_investigation_strategy(["Verify stack trace formatting and grace period"])
    assert false_race["action"] == "SEQUENTIAL_PRIMARY"
    assert "race" not in false_race["early_triggers"]

    schema_proc = subprocess.run(
        [sys.executable, "-B", "-m", "scripts.cli", "export-testcases", "--schema"],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    schema_obj = json.loads(schema_proc.stdout)
    assert "requirements" in schema_obj

    tr = validate_traceability({
        "testcases": [{"id": "TC-01", "name": "Pending ref", "requirement_ref": "TODO"}]
    })
    assert tr["valid"] is False
    assert len(tr["orphan_testcases"]) == 1
    assert tr.get("warnings")

    ctx_md = (
        "```mermaid\n"
        "flowchart TD\n"
        "  A([Start]) -. v1.0 check .-> B{Valid}\n"
        "  B -->|Yes| C([OK])\n"
        "  B -->|No| D([Err])\n"
        "```\n"
    )
    graph = parse_mermaid_flowchart(ctx_md)
    assert graph["edge_count"] == 3
    cov = validate_greybox_path_coverage(
        ctx_md,
        {
            "testcases": [
                {"id": "TC-01", "name": "Same", "preconditions": "P", "steps": "S1", "test_data": "D1", "expected_result": "OK", "path_ref": "PATH-01"},
                {"id": "TC-02", "name": "Same", "preconditions": "P", "steps": "S1", "test_data": "D1", "expected_result": "OK", "path_ref": "PATH-02"},
                {"id": "TC-03", "name": "Same", "preconditions": "P", "steps": "S1", "test_data": "D2", "expected_result": "Err", "layer": "black-box"},
                {"id": "TC-BVA-01", "name": "Distinct exp", "preconditions": "P", "steps": "S1", "test_data": "D1", "expected_result": "Show error", "layer": "black-box"},
            ]
        },
    )
    assert cov["greybox_metrics"]["duplicate_excess_count"] == 2
    assert "paths_truncated" in cov["graph_metrics"]

    state_file = tmp_path / ".qa-state.json"
    state_file.write_text(
        json.dumps({"current_state": "COMPLETED", "test_runs": [{"test_id": "T1", "status": "TIMEOUT"}], "artifacts": {}}),
        encoding="utf-8",
    )
    assert any(v.rule_id == "QA-001" for v in validate_qa_workflow_state(state_file))


def test_p1_hooks_eval_annotate_helper_and_skill_contracts(tmp_path):
    from scripts.antigravity_hook import handle_pre_tool_guard, handle_session_start, is_qa_test_file
    from scripts.eval_runner import _split_gap_entries

    assert is_qa_test_file("tests/utils/auth-helper.ts") is True
    assert is_qa_test_file("tests/api/test_orders.py") is True

    token_val = "sk_live_" + "1234567890abcdef"
    sec_expr = "const api_" + "key = '" + token_val + "';"
    non_test_sec = handle_pre_tool_guard({
        "toolCall": {"name": "write_file", "args": {"Path": "src/config.ts", "Content": sec_expr}}
    })
    assert non_test_sec["decision"] == "deny"
    assert "[SEC-001]" in non_test_sec["reason"]

    dummy_expr = "const " + "password = 'dummy_password';"
    dummy_res = handle_pre_tool_guard({
        "toolCall": {"name": "write_file", "args": {"Path": "tests/repro/auth.spec.ts", "Content": dummy_expr}}
    })
    assert dummy_res["decision"] == "allow"

    many_pw_then_sec = "\n".join(
        [f"await page.{'waitForTimeout'}(10{i});" for i in range(6)] + [sec_expr]
    )
    masked_res = handle_pre_tool_guard({
        "toolCall": {"name": "write_file", "args": {"Path": "tests/repro/mask.spec.ts", "Content": many_pw_then_sec}}
    })
    assert "[PW-001]" in masked_res["reason"]
    assert "[SEC-001]" in masked_res["reason"]

    dev_dir = tmp_path / "dev"
    qa_dir = tmp_path / "qa"
    dev_dir.mkdir()
    qa_dir.mkdir()
    (dev_dir / "qa-workspace.json").write_text(
        json.dumps({"version": 1, "source_root": ".", "qa_root": "../qa"}),
        encoding="utf-8",
    )
    (qa_dir / ".qa-state-broken.json").write_text("{broken json", encoding="utf-8")
    sess = handle_session_start({"workspacePaths": [str(dev_dir)]})
    msg = sess["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "CORRUPT_JSON" in msg

    entries = _split_gap_entries("### GAP-001: Bug title\nBody text\n#### Evidence\nsrc/app.ts:12\n")
    assert len(entries) == 1
    assert "#### Evidence" in entries[0]

    helper_js = (PROJECT_ROOT / "templates" / "playwright-annotate-helper.js").read_text(encoding="utf-8")
    assert "window.scrollX" in helper_js and "badge.offsetWidth" in helper_js
    agent_md = (PROJECT_ROOT / "agents" / "api-investigator.md").read_text(encoding="utf-8")
    assert "send_message" in agent_md and "401" in agent_md and "409" in agent_md
    pw_skill = (PROJECT_ROOT / "skills" / "playwright-investigation" / "SKILL.md").read_text(encoding="utf-8")
    assert "npx playwright cli" not in pw_skill
    cg_skill = (PROJECT_ROOT / "skills" / "codegraph-context-discovery" / "SKILL.md").read_text(encoding="utf-8")
    assert "codegraph sync" in cg_skill
    api_skill = (PROJECT_ROOT / "skills" / "api-investigation" / "SKILL.md").read_text(encoding="utf-8")
    assert "401" in api_skill and "409" in api_skill


def test_scan_bugs_detects_bug_pat_01_to_07_and_qa003_evidence_guard(tmp_path):
    """Verify zero-token bug_scanner catches BUG-PAT-01..07 cleanly and QA-003 accepts evidence proof."""
    from scripts.bug_scanner import scan_source_text, scan_targets
    from scripts.quality_gate import validate_qa_workflow_state

    sample_bad = (
        "const [imageUrl, setImageUrl] = useState([]);\n"
        "export async function updateProduct(req, res) {\n"
        "  if (!imageUrl) return;\n"
        "  if (data.originalPrice < data.price) return;\n"
        "  const safePrice = Math.max(0, Number(req.body.price));\n"
        "  const nextStatus = body.status || 'show';\n"
        "  const list = await prisma.order.findMany({ where: { ownerId: req.user.id } });\n"
        "  const one = await prisma.order.findUnique({ where: { id: req.params.id } });\n"
        "  const { q } = req.query;\n"
        "  const rows = await prisma.order.findMany({ orderBy: { [sort]: 'asc' } });\n"
        "  setIsSubmitting(true);\n"
        "  if (!req.body.title) return;\n"
        "  const slug = data.title.toLowerCase().replace(/[^a-z0-9]+/g, '-');\n"
        "  const csv = rows.map(r => [r.name, r.note].join(','));\n"
        "  const pt = points.find(x => x.id === id);\n"
        "  console.log(pt.name);\n"
        "}\n"
    )
    hits = scan_source_text(sample_bad, "src/pages/ProductAdmin.tsx")
    hit_ids = {h["pattern_id"] for h in hits}
    for expected in ("BUG-PAT-01", "BUG-PAT-02", "BUG-PAT-03", "BUG-PAT-04", "BUG-PAT-05", "BUG-PAT-06", "BUG-PAT-07"):
        assert expected in hit_ids, f"Missing {expected} in {hit_ids}"

    clean_file = tmp_path / "clean.ts"
    clean_file.write_text(
        "export function formatName(name: string): string {\n"
        "  const clean = name.normalize('NFD').replace(/[\\u0300-\\u036f]/g, '');\n"
        "  return clean.trim();\n"
        "}\n",
        encoding="utf-8",
    )
    clean_rep = scan_targets([clean_file], base_root=tmp_path)
    assert clean_rep["total_hotspots"] == 0

    # Isolated regressions for PR #7 findings:
    # BUG-PAT-06a alone (ASCII slug without .normalize('NFD'))
    slug_hits = scan_source_text(
        "const slug = title.toLowerCase().replace(/[^a-z0-9]+/g, '-');\n",
        "src/utils/slug.ts",
    )
    assert any(h["pattern_id"] == "BUG-PAT-06" and "Slug regex" in h["message"] for h in slug_hits)

    # BUG-PAT-06b alone even when an unrelated '=' and '.replace(' exist in the file
    csv_hits = scan_source_text(
        "export function exportCsv(rows: any[]) {\n"
        "  const clean = (s: string) => s.replace(/\\n/g, ' ');\n"
        "  return rows.map(r => [clean(r.name), r.note].join(','));\n"
        "}\n",
        "src/utils/csv.ts",
    )
    assert any(h["pattern_id"] == "BUG-PAT-06" and "CSV join" in h["message"] for h in csv_hits)

    # Clean formula-guarded CSV must NOT trigger BUG-PAT-06b
    safe_csv_hits = scan_source_text(
        "export function exportCsv(rows: any[]) {\n"
        "  const safe = (v: string) => /^[=+\\-@]/.test(v) ? `'${v}` : v;\n"
        "  return rows.map(r => [safe(r.name), safe(r.note)].join(','));\n"
        "}\n",
        "src/utils/csv.ts",
    )
    assert not any(h["pattern_id"] == "BUG-PAT-06" and "CSV join" in h["message"] for h in safe_csv_hits)

    # BUG-PAT-05 word boundary: 'country' must NOT act as 'try'
    loading_hits = scan_source_text(
        "async function submit(form: any) {\n"
        "  setIsSubmitting(true);\n"
        "  const country = form.country;\n"
        "  if (!country) return;\n"
        "}\n",
        "src/components/Form.tsx",
    )
    assert any(h["pattern_id"] == "BUG-PAT-05" for h in loading_hits)

    # BUG-PAT-03 Prettier multi-line method boundary: list scope must not leak into getOne
    idor_hits = scan_source_text(
        "class OrderService {\n"
        "  async list(userId: string) {\n"
        "    return prisma.order.findMany({\n"
        "      where: { ownerId: userId },\n"
        "    });\n"
        "  }\n"
        "  async getOne(id: string) {\n"
        "    return prisma.order.findUnique({ where: { id } });\n"
        "  }\n"
        "}\n",
        "src/services/order.service.ts",
    )
    assert any(h["pattern_id"] == "BUG-PAT-03" for h in idor_hits)

    cli_res = subprocess.run(
        [sys.executable, "-B", "-m", "scripts.cli", "scan-bugs", str(clean_file), "--compact"],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert cli_res.returncode == 0
    assert "[SCAN-BUGS]" in cli_res.stdout

    # QA-003 accepts guards backed by evidence or report_path without tests/guards/*.spec.ts
    st_ok = tmp_path / ".qa-state-ok.json"
    st_ok.write_text(
        json.dumps({
            "current_state": "GAP_ANALYSIS",
            "guards": [{"id": "GUARD-001", "title": "Auth guard", "evidence": "401 verified"}],
            "artifacts": {},
        }),
        encoding="utf-8",
    )
    assert not any(v.rule_id == "QA-003" for v in validate_qa_workflow_state(st_ok))

    st_bad = tmp_path / ".qa-state-bad.json"
    st_bad.write_text(
        json.dumps({
            "current_state": "GAP_ANALYSIS",
            "guards": [{"id": "GUARD-002", "title": "Unproven guard"}],
            "artifacts": {},
        }),
        encoding="utf-8",
    )
    assert any(v.rule_id == "QA-003" for v in validate_qa_workflow_state(st_bad))


def test_bug_scanner_pat_08_09_10_false_positive_filters_and_eval_runner(tmp_path):
    """Verify BUG-PAT-08..10 detect voucher-mini-app defects, UI clamps/self.reset stay clean, and eval_runner avoids guard prose collision."""
    from scripts.bug_scanner import scan_source_text, scan_targets
    from scripts.eval_runner import score_eval_run

    voucher_dir = PROJECT_ROOT / "evals" / "voucher-mini-app"
    rep = scan_targets([voucher_dir], base_root=PROJECT_ROOT)
    pat_ids = {h["pattern_id"] for h in rep["hotspots"]}
    assert {"BUG-PAT-08", "BUG-PAT-09", "BUG-PAT-10"} <= pat_ids
    assert rep["severity_counts"]["HIGH"] == 3
    assert not any(h["pattern_id"] == "FRIC-01" for h in rep["hotspots"])

    # UI geometry Math.min(..., Math.max(0, ...)) must NOT trigger BUG-PAT-01c
    geom_hits = scan_source_text(
        "function clampTile(x: number, maxWidth: number) {\n"
        "  const left = Math.min(maxWidth, Math.max(0, x));\n"
        "  return left;\n"
        "}\n",
        "src/components/welfareMap.js",
    )
    assert not any(h["pattern_id"] == "BUG-PAT-01" for h in geom_hits)

    # Guard verified in ## 2 with working-contrast mention in GAP-001 prose -> 0 false alarms
    gt_path = PROJECT_ROOT / "evals" / "ground_truth.json"
    md_ok = tmp_path / "ok-gaps.md"
    md_ok.write_text(
        "## 2. VERIFIED SECURITY GUARDS\n"
        "| GUARD-001 | RBAC | `server.py:redeem_voucher` | 403 parent blocked (không đủ quyền) | PASS |\n"
        "| GUARD-002 | Duplicate | `server.py:redeem_voucher` | 409 owned đã đổi trùng | PASS |\n"
        "## 3. SUSPECTED GAPs\n"
        "### GAP-001: Missing expired & stock checks on POST /api/redeem\n"
        "[CODE-CONFIRMED] [RUNTIME-CONFIRMED] `server.py` checks 409 owned/trùng correctly before skipping expired & stock checks on `/api/redeem`.\n"
        "### GAP-002: Negative quantity inflates points via total_cost\n"
        "[CODE-CONFIRMED] [RUNTIME-CONFIRMED] `server.py` allows negative quantity, cộng ngược points via total_cost.\n"
        "### GAP-003: handleRedeem swallows 500 error\n"
        "[CODE-CONFIRMED] [RUNTIME-CONFIRMED] `app.js` handleRedeem misses res.ok on 500/5xx -> thành công giả.\n",
        encoding="utf-8",
    )
    score_ok = score_eval_run(gt_path, md_ok, label="test-ok")
    assert score_ok["metrics"]["false_alarms"] == 0
    assert score_ok["metrics"]["overall_score"] == 100.0

    # GAP heading explicitly blaming the 409 duplicate guard MUST still be flagged as false alarm
    md_bad = tmp_path / "bad-gaps.md"
    md_bad.write_text(
        "## 2. VERIFIED SECURITY GUARDS\n"
        "| GUARD-002 | Duplicate | `server.py:redeem_voucher` | 409 owned đã đổi trùng | PASS |\n"
        "## 3. SUSPECTED GAPs\n"
        "### GAP-001: Duplicate redemption returns 409 owned error when user tries trùng\n"
        "[RUNTIME-CONFIRMED] `server.py` blocks second attempt.\n",
        encoding="utf-8",
    )
    score_bad = score_eval_run(gt_path, md_bad, label="test-bad")
    assert score_bad["metrics"]["false_alarms"] == 1

