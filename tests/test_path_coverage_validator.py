"""
tests/test_path_coverage_validator.py
Unit and CLI tests for scripts/path_coverage_validator.py:
- Mermaid flowchart parsing & McCabe Cyclomatic Complexity V(G)
- Independent path enumeration (PATH-01..N)
- Gate 1: 100% feasible White-Box path coverage & infeasible path justification
- Gate 2: Zero duplicates across White-Box & Black-Box layers
- Gate 3: Strict Grey-Box superset rule (total_unique_testcases > white_box_baseline_count)
- Gate 4: Explicit Black-Box contribution (BVA/EP/Decision Table/Negative)
"""

import json
import subprocess
import sys
from pathlib import Path

from scripts.path_coverage_validator import (
    enumerate_independent_paths,
    parse_mermaid_flowchart,
    validate_greybox_path_coverage,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "path_coverage_validator.py"

SAMPLE_MODULE_CONTEXT = """
# Module Context: Campaign Creation

```mermaid
flowchart TD
    Start([Open /partner/create]) --> Validate{Valid Form?}
    Validate -->|Yes| Submit[Submit Campaign]
    Validate -->|No| ShowErr[Show Validation Error]
    Submit --> SaveOK{API 200?}
    SaveOK -->|Yes| Done([Campaign Created])
    SaveOK -->|No| ApiErr[Show Error Toast]
```
"""


def test_parse_mermaid_flowchart_and_cyclomatic_complexity():
    graph = parse_mermaid_flowchart(SAMPLE_MODULE_CONTEXT)
    assert graph["flowchart_blocks_found"] == 1
    assert graph["node_count"] == 7
    assert graph["edge_count"] == 6
    assert graph["connected_components"] == 1
    # Multi-exit McCabe V(G) = E - N + 2P + (exits - 1) = 6 - 7 + 2(1) + (3 - 1) = 3
    assert graph["cyclomatic_complexity"] == 3
    assert set(graph["decision_nodes"]) == {"Validate", "SaveOK"}

    paths = enumerate_independent_paths(graph)
    assert len(paths) == 3
    assert [p["path_id"] for p in paths] == ["PATH-01", "PATH-02", "PATH-03"]


def test_greybox_validation_passes_when_all_gates_satisfied():
    payload = {
        "testcases": [
            {
                "id": "TC-CAMP-001",
                "name": "Create campaign successfully with valid inputs",
                "test_data": "students=50, title='Summer'",
                "steps": "1. Open /partner/create 2. Enter valid fields 3. Click Submit",
                "requirement_ref": "PATH-01 / SPEC-01",
                "layer": "grey-box",
            },
            {
                "id": "TC-CAMP-002",
                "name": "Display error toast when backend returns 500",
                "test_data": "students=50, mock_status=500",
                "steps": "1. Open /partner/create 2. Intercept API 500 3. Click Submit",
                "requirement_ref": "PATH-02 / SPEC-02",
                "layer": "white-box",
            },
            {
                "id": "TC-CAMP-003",
                "name": "Block submission when required title is empty",
                "test_data": "title=''",
                "steps": "1. Open /partner/create 2. Leave title empty 3. Click Submit",
                "requirement_ref": "PATH-03 / SPEC-03",
                "layer": "grey-box",
            },
            {
                "id": "TC-BVA-001",
                "name": "Reject negative student count at boundary (-1)",
                "test_data": "students=-1",
                "steps": "1. Open /partner/create 2. Enter -1 in student count 3. Click Next",
                "requirement_ref": "SPEC-04",
                "technique": "BVA",
                "layer": "black-box",
            },
            {
                "id": "TC-EP-001",
                "name": "Reject scientific notation letter e in numeric input",
                "test_data": "students='1e5'",
                "steps": "1. Open /partner/create 2. Type '1e5' in student count",
                "requirement_ref": "SPEC-04",
                "technique": "EP",
                "layer": "black-box",
            },
        ]
    }
    report = validate_greybox_path_coverage(SAMPLE_MODULE_CONTEXT, payload)
    assert report["is_valid"] is True
    assert report["path_coverage"]["orphan_paths"] == []
    assert report["greybox_metrics"]["duplicate_groups_count"] == 0
    assert report["greybox_metrics"]["total_unique_testcases"] == 5
    assert report["greybox_metrics"]["white_box_baseline_count"] == 3
    assert report["greybox_metrics"]["superset_satisfied"] is True


def test_fails_when_total_not_greater_than_whitebox_baseline():
    """Gate 3 must FAIL when suite only has 3 cases == 3 White-Box paths (no additive Black-Box)."""
    payload = {
        "testcases": [
            {
                "id": "TC-WB-001",
                "name": "Happy path create campaign",
                "test_data": "students=50",
                "steps": "1. Fill valid 2. Submit",
                "requirement_ref": "PATH-01",
                "layer": "white-box",
            },
            {
                "id": "TC-WB-002",
                "name": "API failure path",
                "test_data": "mock=500",
                "steps": "1. Fill valid 2. Mock 500 3. Submit",
                "requirement_ref": "PATH-02",
                "layer": "white-box",
            },
            {
                "id": "TC-WB-003",
                "name": "Invalid form path",
                "test_data": "title=''",
                "steps": "1. Leave empty 2. Submit",
                "requirement_ref": "PATH-03",
                "layer": "white-box",
            },
        ]
    }
    report = validate_greybox_path_coverage(SAMPLE_MODULE_CONTEXT, payload)
    assert report["is_valid"] is False
    gates = {v["gate"] for v in report["violations"]}
    assert "GATE_3_GREYBOX_SUPERSET" in gates
    assert "GATE_4_BLACKBOX_CONTRIBUTION" in gates


def test_fails_on_duplicate_whitebox_and_blackbox_testcases():
    """Gate 2 must catch identical steps+test_data duplicated between White-Box and Black-Box."""
    payload = {
        "testcases": [
            {
                "id": "TC-WB-001",
                "name": "White-box valid path",
                "test_data": "students=50",
                "steps": "1. Open page 2. Enter 50 3. Submit",
                "requirement_ref": "PATH-01",
                "layer": "white-box",
            },
            {
                "id": "TC-BB-001",
                "name": "Black-box happy path duplicate",
                "test_data": "students=50",
                "steps": "1. Open page 2. Enter 50 3. Submit",
                "requirement_ref": "SPEC-01",
                "technique": "EP",
                "layer": "black-box",
            },
            {
                "id": "TC-WB-002",
                "name": "API error path",
                "test_data": "mock=500",
                "steps": "1. Open page 2. Mock 500 3. Submit",
                "requirement_ref": "PATH-02",
                "layer": "white-box",
            },
            {
                "id": "TC-WB-003",
                "name": "Empty form path",
                "test_data": "title=''",
                "steps": "1. Open page 2. Submit empty",
                "requirement_ref": "PATH-03",
                "layer": "white-box",
            },
        ]
    }
    report = validate_greybox_path_coverage(SAMPLE_MODULE_CONTEXT, payload)
    assert report["is_valid"] is False
    gates = {v["gate"] for v in report["violations"]}
    assert "GATE_2_ZERO_DUPLICATES" in gates
    # After removing 1 duplicate, unique count is 3 == baseline 3 -> Gate 3 also triggers!
    assert "GATE_3_GREYBOX_SUPERSET" in gates


def test_fails_when_whitebox_path_is_missing():
    payload = {
        "testcases": [
            {
                "id": "TC-001",
                "name": "Happy path",
                "test_data": "a=1",
                "steps": "1. Step A",
                "requirement_ref": "PATH-01",
            },
            {
                "id": "TC-002",
                "name": "Error path",
                "test_data": "a=2",
                "steps": "1. Step B",
                "requirement_ref": "PATH-02",
            },
            {
                "id": "TC-BVA-001",
                "name": "Boundary negative",
                "test_data": "a=-1",
                "steps": "1. Step C",
                "technique": "BVA",
            },
            {
                "id": "TC-EP-001",
                "name": "Invalid partition",
                "test_data": "a='abc'",
                "steps": "1. Step D",
                "technique": "EP",
            },
        ]
    }
    report = validate_greybox_path_coverage(SAMPLE_MODULE_CONTEXT, payload)
    assert report["is_valid"] is False
    assert report["path_coverage"]["orphan_paths"] == ["PATH-03"]


def test_passes_with_justified_infeasible_path():
    payload = {
        "infeasible_paths": [
            {"path_id": "PATH-02", "reason": "API 500 unreachable when client blocks submission"}
        ],
        "testcases": [
            {
                "id": "TC-001",
                "name": "Happy path",
                "test_data": "a=1",
                "steps": "1. Step A",
                "requirement_ref": "PATH-01",
            },
            {
                "id": "TC-002",
                "name": "Validation path",
                "test_data": "a=''",
                "steps": "1. Step B",
                "requirement_ref": "PATH-03",
            },
            {
                "id": "TC-BVA-001",
                "name": "Boundary -1",
                "test_data": "a=-1",
                "steps": "1. Step C",
                "technique": "BVA",
            },
        ],
    }
    report = validate_greybox_path_coverage(SAMPLE_MODULE_CONTEXT, payload)
    assert report["is_valid"] is True
    assert report["path_coverage"]["white_box_baseline_count"] == 2
    assert report["greybox_metrics"]["total_unique_testcases"] == 3


def test_cli_analyze_and_validate(tmp_path):
    ctx_file = tmp_path / "module-context.md"
    ctx_file.write_text(SAMPLE_MODULE_CONTEXT, encoding="utf-8")

    # 1. --analyze mode
    res_analyze = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--analyze", str(ctx_file), "--json"],
        capture_output=True,
        text=True,
    )
    assert res_analyze.returncode == 0
    parsed = json.loads(res_analyze.stdout)
    assert parsed["graph_metrics"]["cyclomatic_complexity"] == 3
    assert len(parsed["independent_paths"]) == 3

    # 2. --help mode
    res_help = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--help"],
        capture_output=True,
        text=True,
    )
    assert res_help.returncode == 0
    assert "--analyze" in res_help.stdout
    assert "--compact" in res_help.stdout


