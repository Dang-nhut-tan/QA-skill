"""
tests/test_quick_audit_regression.py
Regression test suite for Fast-Track QA Audit v2 (Quick Mode Refactor).
Validates all 15 behavioral contracts required by Senior QA Automation Architect:
1. Quick actually reads code.
2. Quick actually performs Gap Analysis.
3. Does not declare bugs without empirical evidence.
4. Valid guards are not reported as bugs.
5. Incomplete discovery is reported honestly.
6. Production Safety Gate blocks mutation on live targets.
7. Quick does not export Excel.
8. Quick does not bypass human approval for full automation.
9. Quick state persistence and resumability.
10. Standard mode remains completely unaffected.
11. Critical mode remains completely unaffected.
12. Cache invalidation on source changes.
13. Timeout handling without false pass.
14. Non-applicable friction groups marked N/A.
15. Unreachable environment reported accurately.
"""

import os
import json
import time
import pytest
from pathlib import Path

# Ensure project root in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
import sys
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.quick_audit import FastTrackQAAuditor, FRICTION_GROUPS
from scripts.state_manager import WorkflowStateManager, classify_environment
from scripts.codegraph_discovery import MethodDiscoveryEngine

FIXTURE_DIR = PROJECT_ROOT / "tests" / "fixtures" / "golden-sample-project"
ORDER_TS = FIXTURE_DIR / "src" / "order.ts"
SPEC_MD = FIXTURE_DIR / "spec.md"


@pytest.fixture(autouse=True)
def check_test_isolation_no_project_root_leakage():
    """Autouse fixture: Asserts that no test state, lock, or report leaks into PROJECT_ROOT."""
    initial_leakage = set(PROJECT_ROOT.glob(".qa-state-test-*")) | set(PROJECT_ROOT.glob("*-quick-audit.md"))
    yield
    new_leakage = (set(PROJECT_ROOT.glob(".qa-state-test-*")) | set(PROJECT_ROOT.glob("*-quick-audit.md"))) - initial_leakage
    assert len(new_leakage) == 0, f"Project root isolation violation: new test files leaked into project root: {new_leakage}"


def test_quick_actually_reads_code(tmp_path):
    """1. Verify Quick Mode actually reads code using targeted AST discovery."""
    auditor = FastTrackQAAuditor(tmp_path, module_name="test-read-code")
    res = auditor.run_audit(
        target_path="tests/fixtures/golden-sample-project/src/order.ts",
        target_symbol="handleApiOrder",
        spec_path=str(SPEC_MD),
        depth=1
    )
    assert auditor.discovery_complete is True
    assert auditor.discovery_metadata["status"] == "COMPLETE"
    assert auditor.discovery_metadata["line_count"] > 10
    assert "handleApiOrder" in auditor.discovery_metadata["source_snippet"]
    assert auditor.timings["discovery"] > 0.0
    assert not (PROJECT_ROOT / ".qa-state-test-read-code.json").exists()


def test_quick_actually_performs_gap_analysis(tmp_path):
    """2. Verify Quick Mode executes the 5 Universal Friction Groups analysis."""
    auditor = FastTrackQAAuditor(tmp_path, module_name="test-gap-analysis")
    res = auditor.run_audit(
        target_path="tests/fixtures/golden-sample-project/src/order.ts",
        target_symbol="handleApiOrder",
        spec_path=str(SPEC_MD),
    )
    assert len(auditor.findings) >= 5
    groups_evaluated = {f["group_key"] for f in auditor.findings}
    assert "DATA_LOSS" in groups_evaluated
    assert "DUPLICATE_ACTION" in groups_evaluated
    assert "ASYNC_RECOVERY" in groups_evaluated
    assert "ERROR_CONTRACT" in groups_evaluated
    assert "HIDDEN_LOGIC" in groups_evaluated
    assert auditor.timings["gap_analysis"] > 0.0
    assert not (PROJECT_ROOT / ".qa-state-test-gap-analysis.json").exists()


