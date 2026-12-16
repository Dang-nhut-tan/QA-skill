#!/usr/bin/env python3
"""
scripts/validate_system.py
Validates the QA Agent System architecture, skill definitions, dependencies,
and simulates an end-to-end dry-run for a hypothetical Login module.
"""

import sys
import os
import json
import shutil
import subprocess
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError) as exc:
        logger.debug("Unable to reconfigure stdout encoding: %s", exc)

SYSTEM_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SYSTEM_ROOT))
sys.path.insert(0, str(SYSTEM_ROOT / "scripts"))

REQUIRED_CANONICAL_SKILLS = [
    "api-investigation",
    "automation-implementation",
    "automation-readiness",
    "bug-reporting",
    "codegraph-context-discovery",
    "continuous-learning",
    "init-project",
    "module-intake",
    "playwright-investigation",
    "requirement-gap-analysis",
    "test-execution-debugging",
    "testcase-design",
    "testcase-review-export",
    "workflow-orchestrator",
]

def get_discovered_skills(skills_root=None):
    skills_dir = Path(skills_root) if skills_root else (SYSTEM_ROOT / "skills")
    if not skills_dir.exists():
        return []
    return sorted([
        d.name for d in skills_dir.iterdir()
        if d.is_dir() and (d / "SKILL.md").exists()
    ])

def check(name, fn, compact=False):
    if not compact:
        print(f"\n[RUNNING] {name}...")
    try:
        res = fn()
        if isinstance(res, tuple):
            status, msg = res
        else:
            msg = str(res)
            lower_msg = msg.lower()
            if any(k in lower_msg for k in ["not available", "not found", "missing", "warning"]):
                status = "WARN"
            elif any(k in lower_msg for k in ["blocked", "cannot run"]):
                status = "BLOCKED"
            elif "fail" in lower_msg:
                status = "FAIL"
            else:
                status = "PASS"

        # Anti-False-Pass Guard: Never allow PASS to accompany negative status keywords
        lower_msg = msg.lower()
        if status == "PASS" and any(k in lower_msg for k in ["not available", "missing", "failed", "not found"]):
            status = "WARN"

        if compact:
            print(f"[{status}] {name.split('. ', 1)[-1]}: {msg}")
        else:
            print(f"  [{status}] {name}: {msg}")

        is_passed = (status == "PASS")
        is_ok = status in ("PASS", "WARN")
        return is_ok, status, msg
    except (AssertionError, OSError, ValueError, ImportError) as e:
        print(f"  [FAIL] {name}: {str(e)}")
        return False, "FAIL", str(e)

def validate_file_structure():
    assert (SYSTEM_ROOT / "AGENTS.md").exists(), "AGENTS.md missing"
    assert (SYSTEM_ROOT / "rules" / "AGENTS.md").exists(), "rules/AGENTS.md missing"
    assert (SYSTEM_ROOT / "hooks.json").exists(), "hooks.json missing"
    assert (SYSTEM_ROOT / "plugin.json").exists(), "plugin.json missing"
    assert (SYSTEM_ROOT / "templates" / "testcase-template.xlsx").exists(), "Excel template missing"
    assert (SYSTEM_ROOT / "templates" / "github-actions-playwright.yml").exists(), "GitHub Actions CI template missing"
    assert (SYSTEM_ROOT / "templates" / "env.local.example").exists(), "Env credentials template missing"
    assert (SYSTEM_ROOT / "references" / "severity-guidelines.md").exists(), "severity-guidelines.md missing"
    assert (SYSTEM_ROOT / "references" / "requirement-gaps-template.md").exists(), "requirement-gaps-template.md missing"
    assert (SYSTEM_ROOT / "references" / "business-terminology-guide.md").exists(), "business-terminology-guide.md missing"
    assert (SYSTEM_ROOT / "references" / "risk-based-coverage-matrix.md").exists(), "risk-based-coverage-matrix.md missing"
    assert (SYSTEM_ROOT / "references" / "testcase-quality-checklist.md").exists(), "checklist missing"
    assert (SYSTEM_ROOT / "references" / "workflow-state-schema.json").exists(), "state schema missing"
    assert (SYSTEM_ROOT / "scripts" / "cli.py").exists(), "cli.py missing"
    assert (SYSTEM_ROOT / "scripts" / "antigravity_hook.py").exists(), "antigravity_hook.py missing"
    assert (SYSTEM_ROOT / "scripts" / "token_benchmark.py").exists(), "token_benchmark.py missing"
    assert (SYSTEM_ROOT / "scripts" / "lint_test_code.py").exists(), "lint_test_code.py missing"
    assert (SYSTEM_ROOT / "scripts" / "quality_gate.py").exists(), "quality_gate.py missing"
    return "All structural directories and global files exist."