def test_multi_diagram_and_rbac_preconditions_no_false_positives():
    """Verify multi-diagram V(G) sums per block and RBAC tests with distinct preconditions are not duplicates."""
    two_diagrams = """
```mermaid
flowchart TD
    A --> B{Check}
    B -->|Yes| C
    B -->|No| D
```
```mermaid
flowchart TD
    X --> Y
```
"""
    graph = parse_mermaid_flowchart(two_diagrams)
    assert graph["flowchart_blocks_found"] == 2
    # Block 1 V(G)=2, Block 2 V(G)=1 -> total V(G)=3 (NOT inflated by global extra_exits)
    assert graph["cyclomatic_complexity"] == 3

    payload = {
        "testcases": [
            {
                "id": "TC-RBAC-001",
                "name": "Brand can create campaign",
                "preconditions": "Logged in as brand1@demo",
                "test_data": "title='A'",
                "steps": "1. Open /partner/create 2. Submit",
                "requirement_ref": "PATH-01",
            },
            {
                "id": "TC-RBAC-002",
                "name": "Student blocked from creating campaign",
                "preconditions": "Logged in as student1@demo",
                "test_data": "title='A'",
                "steps": "1. Open /partner/create 2. Submit",
                "requirement_ref": "PATH-02",
                "technique": "DECISION_TABLE",
            },
            {
                "id": "TC-FLOW-003",
                "name": "Secondary linear flow",
                "preconditions": "Logged in",
                "test_data": "x=1",
                "steps": "1. Navigate X -> Y",
                "requirement_ref": "PATH-03",
            },
            {
                "id": "TC-BVA-001",
                "name": "Boundary negative check",
                "preconditions": "Logged in as brand1@demo",
                "test_data": "students=-1",
                "steps": "1. Enter -1 2. Submit",
                "technique": "BVA",
            },
        ]
    }
    report = validate_greybox_path_coverage(two_diagrams, payload)
    assert report["is_valid"] is True
    assert report["greybox_metrics"]["duplicate_groups_count"] == 0