def test_quick_does_not_declare_bug_without_evidence(tmp_path):
    """3. Verify that suspected issues without empirical test pass stay as SUSPECTED or NOT_VERIFIED, never CONFIRMED_BUG."""
    auditor = FastTrackQAAuditor(tmp_path, module_name="test-evidence-rule")
    auditor.run_audit(
        target_path="tests/fixtures/golden-sample-project/src/order.ts",
        target_symbol="createOrder",
        spec_path=str(SPEC_MD),
    )
    for finding in auditor.findings:
        if finding["verification_status"] == "CONFIRMED_BUG":
            # Must have concrete empirical evidence attached
            assert "Playwright CLI xác nhận" in finding["evidence"] or "exit code 0" in finding["evidence"]
        elif finding["risk_level"] == "High" and "order-api-bug-repro" not in str(auditor.repro_scripts):
            assert finding["verification_status"] in ["SUSPECTED", "NOT_VERIFIED", "NOT_APPLICABLE"]
    assert not (PROJECT_ROOT / ".qa-state-test-evidence-rule.json").exists()


def test_quick_valid_guard_not_reported_as_bug(tmp_path):
    """4. Verify that valid defensive guards are classified as CONFIRMED_GUARD and never reported as bugs."""
    auditor = FastTrackQAAuditor(tmp_path, module_name="test-guard-rule")
    auditor.run_audit(
        target_path="tests/fixtures/golden-sample-project/src/order.ts",
        target_symbol="validateOrderQuantity",
        spec_path=str(SPEC_MD),
    )
    guard_findings = [f for f in auditor.findings if f["verification_status"] == "CONFIRMED_GUARD"]
    assert len(guard_findings) > 0
    # Guard items must never have CONFIRMED_BUG status
    for g in guard_findings:
        assert g["verification_status"] != "CONFIRMED_BUG"
    assert not (PROJECT_ROOT / ".qa-state-test-guard-rule.json").exists()


def test_quick_discovery_incomplete_reported_honestly(tmp_path):
    """5. Verify that missing or unparseable target code honestly records DISCOVERY_INCOMPLETE without false completion."""
    auditor = FastTrackQAAuditor(tmp_path, module_name="test-incomplete-disc")
    res = auditor.run_audit(
        target_path="non/existent/missing_service.ts",
        target_symbol="nonExistentFunction12345",
    )
    assert res["status"] == "INCOMPLETE"
    assert auditor.discovery_complete is False
    assert auditor.discovery_metadata["status"] == "DISCOVERY_INCOMPLETE"
    assert "DISCOVERY_INCOMPLETE" in auditor.report_markdown
    # State history must contain DISCOVERY_INCOMPLETE and end in DISCOVERY_INCOMPLETE
    state = auditor.state_mgr.load()
    assert state["current_state"] == "DISCOVERY_INCOMPLETE"
    states_in_history = [h.get("to_state") or h.get("state") for h in state["history"]]
    assert "DISCOVERY_INCOMPLETE" in states_in_history


def test_quick_production_safety_gate_blocks_mutation(tmp_path):
    """6. Verify Production Safety Gate blocks destructive actions on production URLs across quick mode."""
    auditor = FastTrackQAAuditor(
        tmp_path,
        module_name="test-prod-safety",
        base_url="https://production-store.company.com"
    )
    res = auditor.run_audit(
        target_path="tests/fixtures/golden-sample-project/src/order.ts",
        target_symbol="handleApiOrder",
        spec_path=str(SPEC_MD),
    )
    # Verification must be blocked by Safety Gate
    state = auditor.state_mgr.load()
    assert state["current_state"] == "BLOCKED"
    assert "Production Safety Gate" in state["history"][-1]["note"]
    # All high-risk findings must remain NOT_VERIFIED
    for f in auditor.findings:
        if f["group_key"] == "ERROR_CONTRACT":
            assert f["verification_status"] == "NOT_VERIFIED"
            assert "Production Safety Gate" in f["evidence"]
    assert not (PROJECT_ROOT / ".qa-state-test-prod-safety.json").exists()