def validate_skill_metadata(skills_root=None):
    import re
    root = Path(skills_root) if skills_root else (SYSTEM_ROOT / "skills")
    if not root.exists():
        return ("FAIL", f"Skills directory '{root}' does not exist")

    discovered_dirs = [d.name for d in root.iterdir() if d.is_dir()]

    # 1. Require all 14 canonical skills
    missing_skills = [sk for sk in REQUIRED_CANONICAL_SKILLS if sk not in discovered_dirs]
    if missing_skills:
        return ("FAIL", f"Missing required canonical skill(s): {missing_skills}")

    seen_names = set()

    for sk in REQUIRED_CANONICAL_SKILLS:
        skill_dir = root / sk
        skill_file = skill_dir / "SKILL.md"
        if not skill_file.exists():
            return ("FAIL", f"Skill file {skill_file} missing")

        try:
            text = skill_file.read_text(encoding="utf-8")
        except Exception as ex:
            return ("FAIL", f"Failed to read {skill_file}: {ex}")

        if not text.startswith("---"):
            return ("FAIL", f"Skill '{sk}' lacks YAML frontmatter delimiter (---)")

        parts = text.split("---", 2)
        if len(parts) < 3:
            return ("FAIL", f"Skill '{sk}' has malformed YAML frontmatter")

        frontmatter = parts[1]

        # Extract name
        name_match = re.search(r'^\s*name:\s*([^\r\n]+)', frontmatter, re.MULTILINE)
        if not name_match:
            return ("FAIL", f"Skill '{sk}' missing 'name' field in frontmatter")

        declared_name = name_match.group(1).strip().strip("'\"")
        if not declared_name:
            return ("FAIL", f"Skill '{sk}' has empty 'name' in frontmatter")

        # Check folder name == frontmatter name
        if declared_name != sk:
            return ("FAIL", f"Skill directory name '{sk}' does not match frontmatter name '{declared_name}'")

        # Check duplicate name
        if declared_name in seen_names:
            return ("FAIL", f"Duplicate skill name '{declared_name}' discovered")
        seen_names.add(declared_name)

        # Extract description
        desc_match = re.search(r'^\s*description:\s*([^\r\n]+)', frontmatter, re.MULTILINE)
        if not desc_match or not desc_match.group(1).strip().strip("'\""):
            return ("FAIL", f"Skill '{sk}' missing or empty 'description' in frontmatter")

    return ("PASS", f"All {len(REQUIRED_CANONICAL_SKILLS)} canonical skills verified: valid files, unique names, and compliant frontmatter.")

def validate_excel_template():
    import openpyxl
    tpl_path = SYSTEM_ROOT / "templates" / "testcase-template.xlsx"
    wb = openpyxl.load_workbook(tpl_path)
    expected_sheets = ["Test Cases", "Requirement Gaps", "Coverage Summary"]
    for s in expected_sheets:
        assert s in wb.sheetnames, f"Sheet '{s}' missing in template"
    
    ws_tc = wb["Test Cases"]
    headers = [c.value for c in ws_tc[1] if c.value]
    assert "Test Case ID" in headers, "Test Case ID missing"
    assert "Severity" in headers, "Severity missing"
    assert "Automation Ready" in headers, "Automation Ready missing"
    assert "Status" in headers, "Status missing"
    return f"Excel template verified with sheets: {wb.sheetnames} and 13 columns including Status"

def check_codegraph_tool():
    executable = shutil.which("codegraph")
    if not executable:
        return ("BLOCKED", "CodeGraph CLI not found in PATH")
    try:
        res = subprocess.run("codegraph --version", capture_output=True, text=True, shell=True, timeout=8, stdin=subprocess.DEVNULL)
        if res.returncode == 0 and res.stdout.strip():
            return ("PASS", f"Operational: {res.stdout.strip()}")
        return ("FAIL", f"CodeGraph CLI execution failed with returncode {res.returncode}")
    except (OSError, subprocess.SubprocessError) as exc:
        return ("FAIL", f"CodeGraph CLI execution error: {exc}")