def test_traceability_validator_dict_requirements_and_bva_distinct_data():
    """Verify traceability_validator supports --schema dict requirements and does not falsely deduplicate BVA inputs."""
    from scripts.traceability_validator import validate_traceability

    data = {
        "requirements": [{"id": "REQ-01", "title": "Student count range 1..100"}],
        "testcases": [
            {
                "id": "TC-BVA-001",
                "name": "Reject below minimum (0)",
                "preconditions": "On form",
                "test_data": "count=0",
                "steps": "1. Enter count 2. Click Submit",
                "expected_result": "Show range validation error",
                "requirement_ref": "REQ-01",
            },
            {
                "id": "TC-BVA-002",
                "name": "Reject above maximum (101)",
                "preconditions": "On form",
                "test_data": "count=101",
                "steps": "1. Enter count 2. Click Submit",
                "expected_result": "Show range validation error",
                "requirement_ref": "REQ-01",
            },
        ],
    }
    res = validate_traceability(data)
    assert res["valid"] is True
    assert res["metrics"]["duplicate_groups_count"] == 0
    assert res["metrics"]["orphan_requirements_count"] == 0


def test_state_manager_cli_register_guard_step_complete_and_quick_completed(tmp_path):
    """Verify register-guard, step-complete, unknown command exit 1, and quick COMPLETED validation."""
    sm_script = PROJECT_ROOT / "scripts" / "state_manager.py"

    # 1. Init in quick mode
    r1 = subprocess.run(
        [sys.executable, str(sm_script), "init", "QuickMod", "{}", "--mode", "quick"],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
    )
    assert r1.returncode == 0

    # 2. register-guard CLI works
    r2 = subprocess.run(
        [sys.executable, str(sm_script), "register-guard", "GUARD-001", "Block negative", "tests/guards/g1.spec.ts"],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
    )
    assert r2.returncode == 0
    assert "GUARD-001" in r2.stdout

    # 3. step-complete batch command sets artifact + transitions in 1 call
    r3 = subprocess.run(
        [
            sys.executable,
            str(sm_script),
            "step-complete",
            "RUNTIME_INVESTIGATION",
            "--artifact",
            "quick_audit_report=quick-report.md",
            "Quick audit verified",
        ],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
    )
    assert r3.returncode == 0

    r4 = subprocess.run(
        [sys.executable, str(sm_script), "transition", "COMPLETED", "Done quick mode"],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
    )
    assert r4.returncode == 0

    # 4. validate in COMPLETED (quick mode, no Excel) must PASS
    r5 = subprocess.run(
        [sys.executable, str(sm_script), "validate"],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
    )
    assert r5.returncode == 0
    assert "VALID: yes" in r5.stdout

    # 5. Unknown command must fail with exit code 1
    r6 = subprocess.run(
        [sys.executable, str(sm_script), "nonexistent-cmd"],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
    )
    assert r6.returncode == 1