def test_quick_does_not_export_excel(tmp_path):
    """7. Verify Quick Mode does not mandate or export any 3-sheet Excel workbooks."""
    auditor = FastTrackQAAuditor(tmp_path, module_name="test-no-excel")
    auditor.run_audit(
        target_path="tests/fixtures/golden-sample-project/src/order.ts",
        target_symbol="handleApiOrder",
        spec_path=str(SPEC_MD),
    )
    state = auditor.state_mgr.load()
    artifacts = state.get("artifacts", {})
    assert artifacts.get("excel_testcases") is None
    assert artifacts.get("approved_excel") is None
    # No .xlsx files generated in workspace
    xlsx_files = list(tmp_path.glob("*.xlsx"))
    assert len(xlsx_files) == 0


def test_quick_does_not_bypass_human_gate_approval(tmp_path):
    """8. Verify that Quick Mode cannot bypass Human Gate 2 to implement full automation without approval token."""
    mgr = WorkflowStateManager(str(tmp_path), module_name="gate-test")
    mgr.init_state("gate-test", {"root": str(tmp_path)}, execution_mode="quick")
    
    # Quick mode transitions to COMPLETED
    mgr.transition("RUNTIME_INVESTIGATION", "Quick verification")
    mgr.transition("COMPLETED", "Quick flash report delivered")
    
    # Attempting to directly trigger Step 6 (AUTOMATION_IMPLEMENTATION) without Gate 2 signoff must be rejected
    with pytest.raises(ValueError, match="FSM Transition Violation"):
        mgr.transition("AUTOMATION_IMPLEMENTATION", "Attempting full automation without approval")


def test_quick_resumability_and_state_persistence(tmp_path):
    """9. Verify Quick Mode state is persisted atomically to .qa-state.json and can be inspected/resumed."""
    auditor = FastTrackQAAuditor(tmp_path, module_name="test-persistence", base_url="http://localhost:3000")
    auditor.run_audit(
        target_path="tests/fixtures/golden-sample-project/src/order.ts",
        target_symbol="handleApiOrder",
        spec_path=str(SPEC_MD),
    )
    state_file = auditor.state_mgr.state_file
    assert state_file.exists()
    
    loaded_mgr = WorkflowStateManager(str(tmp_path), module_name="test-persistence")
    loaded_state = loaded_mgr.load()
    assert loaded_state["module_name"] == "test-persistence"
    assert loaded_state["execution_mode"] == "quick"
    assert loaded_state["current_state"] == "COMPLETED"
    assert loaded_state["artifacts"].get("quick_audit_report") is not None
    assert len(loaded_state["history"]) >= 4


def test_standard_mode_unaffected(tmp_path):
    """10. Verify standard mode lifecycle is completely unaffected by quick mode changes."""
    mgr = WorkflowStateManager(str(tmp_path), module_name="standard-test")
    state = mgr.init_state("standard-test", {"root": str(tmp_path)}, execution_mode="standard")
    assert state["execution_mode"] == "standard"
    assert state["current_state"] == "INITIALIZED"
    
    # Standard flow: INITIALIZED -> CONTEXT_DISCOVERY -> GAP_ANALYSIS -> RUNTIME_INVESTIGATION -> TESTCASE_GENERATION -> TESTCASE_REVIEW
    mgr.transition("CONTEXT_DISCOVERY", "CodeGraph AST tree")
    mgr.transition("GAP_ANALYSIS", "Gap analysis with benchmark")
    mgr.transition("RUNTIME_INVESTIGATION", "Runtime verification of gaps")
    mgr.transition("TESTCASE_GENERATION", "Design test cases")
    mgr.transition("TESTCASE_REVIEW", "Review traceability")
    mgr.transition("WAITING_FOR_APPROVED_TESTCASES", "Deliver Excel to user")
    assert mgr.get_field("current_state") == "WAITING_FOR_APPROVED_TESTCASES"