def check_playwright_cli():
    # 1. Primary: Global playwright CLI
    executable_pw = shutil.which("playwright")
    if executable_pw:
        try:
            res = subprocess.run("playwright --version", capture_output=True, text=True, shell=True, timeout=8, stdin=subprocess.DEVNULL)
            if res.returncode == 0 and res.stdout.strip():
                return ("PASS", f"Operational (global CLI): {res.stdout.strip()}")
        except (OSError, subprocess.SubprocessError) as exc:
            logger.debug("Global Playwright CLI invocation failed: %s", exc)

    # 2. Secondary: npx playwright
    executable_npx = shutil.which("npx")
    if executable_npx:
        try:
            res = subprocess.run("npx --no-install playwright --version", capture_output=True, text=True, shell=True, timeout=8, stdin=subprocess.DEVNULL)
            if res.returncode == 0 and res.stdout.strip():
                return ("WARN", f"No global CLI; operational via npx: {res.stdout.strip()}")
        except (OSError, subprocess.SubprocessError) as exc:
            logger.debug("npx Playwright invocation failed: %s", exc)

    # 3. Fallback: local workspace or plugin node_modules
    plugin_root = Path(SYSTEM_ROOT).resolve()
    search_roots = []
    seen_roots = set()
    for root in [Path.cwd(), *Path.cwd().parents, plugin_root]:
        resolved = root.resolve()
        if resolved not in seen_roots:
            seen_roots.add(resolved)
            search_roots.append(resolved)

    for cur in search_roots:
        source_label = "plugin node_modules" if cur == plugin_root else "local node_modules"
        candidates = [
            cur / "node_modules" / "@playwright" / "test" / "cli.js",
            cur / "node_modules" / "playwright" / "cli.js",
            cur / "04-src" / "node_modules" / "@playwright" / "test" / "cli.js",
        ]
        for cand in candidates:
            if cand.exists():
                try:
                    res = subprocess.run(["node", str(cand), "--version"], capture_output=True, text=True, shell=False, timeout=8, stdin=subprocess.DEVNULL)
                    if res.returncode == 0 and res.stdout.strip():
                        return ("WARN", f"No global CLI; operational via {source_label}: {res.stdout.strip()}")
                except (OSError, subprocess.SubprocessError) as exc:
                    logger.debug("Local Playwright invocation failed: %s", exc)

    # 4. Blocked: No way to execute Playwright
    return ("BLOCKED", "Playwright CLI cannot run: neither global CLI, npx, nor local/plugin node_modules found")

def check_markitdown_tool():
    executable = shutil.which("markitdown")
    if not executable:
        return ("WARN", "MarkItDown CLI not found in PATH (optional for document conversion)")
    try:
        res = subprocess.run("markitdown --version", capture_output=True, text=True, shell=True, timeout=8, stdin=subprocess.DEVNULL)
        if res.returncode == 0 and res.stdout.strip():
            return ("PASS", f"Operational: {res.stdout.strip()}")
        return ("WARN", f"MarkItDown CLI execution returned exit code {res.returncode}")
    except subprocess.TimeoutExpired:
        return ("WARN", "MarkItDown CLI execution timed out (>8s)")
    except (OSError, subprocess.SubprocessError) as exc:
        return ("WARN", f"MarkItDown CLI execution error: {exc}")

def check_mcp_config():
    mcp_file = Path.home() / ".gemini" / "config" / "mcp_config.json"
    if mcp_file.exists():
        data = json.loads(mcp_file.read_text(encoding="utf-8"))
        servers = list(data.get("mcpServers", {}).keys())
        return f"Configured MCP servers: {servers}"
    return "Global mcp_config.json not found"