def test_lint_hardening_pw001_pw002_pw003_arch002_and_pom_standards(tmp_path):
    """Verify P0/P1/P2 POM upgrades and hardened lint_test_code rules."""
    from scripts.lint_test_code import lint_file

    bad_spec = tmp_path / "bad_pom.spec.ts"
    bad_spec.write_text(
        "\n".join([
            "import { test, expect } from '@playwright/test';",
            "test('TC-001: Has ID', async ({ page }) => {",
            "  await page.waitForLoadState('network" + "idle');",
            "  expect.soft(page.getByRole('alert')).toBeVisible();",
            "  page.getByRole('button', { name: 'Save' }).click();",
            "});",
            "test('Missing ID in second test', async ({ page }) => {",
            "  await expect(page.getByRole('heading')).toBeVisible();",
            "});",
        ]),
        encoding="utf-8",
    )
    v_spec = lint_file(bad_spec)
    rule_ids = {v.rule_id for v in v_spec}
    assert "PW-001" in rule_ids  # networkidle
    assert "PW-002" in rule_ids  # floating expect.soft & locator.click
    assert "PW-003" in rule_ids  # second test missing traceable ID

    bad_py = tmp_path / "poll_loop.py"
    bad_py.write_text(
        "import time\ndef wait_ready():\n    while True:\n        time.sle" + "ep(1)\n",
        encoding="utf-8",
    )
    v_py = lint_file(bad_py)
    assert any(v.rule_id == "ARCH-002" for v in v_py)

    # Verify Senior POM standards are codified in automation-implementation skill
    auto_skill = (PROJECT_ROOT / "skills" / "automation-implementation" / "SKILL.md").read_text(encoding="utf-8")
    for token in ("storageState", "test.extend()", "browser.newContext", "test.step", "expect.soft"):
        assert token in auto_skill, f"automation-implementation missing Senior POM standard: {token}"