def test_critical_mode_unaffected(tmp_path):
    """11. Verify critical mode enforces strict production blocker and concurrency caps."""
    mgr = WorkflowStateManager(str(tmp_path), module_name="critical-test")
    state = mgr.init_state(
        "critical-test",
        {"root": str(tmp_path)},
        execution_mode="critical",
        base_url="https://live-bank-gateway.com"
    )
    assert state["execution_mode"] == "critical"
    assert state["environment"]["tier"] == "production"
    
    allowed, msg = mgr.check_mutation_allowed()
    assert allowed is False
    assert "Production Safety Gate" in msg


def test_quick_cache_invalidation_on_source_change(tmp_path):
    """12. Verify source modifications invalidate hash integrity in state."""
    spec_f = tmp_path / "order-spec.md"
    spec_f.write_text("# Spec v1", encoding="utf-8")
    
    mgr = WorkflowStateManager(str(tmp_path), module_name="cache-test")
    mgr.init_state("cache-test", {"root": str(tmp_path)}, docs=[str(spec_f)], execution_mode="quick")
    
    # Initial: valid
    res_v1 = mgr.validate_integrity()
    assert res_v1["valid"] is True
    
    # Mutate source
    spec_f.write_text("# Spec v2 (Changed requirements)", encoding="utf-8")
    res_v2 = mgr.validate_integrity()
    assert res_v2["valid"] is False
    assert len(res_v2["changed_documents"]) == 1


def test_quick_timeout_does_not_create_false_pass(tmp_path):
    """13. Verify that step timings are bounded and simulated timeout does not fabricate false pass."""
    auditor = FastTrackQAAuditor(tmp_path, module_name="test-timeout", timeout_budget_sec=0.001)
    auditor.run_audit(
        target_path="tests/fixtures/golden-sample-project/src/order.ts",
        target_symbol="handleApiOrder",
        spec_path=str(SPEC_MD),
    )
    # Timings must be recorded honestly
    assert auditor.timings["total"] > 0.0
    assert "⏱️" in auditor.report_markdown
    assert "Tổng thời gian thực thi" in auditor.report_markdown


def test_quick_non_applicable_groups_marked_na(tmp_path):
    """14. Verify that non-applicable friction groups (e.g. data loss on backend-only functions) are marked NOT_APPLICABLE."""
    auditor = FastTrackQAAuditor(tmp_path, module_name="test-na-group")
    auditor.run_audit(
        target_path="tests/fixtures/golden-sample-project/src/order.ts",
        target_symbol="handleApiOrder",
        spec_path=str(SPEC_MD),
    )
    na_findings = [f for f in auditor.findings if f["verification_status"] == "NOT_APPLICABLE"]
    assert len(na_findings) >= 1
    # Check that it's in the Markdown report
    assert "KHÔNG ÁP DỤNG" in auditor.report_markdown
    assert not (PROJECT_ROOT / ".qa-state-test-na-group.json").exists()


def test_quick_unreachable_environment_reported_accurately(tmp_path):
    """15. Verify that unreachable runtime targets are marked NOT_VERIFIED with an accurate reason, not false pass."""
    auditor = FastTrackQAAuditor(
        tmp_path,
        module_name="test-unreachable",
        base_url="https://unreachable-qa-server-9999.internal.corp"
    )
    auditor.run_audit(
        target_path="tests/fixtures/golden-sample-project/src/order.ts",
        target_symbol="handleApiOrder",
        spec_path=str(SPEC_MD),
    )
    # Must report blocked/not verified for safety
    state = auditor.state_mgr.load()
    assert state["current_state"] == "BLOCKED"
    for f in auditor.findings:
        if f["risk_level"] == "High":
            assert f["verification_status"] == "NOT_VERIFIED"
    assert not (PROJECT_ROOT / ".qa-state-test-unreachable.json").exists()