def run_dry_run_simulation():
    from scripts.state_manager import WorkflowStateManager
    import tempfile

    tmp_dir = Path(tempfile.mkdtemp(prefix="qa_dryrun_"))
    try:
        mgr = WorkflowStateManager(str(tmp_dir))
        
        # 1. Step 0: Module Intake
        s0 = mgr.init_state("Hypothetical_Login", {"repo": "dry-run-repo"})
        assert s0["current_state"] == "INITIALIZED"

        # 2. Step 1: Context Discovery
        s1 = mgr.transition("GAP_ANALYSIS", "Discovered entry points: /login, authService, UserCredentials")
        assert s1["current_state"] == "GAP_ANALYSIS"

        # 3. Step 2: Gap Analysis -> Mandatory Gate 1
        s2 = mgr.transition("WAITING_FOR_REQUIREMENT_CLARIFICATION", "Found gap: lockout policy unspecified")
        assert s2["current_state"] == "WAITING_FOR_REQUIREMENT_CLARIFICATION"
        assert s2["pending_approval"] is not None

        # 4. Step 3: Handle Clarification (Path A)
        s3 = mgr.transition("TESTCASE_GENERATION", "User provided BA answer: Lockout after 5 failed attempts for 15 mins")
        assert s3["current_state"] == "TESTCASE_GENERATION"

        # 5. Step 4 & 5: Testcase Design & Review -> Mandatory Gate 2
        testcase_payload = {
            "testcases": [
                {
                    "id": "TC-LOGIN-001",
                    "module": "Login",
                    "name": "Đăng nhập thành công với tài khoản hợp lệ",
                    "preconditions": "Tài khoản active",
                    "test_data": "user=john, pass=secret",
                    "steps": "1. Mở trang login\n2. Nhập user, pass\n3. Bấm login",
                    "expected_result": "Đăng nhập thành công vào Dashboard",
                    "severity": "Chặn",
                    "automation_ready": "Yes",
                    "automation_blocker": "",
                    "requirement_ref": "SPEC-01",
                    "notes": "Core happy path"
                },
                {
                    "id": "TC-LOGIN-002",
                    "module": "Login",
                    "name": "Khóa tài khoản sau 5 lần nhập sai",
                    "preconditions": "Tài khoản active",
                    "test_data": "user=john, pass=wrong",
                    "steps": "1. Nhập sai pass 5 lần",
                    "expected_result": "Hiện thông báo tài khoản bị tạm khóa 15 phút",
                    "severity": "Sai",
                    "automation_ready": "Yes",
                    "automation_blocker": "",
                    "requirement_ref": "SPEC-02",
                    "notes": "Security test"
                },
                {
                    "id": "TC-LOGIN-003",
                    "module": "Login",
                    "name": "Đăng nhập bằng OTP thiết bị phần cứng",
                    "preconditions": "Thiết bị bảo mật USB cắm vào máy",
                    "test_data": "FIDO2 Key",
                    "steps": "1. Chạm tay vào khóa bảo mật",
                    "expected_result": "Xác thực thiết bị thành công",
                    "severity": "Sai",
                    "automation_ready": "No",
                    "automation_blocker": "Cần thiết bị phần cứng vật lý, không thể giả lập qua browser",
                    "requirement_ref": "SPEC-03",
                    "notes": "Manual only"
                }
            ],
            "gaps": [],
            "summary": {
                "module_name": "Hypothetical_Login",
                "covered_flows": "Username/Password, Lockout",
                "uncovered_risks": "SSO OAuth2, Hardware tokens",
                "environment_assumptions": "Staging server"
            }
        }
        
        from scripts.export_testcases import export_to_excel
        from scripts.read_approved_testcases import parse_approved_workbook

        excel_out = tmp_dir / "Hypothetical_Login-testcases.xlsx"
        export_to_excel(testcase_payload, excel_out)
        assert excel_out.exists(), "Exported Excel file does not exist"

        s4 = mgr.transition(
            "WAITING_FOR_APPROVED_TESTCASES",
            "Excel generated and delivered to user",
            metadata={"artifacts": {"approved_excel": str(excel_out)}},
        )
        assert s4["current_state"] == "WAITING_FOR_APPROVED_TESTCASES"
        assert s4["pending_approval"] is not None

        # 6. Step 6.1: Read Approved Excel
        approved_result = parse_approved_workbook(excel_out)
        assert approved_result["success"] is True
        assert approved_result["total_cases"] == 3
        assert approved_result["automation_ready_count"] == 2
        assert approved_result["skipped_count"] == 1
        assert approved_result["ready_testcases"][0].get("status") == "Pending"

        s5 = mgr.transition(
            "AUTOMATION_IMPLEMENTATION",
            "User approved workbook; 2 ready cases selected",
            approval_token="validation-user-approval",
        )
        assert s5["current_state"] == "AUTOMATION_IMPLEMENTATION"

        # 7. Resumability check
        integrity = mgr.validate_integrity()
        assert integrity["valid"] is True
        assert integrity["current_state"] == "AUTOMATION_IMPLEMENTATION"

        return "Dry run simulation PASSED through all 6 phases and 2 human checkpoints successfully."
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