def test_p0_script_security_backup_traversal_and_crash_fixes(tmp_path):
    """Verify P0 fixes: environment parent lock, shipping/mapping redaction, .bak previous state, path traversal, verify_images CLI."""
    import pytest
    from scripts.state_manager import WorkflowStateManager, sanitize_metadata
    from scripts.codegraph_discovery import MethodDiscoveryEngine

    # 1. Parent key 'environment' cannot be overwritten via set_field
    mgr = WorkflowStateManager(workspace_root=tmp_path)
    mgr.init_state("PayMod", {"shipping_zone": "VN", "mapping_id": "M1"}, base_url="https://prod.example.com")
    with pytest.raises(PermissionError):
        mgr.set_field("environment", {"tier": "local", "allowlist_verified": True})

    # 2. Whole-token secret matching: 'shipping'/'mapping' allowed, 'user_pin' blocked
    safe = sanitize_metadata({"shipping_fee": 20, "mapping": "ok"})
    assert safe["shipping_fee"] == 20
    with pytest.raises(ValueError):
        sanitize_metadata({"user_pin": "1234"})

    # 3. .bak preserves previous state version (v1) when saving v2
    mgr.transition("CONTEXT_DISCOVERY", "Move to v2")
    bak = mgr.state_file.with_name(f"{mgr.state_file.name}.bak")
    assert bak.exists()
    bak_data = json.loads(bak.read_text(encoding="utf-8"))
    cur_data = json.loads(mgr.state_file.read_text(encoding="utf-8"))
    assert bak_data["current_state"] == "INITIALIZED"
    assert cur_data["current_state"] == "CONTEXT_DISCOVERY"

    # 4. Path traversal blocked in get_snippet_slice
    eng = MethodDiscoveryEngine(tmp_path)
    res = eng.get_snippet_slice("../../outside_secret.txt", 1, 5)
    eng.close()
    assert "Security Error" in res.get("error", "")

    # 5. verify_and_embed_images CLI exits cleanly (no KeyError) on missing report
    v_script = PROJECT_ROOT / "scripts" / "verify_and_embed_images.py"
    r = subprocess.run(
        [sys.executable, str(v_script), str(tmp_path / "missing-report.md")],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 1
    assert "KeyError" not in r.stderr
    assert "Report file not found" in r.stderr