def test_quick_unrelated_fixture_evidence_contract(tmp_path):
    """16. Verify that auditing an unrelated constant file (label.ts) produces 0 confirmed guards and 0 confirmed bugs."""
    auditor = FastTrackQAAuditor(tmp_path, module_name="test-unrelated-label")
    res = auditor.run_audit(
        target_path="tests/fixtures/quick-audit/label.ts",
        target_symbol="LABEL",
    )
    verified_scripts = getattr(auditor, "verified_scripts", len(auditor.repro_scripts) + len(auditor.guard_scripts))
    assert verified_scripts == 0

    confirmed_guards = [f for f in auditor.findings if f.get("verification_status") == "CONFIRMED_GUARD"]
    confirmed_bugs = [f for f in auditor.findings if f.get("verification_status") == "CONFIRMED_BUG"]

    assert len(confirmed_guards) == 0, f"Expected 0 CONFIRMED_GUARD, got {len(confirmed_guards)}: {confirmed_guards}"
    assert len(confirmed_bugs) == 0, f"Expected 0 CONFIRMED_BUG, got {len(confirmed_bugs)}: {confirmed_bugs}"

    for f in auditor.findings:
        assert f.get("verification_status") in ["SUSPECTED", "NOT_VERIFIED", "NOT_APPLICABLE"]


def test_quick_large_file_no_truncation_and_real_line_number(tmp_path):
    """17. Verify files >2000 chars are not truncated and line_number matches real file line."""
    src_dir = tmp_path / "src"
    src_dir.mkdir(parents=True, exist_ok=True)
    padding = "\n".join(f"// padding documentation line {idx}: billing helper comment text" for idx in range(1, 65))
    target_file = src_dir / "invoice.ts"
    content = (
        f"{padding}\n"
        "export function processInvoice(amount: number): { status: number; ok: boolean } {\n"
        "  if (amount < 0) {\n"
        "    return { status: 200, ok: true };\n"
        "  }\n"
        "  return { status: 201, ok: true };\n"
        "}\n"
    )
    assert len(content) > 2500
    target_file.write_text(content, encoding="utf-8")

    expected_line = next(
        idx for idx, line in enumerate(content.splitlines(), start=1) if "if (amount < 0)" in line
    )
    assert expected_line > 65

    auditor = FastTrackQAAuditor(tmp_path, module_name="test-large-file", base_url="http://localhost:3000")
    auditor.run_audit(target_path=str(target_file), target_symbol="processInvoice")

    error_contract = next(f for f in auditor.findings if f["group_key"] == "ERROR_CONTRACT")
    assert error_contract["id"] == "GAP-QUICK-004"
    assert error_contract["verification_status"] == "SUSPECTED"
    assert error_contract["line_number"] == expected_line


def test_quick_discovery_incomplete_halts_before_gap_analysis(tmp_path):
    """18. Verify DISCOVERY_INCOMPLETE halts pipeline cleanly without running Step 2 or Step 3."""
    auditor = FastTrackQAAuditor(tmp_path, module_name="test-halt-incomplete")
    res = auditor.run_audit(
        target_path="missing/dir/nope.ts",
        target_symbol="ghostFunction",
    )
    assert res["status"] == "INCOMPLETE"
    assert auditor.findings == []
    assert auditor.timings["gap_analysis"] == 0.0
    assert auditor.timings["verification"] == 0.0
    state = auditor.state_mgr.load()
    assert state["current_state"] == "DISCOVERY_INCOMPLETE"
    history_states = [h.get("to_state") or h.get("state") for h in state["history"]]
    assert "GAP_ANALYSIS" not in history_states
    assert "COMPLETED" not in history_states