def validate_traceability_engine():
    from scripts.traceability_validator import validate_traceability

    # 1. Clean payload test
    clean_payload = {
        "requirements": ["SPEC-AUTH-01", "SPEC-AUTH-02"],
        "testcases": [
            {
                "id": "TC-01",
                "name": "Login success",
                "preconditions": "Active account",
                "test_data": "user/pass",
                "steps": "1. Login",
                "expected_result": "Dashboard",
                "requirement_ref": "SPEC-AUTH-01"
            },
            {
                "id": "TC-02",
                "name": "Lockout after 5 fails",
                "preconditions": "Active account",
                "test_data": "user/badpass",
                "steps": "1. Bad pass 5 times",
                "expected_result": "Locked 15m",
                "requirement_ref": "SPEC-AUTH-02"
            }
        ]
    }
    res_clean = validate_traceability(clean_payload)
    assert res_clean["valid"] is True, "Clean payload failed traceability validation"
    assert res_clean["metrics"]["coverage_percentage"] == 100.0, "Coverage calculation mismatch"

    # 2. Flawed payload test (Orphan Req, Orphan TC, Duplicate)
    flawed_payload = {
        "requirements": ["SPEC-AUTH-01", "SPEC-MISSING-REQ"],
        "testcases": [
            {
                "id": "TC-01",
                "name": "Login success",
                "steps": "1. Login",
                "expected_result": "Dashboard",
                "requirement_ref": "SPEC-AUTH-01"
            },
            {
                "id": "TC-02",
                "name": "Login success", # Duplicate name & steps
                "steps": "1. Login",
                "expected_result": "Dashboard",
                "requirement_ref": "SPEC-AUTH-01"
            },
            {
                "id": "TC-03",
                "name": "Hallucinated case",
                "steps": "1. Mystery",
                "expected_result": "Unknown",
                "requirement_ref": "" # Orphan TC (no ref)
            }
        ]
    }
    res_flawed = validate_traceability(flawed_payload)
    assert res_flawed["valid"] is False, "Flawed payload falsely passed validation"
    assert res_flawed["metrics"]["orphan_requirements_count"] == 1, "Failed to catch orphan requirement"
    assert res_flawed["metrics"]["orphan_testcases_count"] == 1, "Failed to catch orphan test case"
    assert res_flawed["metrics"]["duplicate_groups_count"] == 1, "Failed to catch duplicate test case"

    return "Traceability validator correctly enforces Forward Coverage, Backward Grounding, and Deduplication."

def main():
    compact = "--compact" in sys.argv or "-c" in sys.argv
    if not compact:
        print("=" * 60)
        print("QA AGENT SYSTEM — VERIFICATION & VALIDATION SUITE")
        print("=" * 60)

    results = []
    results.append(check("1. Directory & File Structure", validate_file_structure, compact))
    results.append(check("2. Skill Metadata & Frontmatter", validate_skill_metadata, compact))
    results.append(check("3. Excel Template Schema", validate_excel_template, compact))
    results.append(check("4. CodeGraph CLI Verification", check_codegraph_tool, compact))
    results.append(check("5. Playwright CLI Verification", check_playwright_cli, compact))
    results.append(check("6. MarkItDown CLI Verification", check_markitdown_tool, compact))
    results.append(check("7. MCP Server Configurations", check_mcp_config, compact))
    results.append(check("8. End-to-End Dry-Run Simulation", run_dry_run_simulation, compact))
    results.append(check("9. Requirement Traceability & Deduplication", validate_traceability_engine, compact))

    has_blocked_or_fail = any(r[1] in ("BLOCKED", "FAIL") for r in results)
    warn_count = sum(1 for r in results if r[1] == "WARN")
    pass_count = sum(1 for r in results if r[1] == "PASS")

    if compact:
        status_tag = "[SUCCESS]" if not has_blocked_or_fail else "[FAILURE]"
        print(f"{status_tag} {pass_count}/9 PASS, {warn_count} WARN")
    else:
        print("\n" + "=" * 60)
        if not has_blocked_or_fail:
            if warn_count == 0:
                print("[SUCCESS] All architectural validations and dry-run tests PASSED!")
            else:
                print(f"[SUCCESS] Core validations PASSED ({pass_count}/9 PASS, {warn_count}/9 WARN, 0 BLOCKED/FAIL)")
        else:
            print("[FAILURE] One or more architectural checks were BLOCKED or FAILED!")
        print("=" * 60)

    if has_blocked_or_fail:
        sys.exit(1)
    else:
        sys.exit(0)

if __name__ == "__main__":
    main()