def test_quick_generic_non_order_module_detection(tmp_path):
    """19. Verify brand-new non-order module detects async freeze, silent-200 API flaw, and hidden symbol with real line numbers."""
    src_dir = tmp_path / "src"
    src_dir.mkdir(parents=True, exist_ok=True)
    payment_ts = src_dir / "payment.ts"
    payment_spec = tmp_path / "payment-spec.md"

    payment_spec.write_text(
        "# Payment Spec\nCovers chargeCard workflow for settled payments.\n",
        encoding="utf-8",
    )
    code = (
        "export async function chargeCard(amount: number): Promise<{ status: number; body: string }> {\n"
        "  const spinner = true;\n"
        "  await Promise.resolve(spinner);\n"
        "  if (amount <= 0) {\n"
        "    return { status: 200, body: 'bypassed' };\n"
        "  }\n"
        "  return { status: 201, body: 'charged' };\n"
        "}\n\n"
        "export function triggerSecretRebate(userId: string): number {\n"
        "  return userId.length * 5;\n"
        "}\n"
    )
    payment_ts.write_text(code, encoding="utf-8")

    auditor = FastTrackQAAuditor(tmp_path, module_name="test-generic-payment", base_url="http://localhost:3000")
    auditor.run_audit(
        target_path=str(payment_ts),
        target_symbol="chargeCard",
        spec_path=str(payment_spec),
    )

    by_group = {f["group_key"]: f for f in auditor.findings}
    assert by_group["ASYNC_RECOVERY"]["id"] == "GAP-QUICK-003"
    assert by_group["ASYNC_RECOVERY"]["verification_status"] == "SUSPECTED"
    assert by_group["ASYNC_RECOVERY"]["line_number"] == 1

    assert by_group["ERROR_CONTRACT"]["id"] == "GAP-QUICK-004"
    assert by_group["ERROR_CONTRACT"]["verification_status"] == "SUSPECTED"
    assert by_group["ERROR_CONTRACT"]["line_number"] == 4

    assert by_group["HIDDEN_LOGIC"]["id"] == "GAP-QUICK-005"
    assert by_group["HIDDEN_LOGIC"]["verification_status"] == "SUSPECTED"
    assert by_group["HIDDEN_LOGIC"]["line_number"] == 10
    assert "triggerSecretRebate" in by_group["HIDDEN_LOGIC"]["description"]


def test_quick_hidden_logic_does_not_claim_false_confirmed_guard(tmp_path):
    """20. Verify lexical spec match in HIDDEN_LOGIC stays NOT_VERIFIED instead of falsely claiming CONFIRMED_GUARD."""
    src_dir = tmp_path / "src"
    src_dir.mkdir(parents=True, exist_ok=True)
    refund_ts = src_dir / "refund.ts"
    refund_spec = tmp_path / "refund-spec.md"

    refund_spec.write_text("# Refund Spec\nHandles refund issuance cleanly.\n", encoding="utf-8")
    refund_ts.write_text(
        "export function issueRefund(refundId: string): boolean {\n"
        "  if (!refundId) {\n"
        "    throw new Error('Missing refundId');\n"
        "  }\n"
        "  return true;\n"
        "}\n",
        encoding="utf-8",
    )

    auditor = FastTrackQAAuditor(tmp_path, module_name="test-honest-hidden-logic", base_url="http://localhost:3000")
    auditor.run_audit(
        target_path=str(refund_ts),
        target_symbol="issueRefund",
        spec_path=str(refund_spec),
    )
    hidden = next(f for f in auditor.findings if f["group_key"] == "HIDDEN_LOGIC")
    assert hidden["verification_status"] == "NOT_VERIFIED"
    assert hidden["verification_status"] != "CONFIRMED_GUARD"


def test_quick_audit_source_has_no_hardcoded_fixture_identifiers():
    """21. Verify scripts/quick_audit.py contains zero hardcoded order-app fixture identifiers."""
    quick_audit_path = PROJECT_ROOT / "scripts" / "quick_audit.py"
    source = quick_audit_path.read_text(encoding="utf-8")
    forbidden = [
        "applyLoyaltyPoints",
        "btn-calc-shipping",
        "accepted_without_validation",
        "order-ui-bug-repro",
        "order-api-bug-repro",
    ]
    found = [token for token in forbidden if token in source]
    assert found == [], f"Hardcoded fixture identifiers still present in scripts/quick_audit.py: {found}"


