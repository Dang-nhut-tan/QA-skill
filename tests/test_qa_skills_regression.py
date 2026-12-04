#!/usr/bin/env python3
"""
tests/test_qa_skills_regression.py
Comprehensive regression test suite for the QA Agent Testing System.
Validates the 5 critical bug fixes and architecture enhancements using standard `unittest`:
1. state_manager: Order-preserving deduplication for lists of scalars and non-hashable dicts.
2. read_approved_testcases: Bilingual normalization (Yes/No, Có/Không) and strict error reporting.
3. export_testcases: Bilingual severity styling (Chặn/Critical, Sai/Major, Nhỏ/Minor).
4. traceability_validator: Context-aware slash splitting (preserving code file paths vs splitting paired requirement IDs).
5. learn_manager: Multi-root skills resolution and path traversal security guards.
"""

import sys
import os
import unittest
import tempfile
import json
import re
from pathlib import Path

# Add project root and scripts directory to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from scripts.state_manager import _dedup_list, WorkflowStateManager, classify_environment, STATE_TO_SKILL_MAP, VALID_STATES
from scripts.lint_test_code import lint_file
from scripts.read_approved_testcases import parse_automation_ready_val, desanitize_cell_value, parse_approved_workbook
from scripts.export_testcases import (
    style_severity_cell,
    sanitize_cell_value,
    FILL_CHAN,
    FILL_SAI,
    FILL_NHO
)
from scripts.traceability_validator import split_requirement_references
from scripts.learn_manager import resolve_skills_root, propose_learning, approve_learning, query_learnings
from scripts.verify_and_embed_images import verify_and_fix_report_images

class MockCell:
    def __init__(self, value=None):
        self.value = value
        self.fill = None
        self.font = None
        self.alignment = None

class TestQASkillsRegression(unittest.TestCase):

    # =========================================================================
    # Test 1: state_manager list deduplication
    # =========================================================================
    def test_dedup_list_scalars_preserves_order(self):
        input_list = ["Step 1", "Step 2", "Step 1", "Step 3", "Step 2"]
        expected = ["Step 1", "Step 2", "Step 3"]
        self.assertEqual(_dedup_list(input_list), expected)

    def test_dedup_list_dicts_no_type_error(self):
        # Dicts are unhashable in standard set()
        d1 = {"id": "GAP-001", "name": "Auth Issue"}
        d2 = {"name": "Auth Issue", "id": "GAP-001"} # Same content, different key order
        d3 = {"id": "GAP-002", "name": "Timeout Issue"}
        
        merged = _dedup_list([d1, d2, d3])
        self.assertEqual(len(merged), 2)
        self.assertEqual(merged[0]["id"], "GAP-001")
        self.assertEqual(merged[1]["id"], "GAP-002")

    def test_workflow_state_manager_transition_with_dict_metadata(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            mgr = WorkflowStateManager(tmp_dir)
            mgr.init_state("TestModule", {"repo": "test"})
            
            # Transition with clarification_issues list of dicts
            issues = [{"id": "GAP-001", "title": "Issue 1"}]
            state = mgr.transition(
                "WAITING_FOR_REQUIREMENT_CLARIFICATION",
                "Found gaps",
                metadata={"clarification_issues": issues}
            )
            self.assertEqual(len(state["clarification_issues"]), 1)
            
            # Transition again appending another dict and a duplicate dict
            issues_next = [
                {"title": "Issue 1", "id": "GAP-001"}, # duplicate
                {"id": "GAP-002", "title": "Issue 2"}
            ]
            state2 = mgr.transition(
                "WAITING_FOR_REQUIREMENT_CLARIFICATION",
                "Appended gaps",
                metadata={"clarification_issues": issues_next}
            )
            self.assertEqual(len(state2["clarification_issues"]), 2)

    # =========================================================================
    # Test 2: read_approved_testcases bilingual normalization
    # =========================================================================
    def test_automation_ready_truthy_values(self):
        truthy_inputs = ["Yes", "yes", "Y", "y", "True", "true", "1", "Có", "có", "Co", "co"]
        for val in truthy_inputs:
            with self.subTest(val=val):
                self.assertTrue(parse_automation_ready_val(val, row_idx=2))

    def test_automation_ready_falsy_values(self):
        falsy_inputs = ["No", "no", "N", "n", "False", "false", "0", "Không", "không", "Khong", "", None]
        for val in falsy_inputs:
            with self.subTest(val=val):
                self.assertFalse(parse_automation_ready_val(val, row_idx=2))

    def test_automation_ready_invalid_values_raise_error_with_row(self):
        invalid_inputs = ["Yess", "Oki", "Được", "Chắc chắn", "abc", 123]
        for val in invalid_inputs:
            with self.subTest(val=val):
                with self.assertRaises(ValueError) as ctx:
                    parse_automation_ready_val(val, row_idx=15)
                self.assertIn("row 15", str(ctx.exception))

    # =========================================================================
    # Test 3: export_testcases bilingual severity styling
    # =========================================================================
    def test_severity_styling_vietnamese(self):
        c1 = MockCell("Chặn")
        style_severity_cell(c1)
        self.assertEqual(c1.fill, FILL_CHAN)

        c2 = MockCell("Sai")
        style_severity_cell(c2)
        self.assertEqual(c2.fill, FILL_SAI)

        c3 = MockCell("Nhỏ")
        style_severity_cell(c3)
        self.assertEqual(c3.fill, FILL_NHO)

    def test_severity_styling_english(self):
        for val in ["Critical", "critical", "Blocker", "blocker"]:
            with self.subTest(val=val):
                cell = MockCell(val)
                style_severity_cell(cell)
                self.assertEqual(cell.fill, FILL_CHAN)

        for val in ["Major", "major"]:
            with self.subTest(val=val):
                cell = MockCell(val)
                style_severity_cell(cell)
                self.assertEqual(cell.fill, FILL_SAI)

        for val in ["Minor", "minor", "Trivial", "low"]:
            with self.subTest(val=val):
                cell = MockCell(val)
                style_severity_cell(cell)
                self.assertEqual(cell.fill, FILL_NHO)

    def test_sanitize_cell_value_prevents_formula_injection(self):
        # Normal values untouched
        self.assertEqual(sanitize_cell_value("Normal text"), "Normal text")
        self.assertEqual(sanitize_cell_value("123"), "123")
        self.assertEqual(sanitize_cell_value(456), 456)
        self.assertIsNone(sanitize_cell_value(None))

        # Basic formula prefixes
        for prefix in ["=", "+", "-", "@"]:
            val = f"{prefix}SUM(A1:A10)"
            self.assertEqual(sanitize_cell_value(val), f"'{val}")

        # Leading spaces, tabs, newlines before formula prefixes
        leading_cases = [
            " =1+1",
            "   +cmd|' /C calc'!A0",
            "\t-2+3",
            "\n@SUM(1,2)",
            "  \t =10*2",
        ]
        for val in leading_cases:
            with self.subTest(val=val):
                self.assertEqual(sanitize_cell_value(val), f"'{val}")

    def test_desanitize_cell_value_reverses_formula_escaping(self):
        """Verify desanitize_cell_value reverses formula injection escaping cleanly."""
        self.assertEqual(desanitize_cell_value("Normal text"), "Normal text")
        self.assertEqual(desanitize_cell_value("123"), "123")
        self.assertEqual(desanitize_cell_value(""), "")
        self.assertEqual(desanitize_cell_value(None), "")

        # Escaped formulas/negatives must be restored
        self.assertEqual(desanitize_cell_value("'-500"), "-500")
        self.assertEqual(desanitize_cell_value("'=SUM(A1:A10)"), "=SUM(A1:A10)")
        self.assertEqual(desanitize_cell_value("'+cmd"), "+cmd")
        self.assertEqual(desanitize_cell_value("'@ref"), "@ref")

        # Ordinary text with apostrophe not matching formula prefixes must be preserved
        self.assertEqual(desanitize_cell_value("'hello'"), "'hello'")
        self.assertEqual(desanitize_cell_value("don't"), "don't")

    # =========================================================================
    # Test 4: traceability_validator context-aware slash splitting
    # =========================================================================
    def test_traceability_paired_requirement_ids_are_split(self):
        res = split_requirement_references("REQ-01/REQ-02")
        self.assertEqual(res, ["REQ-01", "REQ-02"])

        res2 = split_requirement_references("SPEC-AU-01/SPEC-AU-02")
        self.assertEqual(res2, ["SPEC-AU-01", "SPEC-AU-02"])

    def test_traceability_file_paths_are_preserved(self):
        # File paths with slash and extension or line number must NOT be chopped into pieces
        cases = [
            "src/features/auth/useLogin.ts#L45",
            "./scripts/state_manager.py",
            "C:/projects/myapp/index.ts#L10",
            "auth/login.py"
        ]
        for p in cases:
            with self.subTest(path=p):
                res = split_requirement_references(p)
                self.assertEqual(res, [p])

    def test_traceability_mixed_file_path_and_spec_are_split_properly(self):
        mixed = "src/features/auth/useLogin.ts#L45 / SPEC-01"
        res = split_requirement_references(mixed)
        self.assertEqual(res, ["src/features/auth/useLogin.ts#L45", "SPEC-01"])

    def test_traceability_standard_delimiters(self):
        standard = "REQ-A, REQ-B; REQ-C | REQ-D"
        res = split_requirement_references(standard)
        self.assertEqual(res, ["REQ-A", "REQ-B", "REQ-C", "REQ-D"])

    # =========================================================================
    # Test 5: learn_manager multi-root skills resolution & security
    # =========================================================================
    def test_learn_manager_resolves_embedded_agent_skills(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            embedded_dir = tmp_root / ".agent" / "skills"
            embedded_dir.mkdir(parents=True)
            
            resolved = resolve_skills_root(explicit_root=str(tmp_root))
            self.assertEqual(resolved, embedded_dir.resolve())

    def test_learn_manager_resolves_verified_repo_skills(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            skills_dir = tmp_root / "skills"
            skills_dir.mkdir(parents=True)
            (tmp_root / "scripts").mkdir(parents=True)
            (tmp_root / "plugin.json").write_text("{}", encoding="utf-8")
            (tmp_root / "scripts" / "learn_manager.py").write_text("# marker", encoding="utf-8")
            
            resolved = resolve_skills_root(explicit_root=str(tmp_root))
            self.assertEqual(resolved, skills_dir.resolve())

    def test_learn_manager_rejects_unverified_explicit_root(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            # Empty folder without .agent/skills or verified markers
            with self.assertRaises(RuntimeError) as ctx:
                resolve_skills_root(explicit_root=str(tmp_root))
            self.assertIn("does not have a valid skills layout", str(ctx.exception))

    # =========================================================================
    # Test 6: verify_and_embed_images for visual proof reliability
    # =========================================================================
    def test_verify_report_images_detects_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            report = tmp_root / "test-gaps.md"
            report.write_text("![Missing](./screenshots/non_existent.png)\n", encoding="utf-8")
            res = verify_and_fix_report_images(report, tmp_root)
            self.assertFalse(res["success"])
            self.assertEqual(len(res["missing_images"]), 1)
            self.assertEqual(res["missing_images"][0]["line"], 1)

    def test_verify_report_images_passes_and_injects_fallback_for_existing_file(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            screenshots_dir = tmp_root / "screenshots"
            screenshots_dir.mkdir(parents=True)
            img = screenshots_dir / "valid.png"
            img.write_bytes(b"\x89PNG\r\n\x1a\nfakeimage")
            
            report = tmp_root / "test-gaps.md"
            report.write_text("![Valid](./screenshots/valid.png)\n", encoding="utf-8")
            
            res = verify_and_fix_report_images(report, tmp_root, auto_fix_links=True)
            self.assertTrue(res["success"])
            self.assertEqual(len(res["found_images"]), 1)
            self.assertTrue(res["report_modified"])
            
            updated_content = report.read_text(encoding="utf-8")
            self.assertIn("file:///", updated_content)
            self.assertIn("Mở ảnh gốc", updated_content)


    # =========================================================================
    # Test 7: Security Sanitizer - Secret keys rejected from state metadata
    # =========================================================================
    def test_state_manager_rejects_plaintext_secrets_in_init(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            mgr = WorkflowStateManager(tmp_dir)
            forbidden_keys = [
                {"db_password": "supersecretpassword"},
                {"auth_token": "bearer xyz123"},
                {"client_secret": "my-secret-key"},
                {"api_key": "AIzaSy..."}
            ]
            for bad_meta in forbidden_keys:
                with self.subTest(meta=bad_meta):
                    with self.assertRaises(ValueError) as ctx:
                        mgr.init_state("AuthModule", bad_meta)
                    self.assertIn("Security Alert", str(ctx.exception))

    def test_state_manager_rejects_plaintext_secrets_in_transition(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            mgr = WorkflowStateManager(tmp_dir)
            mgr.init_state("AuthModule", {"repo": "myapp"})
            with self.assertRaises(ValueError) as ctx:
                mgr.transition(
                    "WAITING_FOR_REQUIREMENT_CLARIFICATION",
                    "Attempting to log secret",
                    metadata={"user_password": "PlainPassword123"}
                )
            self.assertIn("Security Alert", str(ctx.exception))

    def test_state_manager_accepts_clean_metadata(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            mgr = WorkflowStateManager(tmp_dir)
            state = mgr.init_state("AuthModule", {"repo_name": "clean-repo", "module_version": "1.2.0"})
            self.assertEqual(state["repo_info"]["module_version"], "1.2.0")

    # =========================================================================
    # Test 8: FSM State Transition Matrix Validation
    # =========================================================================
    def test_fsm_rejects_invalid_state_jumps(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            mgr = WorkflowStateManager(tmp_dir)
            mgr.init_state("TestModule", {"repo": "test"})
            
            # INITIALIZED directly to COMPLETED is forbidden
            with self.assertRaises(ValueError) as ctx:
                mgr.transition("COMPLETED", "Illegal jump directly to completed")
            self.assertIn("FSM Transition Violation", str(ctx.exception))

            # INITIALIZED directly to AUTOMATION_IMPLEMENTATION is forbidden
            with self.assertRaises(ValueError) as ctx:
                mgr.transition("AUTOMATION_IMPLEMENTATION", "Illegal jump skipping gates")
            self.assertIn("FSM Transition Violation", str(ctx.exception))

    def test_fsm_allows_valid_linear_transitions(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            mgr = WorkflowStateManager(tmp_dir)
            mgr.init_state("TestModule", {"repo": "test"})
            
            # Step 1 -> GAP_ANALYSIS
            s1 = mgr.transition("GAP_ANALYSIS", "Starting gap analysis")
            self.assertEqual(s1["current_state"], "GAP_ANALYSIS")

            # Step 2 -> WAITING_FOR_REQUIREMENT_CLARIFICATION
            s2 = mgr.transition("WAITING_FOR_REQUIREMENT_CLARIFICATION", "Human Gate 1")
            self.assertEqual(s2["current_state"], "WAITING_FOR_REQUIREMENT_CLARIFICATION")

            # Step 3 -> TESTCASE_GENERATION
            s3 = mgr.transition("TESTCASE_GENERATION", "User approved, designing test cases")
            self.assertEqual(s3["current_state"], "TESTCASE_GENERATION")

    # =========================================================================
    # Test 9: Zero Token Bloat Continuous Learning (Skill Immutability)
    # =========================================================================
    def test_learn_manager_does_not_mutate_skill_md_on_approval(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            skills_dir = tmp_root / "skills" / "automation-implementation"
            skills_dir.mkdir(parents=True)
            (tmp_root / "scripts").mkdir(parents=True)
            (tmp_root / "plugin.json").write_text("{}", encoding="utf-8")
            (tmp_root / "scripts" / "learn_manager.py").write_text("# marker", encoding="utf-8")
            
            skill_md = skills_dir / "SKILL.md"
            initial_content = "---\nname: automation-implementation\n---\n# Original Skill Instructions\nStrictly immutable.\n"
            skill_md.write_text(initial_content, encoding="utf-8")

            # Propose learning
            proposal = propose_learning(
                title="Flaky Submit Button Wait",
                issue="Button click race condition in slow 3G",
                root_cause="useSubmitOnce hook async transition",
                solution="Use waitForResponse instead of arbitrary delay",
                target_skill="automation-implementation",
                tags=["flaky", "submit"],
                project_root=str(tmp_root)
            )
            self.assertEqual(proposal["status"], "PENDING_APPROVAL")

            # Approve learning
            approved = approve_learning(proposal["id"], project_root=str(tmp_root))
            self.assertEqual(approved["status"], "APPLIED")

            # CRITICAL ASSERTION: SKILL.md must remain COMPLETELY UNCHANGED
            current_content = skill_md.read_text(encoding="utf-8")
            self.assertEqual(current_content, initial_content, "SKILL.md must NEVER be modified to avoid token bloat!")

            # Verify structured JSON contains the approved learning
            learnings_file = tmp_root / "references" / "project-learnings.json"
            self.assertTrue(learnings_file.exists())
            with open(learnings_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.assertTrue(any(item["id"] == proposal["id"] and item["status"] == "APPLIED" for item in data.get("applied", [])))

            # Verify dynamic query retrieves the learning
            queried = query_learnings(project_root=str(tmp_root))
            self.assertEqual(len(queried), 1)
            self.assertEqual(queried[0]["id"], proposal["id"])


    # =========================================================================
    # Test 10: Enterprise Hardening V2 (Hyphenated keys, URI redaction, FSM Rollback)
    # =========================================================================
    def test_state_manager_rejects_hyphenated_and_advanced_secret_keys(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            mgr = WorkflowStateManager(tmp_dir)
            hyphen_cases = [
                {"x-api-key": "secret_key_1"},
                {"auth-token": "jwt.abc.xyz"},
                {"access-key-id": "AKIA123"},
                {"jwt": "header.payload.sig"},
                {"bearer": "token123"},
                {"passphrase": "my long pass phrase"},
                {"otp": "123456"}
            ]
            for case in hyphen_cases:
                with self.subTest(case=case):
                    with self.assertRaises(ValueError) as ctx:
                        mgr.init_state("AuthModule", case)
                    self.assertIn("Security Alert", str(ctx.exception))

    def test_state_manager_redacts_credentials_in_uri(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            mgr = WorkflowStateManager(tmp_dir)
            clean_meta = {
                "db_uri": "postgres://admin:SuperSecretPass123@staging-db:5432/main",
                "api_endpoint": "https://service_user:Token999@api.example.com/v1"
            }
            state = mgr.init_state("DataModule", clean_meta)
            db_res = state["repo_info"]["db_uri"]
            api_res = state["repo_info"]["api_endpoint"]
            self.assertNotIn("SuperSecretPass123", db_res)
            self.assertIn("***REDACTED***", db_res)
            self.assertNotIn("Token999", api_res)
            self.assertIn("***REDACTED***", api_res)

    def test_fsm_allows_clarification_and_execution_rollback(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            mgr = WorkflowStateManager(tmp_dir)
            mgr.init_state("AuthModule", {"repo": "app"})
            
            # 1. INITIALIZED -> GAP_ANALYSIS -> WAITING_FOR_REQUIREMENT_CLARIFICATION
            mgr.transition("GAP_ANALYSIS", "Found gaps")
            mgr.transition("WAITING_FOR_REQUIREMENT_CLARIFICATION", "Human Gate 1")

            # 2. Rollback to CONTEXT_DISCOVERY when BA updates spec scope
            s_disc = mgr.transition("CONTEXT_DISCOVERY", "BA updated spec, re-scanning context")
            self.assertEqual(s_disc["current_state"], "CONTEXT_DISCOVERY")

            # 3. Advance to AUTOMATION_EXECUTION
            mgr.transition("GAP_ANALYSIS", "Analysis 2")
            mgr.transition("RUNTIME_INVESTIGATION", "Runtime verify")
            mgr.transition("TESTCASE_GENERATION", "Gen testcases")
            mgr.transition("TESTCASE_REVIEW", "Review")
            approved_workbook = Path(tmp_dir) / "approved-testcases.xlsx"
            approved_workbook.write_bytes(b"approved")
            mgr.transition(
                "WAITING_FOR_APPROVED_TESTCASES",
                "Gate 2",
                metadata={"artifacts": {"approved_excel": str(approved_workbook)}},
            )
            mgr.transition("AUTOMATION_IMPLEMENTATION", "Writing tests", approval_token="approved")
            mgr.transition("AUTOMATION_EXECUTION", "Running suite")

            # 4. Rollback from AUTOMATION_EXECUTION to GAP_ANALYSIS when test exposes spec defect
            s_back = mgr.transition("GAP_ANALYSIS", "Spec bug discovered during test execution")
            self.assertEqual(s_back["current_state"], "GAP_ANALYSIS")

    def test_fsm_blocks_excessive_clarification_loops(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            mgr = WorkflowStateManager(tmp_dir)
            mgr.init_state("AuthModule", {"repo": "app"})
            mgr.transition("GAP_ANALYSIS", "1")
            mgr.transition("WAITING_FOR_REQUIREMENT_CLARIFICATION", "Gate")

            # Loop 1
            mgr.transition("GAP_ANALYSIS", "Back 1")
            mgr.transition("WAITING_FOR_REQUIREMENT_CLARIFICATION", "Gate")

            # Loop 2
            mgr.transition("GAP_ANALYSIS", "Back 2")
            mgr.transition("WAITING_FOR_REQUIREMENT_CLARIFICATION", "Gate")

            # Loop 3 must be blocked by safety guard
            with self.assertRaises(ValueError) as ctx:
                mgr.transition("GAP_ANALYSIS", "Back 3")
            self.assertIn("FSM Safety Guard: Exceeded maximum allowed clarification loops", str(ctx.exception))

    def test_learn_manager_query_filters_by_target_skill(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            (tmp_root / "skills" / "skill-a").mkdir(parents=True)
            (tmp_root / "skills" / "skill-b").mkdir(parents=True)
            (tmp_root / "scripts").mkdir(parents=True)
            (tmp_root / "plugin.json").write_text("{}", encoding="utf-8")
            (tmp_root / "scripts" / "learn_manager.py").write_text("# marker", encoding="utf-8")
            (tmp_root / "skills" / "skill-a" / "SKILL.md").write_text("# A", encoding="utf-8")
            (tmp_root / "skills" / "skill-b" / "SKILL.md").write_text("# B", encoding="utf-8")

            p1 = propose_learning("Fix A", "Issue A", "Root A", "Sol A", "skill-a", module="Orders", project_root=str(tmp_root))
            approve_learning(p1["id"], project_root=str(tmp_root))

            p2 = propose_learning("Fix B", "Issue B", "Root B", "Sol B", "skill-b", module="Orders", project_root=str(tmp_root))
            approve_learning(p2["id"], project_root=str(tmp_root))

            # Query with target_skill isolates correctly
            res_a = query_learnings(module_name="Orders", target_skill="skill-a", project_root=str(tmp_root))
            self.assertEqual(len(res_a), 1)
            self.assertEqual(res_a[0]["id"], p1["id"])

            res_b = query_learnings(module_name="Orders", target_skill="skill-b", project_root=str(tmp_root))
            self.assertEqual(len(res_b), 1)
            self.assertEqual(res_b[0]["id"], p2["id"])

# =========================================================================
    # Group 11: Enterprise Hardening V3 (Root Import, Exact Traceability & Atomic Recovery)
    # =========================================================================
    def test_export_to_excel_callable_from_root(self):
        from scripts.export_testcases import export_to_excel
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_xlsx = Path(tmp_dir) / "test_v3_export.xlsx"
            payload = {
                "testcases": [
                    {"id": "TC-01", "module": "Auth", "name": "Login", "severity": "Chặn", "automation_ready": "Yes", "requirement_ref": "REQ-1"}
                ],
                "gaps": [],
                "summary": {"module_name": "Auth"}
            }
            export_to_excel(payload, tmp_xlsx)
            self.assertTrue(tmp_xlsx.exists())
            self.assertGreater(tmp_xlsx.stat().st_size, 1000)

    def test_traceability_exact_matching_avoids_false_positives(self):
        from scripts.traceability_validator import validate_traceability
        payload = {
            "requirements": ["REQ-1", "REQ-10", "REQ-100", "REQ-123"],
            "testcases": [
                {"id": "TC-01", "name": "Only for REQ-1", "requirement_ref": "REQ-1"}
            ]
        }
        res = validate_traceability(payload)
        m = res["metrics"]
        self.assertEqual(m["covered_requirements_count"], 1, "Only REQ-1 should be covered")
        self.assertEqual(m["orphan_requirements_count"], 3, "REQ-10, REQ-100, REQ-123 must be orphans")
        self.assertEqual(m["coverage_percentage"], 25.0, "Coverage must be 25%, NOT 100% false positive!")

    def test_state_manager_atomic_and_corrupted_recovery(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            mgr = WorkflowStateManager(tmp_dir)
            mgr.init_state("ModuleA", {"repo": "app"})
            self.assertTrue(mgr.exists())

            mgr.transition("CONTEXT_DISCOVERY", "test transition")
            bak_file = mgr.state_file.with_name(f"{mgr.state_file.name}.bak")
            self.assertTrue(bak_file.exists(), "Backup snapshot must exist after save")

            state_file = mgr.state_file
            state_file.write_text("CORRUPTED INVALID JSON {", encoding="utf-8")

            loaded = mgr.load()
            self.assertEqual(loaded.get("module_name"), "ModuleA", "Must self-heal from backup snapshot")

    def test_fsm_closes_human_gate_2_backdoor(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            mgr = WorkflowStateManager(tmp_dir)
            mgr.init_state("ModuleA", {"repo": "app"})
            mgr.transition("GAP_ANALYSIS", "1")
            mgr.transition("RUNTIME_INVESTIGATION", "1.5")
            mgr.transition("TESTCASE_GENERATION", "2")
            mgr.transition("TESTCASE_REVIEW", "3")

            with self.assertRaises(ValueError) as ctx:
                mgr.transition("AUTOMATION_IMPLEMENTATION", "Attempting to bypass Gate 2")
            self.assertIn("FSM Transition Violation", str(ctx.exception))

            s_gate2 = mgr.transition("WAITING_FOR_APPROVED_TESTCASES", "Delivered Excel")
            self.assertEqual(s_gate2["current_state"], "WAITING_FOR_APPROVED_TESTCASES")

    def test_verify_images_markdown_table_preservation(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            screenshots_dir = tmp_root / "screenshots"
            screenshots_dir.mkdir(parents=True)
            (screenshots_dir / "img1.png").write_bytes(b"\x89PNGfake1")
            (screenshots_dir / "img2.png").write_bytes(b"\x89PNGfake2")

            report = tmp_root / "test-gaps.md"
            table_line = "| Bước | ![Img1](./screenshots/img1.png) | ![Img2](./screenshots/img2.png) |\n"
            report.write_text(table_line, encoding="utf-8")

            res = verify_and_fix_report_images(report, tmp_root, auto_fix_links=True)
            self.assertTrue(res["success"])
            self.assertEqual(len(res["found_images"]), 2)

            content = report.read_text(encoding="utf-8").strip()
            self.assertEqual(content.count("\n"), 0, "Table row must remain a single row with inline links!")
            self.assertIn("Mở ảnh gốc: screenshots/img1.png", content)
            self.assertIn("Mở ảnh gốc: screenshots/img2.png", content)

    # =========================================================================
    # V4 REMEDIATION TESTS
    # =========================================================================
    def test_v4_fsm_allows_generation_rollback_to_gap_analysis(self):
        """V4: FSM allows TESTCASE_GENERATION -> GAP_ANALYSIS for requirement uncertainty."""
        with tempfile.TemporaryDirectory() as td:
            mgr = WorkflowStateManager(workspace_root=td)
            mgr.init_state("AuthModule", {"repo": "test"})
            mgr.transition("CONTEXT_DISCOVERY")
            mgr.transition("GAP_ANALYSIS")
            mgr.transition("RUNTIME_INVESTIGATION")
            mgr.transition("TESTCASE_GENERATION")
            
            # Transition back to GAP_ANALYSIS
            s = mgr.transition("GAP_ANALYSIS", note="Severe requirement uncertainty discovered")
            self.assertEqual(s["current_state"], "GAP_ANALYSIS")

    def test_v4_state_manager_set_field_and_cli_metadata(self):
        """V4: StateManager supports set_field and --metadata in transition."""
        with tempfile.TemporaryDirectory() as td:
            mgr = WorkflowStateManager(workspace_root=td)
            mgr.init_state("AuthModule", {"repo": "test"})
            
            # Test set_field
            mgr.set_field("custom_info.author", "LeadQA")
            mgr.set_field("testcase_ids", ["TC-001", "TC-002"])
            
            s = mgr.load()
            self.assertEqual(s["custom_info"]["author"], "LeadQA")
            self.assertEqual(s["testcase_ids"], ["TC-001", "TC-002"])
            
            # Test transition with metadata
            mgr.transition("CONTEXT_DISCOVERY", metadata={"extra_flag": True})
            s2 = mgr.load()
            self.assertTrue(s2["extra_flag"])

    def test_v4_learn_manager_reject_action(self):
        """V4: learn_manager supports reject action marking proposal REJECTED."""
        from scripts.learn_manager import propose_learning, reject_learning, query_learnings
        with tempfile.TemporaryDirectory() as td:
            tmp_root = Path(td)
            (tmp_root / "plugin.json").write_text("{}", encoding="utf-8")
            (tmp_root / "scripts").mkdir(parents=True, exist_ok=True)
            (tmp_root / "scripts" / "learn_manager.py").write_text("# stub", encoding="utf-8")
            skills_dir = tmp_root / "skills" / "target-skill"
            skills_dir.mkdir(parents=True, exist_ok=True)
            (skills_dir / "SKILL.md").write_text("# Target Skill", encoding="utf-8")

            # Propose
            prop = propose_learning(
                title="Bad Idea",
                issue="Flaky test",
                root_cause="Timing",
                solution="Sleep 100s",
                target_skill="target-skill",
                project_root=str(tmp_root)
            )
            self.assertEqual(prop["status"], "PENDING_APPROVAL")

            # Reject
            rej = reject_learning(prop["id"], reason="Arbitrary sleep forbidden", project_root=str(tmp_root))
            self.assertEqual(rej["status"], "REJECTED")
            self.assertFalse(rej["active"])
            self.assertEqual(rej["reject_reason"], "Arbitrary sleep forbidden")

            # Query should not return rejected items
            results = query_learnings(target_skill="target-skill", project_root=str(tmp_root))
            self.assertEqual(len(results), 0)

    def test_v4_traceability_deduplication_o_n_hash_map(self):
        """V4: traceability_validator detects duplicates in O(N) single pass."""
        from scripts.traceability_validator import validate_traceability
        data = {
            "declared_requirements": ["REQ-1"],
            "testcases": [
                {
                    "id": "TC-001",
                    "name": "Verify Valid Login",
                    "steps": "1. Enter user\n2. Click login",
                    "expected_result": "Dashboard displayed",
                    "preconditions": "User exists",
                    "requirement_ref": "REQ-1"
                },
                {
                    "id": "TC-002",
                    "name": "Verify Valid Login",  # Duplicate name
                    "steps": "1. Fill form\n2. Submit",
                    "expected_result": "Dashboard displayed",
                    "preconditions": "User exists",
                    "requirement_ref": "REQ-1"
                },
                {
                    "id": "TC-003",
                    "name": "Another Login Check",
                    "steps": "1. Enter user\n2. Click login",  # Identical behavior to TC-001
                    "expected_result": "Dashboard displayed",
                    "preconditions": "User exists",
                    "requirement_ref": "REQ-1"
                }
            ]
        }
        report = validate_traceability(data)
        dups = report["duplicate_groups"]
        self.assertGreaterEqual(len(dups), 2)
        pairs = [d["pair"] for d in dups]
        self.assertIn(["TC-001", "TC-002"], pairs)
        self.assertIn(["TC-001", "TC-003"], pairs)

    def test_v4_read_approved_testcases_detects_duplicate_id(self):
        """V4: read_approved_testcases returns error if Excel contains duplicate IDs."""
        import openpyxl
        from scripts.read_approved_testcases import parse_approved_workbook
        with tempfile.TemporaryDirectory() as td:
            xlsx_path = Path(td) / "dup_testcases.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Test Cases"
            cols = ["Test Case ID", "Module", "Test Case Name", "Preconditions", "Test Data", "Test Steps", "Expected Result", "Severity", "Automation Ready"]
            ws.append(cols)
            ws.append(["TC-AUTH-001", "Auth", "Login with valid account", "None", "data", "1. Step", "Success", "Chặn", "Yes"])
            ws.append(["TC-AUTH-001", "Auth", "Duplicate Row with same ID", "None", "data", "1. Step", "Success", "Sai", "Yes"])
            wb.save(xlsx_path)

            res = parse_approved_workbook(xlsx_path)
            self.assertFalse(res["success"])
            self.assertIn("Duplicate Test Case ID 'TC-AUTH-001'", res["error"])

    def test_read_approved_testcases_ready_only_with_output_file(self):
        """Verify CLI contract: --ready-only -o writes ready-only payload to file and prints compact summary <= 10 lines."""
        import subprocess
        import openpyxl
        with tempfile.TemporaryDirectory() as td:
            xlsx_path = Path(td) / "test_workbook.xlsx"
            json_out = Path(td) / "approved-ready.json"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Test Cases"
            cols = ["Test Case ID", "Module", "Test Case Name", "Preconditions", "Test Data", "Test Steps", "Expected Result", "Severity", "Automation Ready"]
            ws.append(cols)
            ws.append(["TC-001", "Order", "Checkout valid", "None", "qty=1", "Click Pay", "Success 200", "Critical", "Yes"])
            ws.append(["TC-002", "Order", "Manual verification", "None", "manual", "Call hotline", "Manual verify", "Minor", "No"])
            ws.append(["TC-003", "Order", "Checkout with coupon", "None", "code=SALE", "Apply", "Discount 10%", "Major", "Có"])
            wb.save(xlsx_path)

            script = PROJECT_ROOT / "scripts" / "read_approved_testcases.py"
            # 1. Successful run with --ready-only -o
            cmd = [sys.executable, str(script), str(xlsx_path), "--ready-only", "-o", str(json_out)]
            res = subprocess.run(cmd, capture_output=True, text=True, check=False)
            self.assertEqual(res.returncode, 0, f"Command failed: {res.stderr}")

            # Check JSON file written
            self.assertTrue(json_out.exists(), "Output JSON file must exist")
            payload = json.loads(json_out.read_text(encoding="utf-8"))
            self.assertTrue(payload["success"])
            self.assertEqual(payload["total_ready"], 2)
            self.assertEqual(len(payload["ready_testcases"]), 2)
            tc_ids = [tc["id"] for tc in payload["ready_testcases"]]
            self.assertEqual(tc_ids, ["TC-001", "TC-003"])
            self.assertNotIn("skipped_testcases", payload, "Ready-only payload must not contain skipped_testcases")
            self.assertEqual(payload["ready_testcases"][0]["expected_result"], "Success 200")

            # Check stdout: compact summary <= 10 lines and NO raw JSON dump
            stdout_clean = res.stdout.strip()
            stdout_lines = [ln for ln in stdout_clean.splitlines() if ln.strip()]
            self.assertLessEqual(len(stdout_lines), 10, f"Stdout summary must be <= 10 lines, got {len(stdout_lines)}: {res.stdout}")
            self.assertNotIn('"ready_testcases":', res.stdout, "Stdout must not dump raw JSON when -o is supplied")
            self.assertIn("[SAVED]", res.stdout)
            self.assertIn("Total", res.stdout)

            # 2. Corrupted / non-existent workbook must return non-zero exit code
            bad_cmd = [sys.executable, str(script), str(Path(td) / "non_existent.xlsx"), "--ready-only", "-o", str(json_out)]
            bad_res = subprocess.run(bad_cmd, capture_output=True, text=True, check=False)
            self.assertNotEqual(bad_res.returncode, 0, "Bad workbook must yield non-zero exit code")

    def test_anti_false_alarm_rule_present_in_requirement_gap_skill(self):
        """V5: requirement-gap-analysis skill enforces anti-false-alarm and negative testing guards."""
        skill_file = PROJECT_ROOT / "skills" / "requirement-gap-analysis" / "SKILL.md"
        content = skill_file.read_text(encoding="utf-8")
        self.assertIn("Strict Falsification & Negative Testing Rule", content)
        self.assertTrue(re.search(r"anti-false-alarm protocol", content, re.IGNORECASE))
        self.assertTrue(re.search(r"verified security guards", content, re.IGNORECASE))

    def test_playwright_negative_testing_guideline_present(self):
        """V5: playwright-investigation skill distinguishes disabled buttons from defects."""
        pw_file = PROJECT_ROOT / "skills" / "playwright-investigation" / "SKILL.md"
        content = pw_file.read_text(encoding="utf-8")
        self.assertIn("Negative Testing & Security Guard Verification", content)
        self.assertIn("PASS - GUARD ACTIVE", content)

    def test_requirement_gaps_template_contains_verified_guards_section(self):
        """V5: requirement-gaps-template.md has separate tables for Verified Guards and True GAPs."""
        tpl_file = PROJECT_ROOT / "references" / "requirement-gaps-template.md"
        content = tpl_file.read_text(encoding="utf-8")
        self.assertIn("VERIFIED SECURITY GUARDS", content)
        self.assertIn("TRUE GAPs", content)

    def test_linter_detects_prohibited_sleep(self):
        """V6: lint_test_code flags arbitrary sleeps (waitForTimeout, sleep)."""
        from scripts.lint_test_code import lint_file
        with tempfile.NamedTemporaryFile(suffix='.spec.js', delete=False, mode='w', encoding='utf-8') as f:
            f.write("test('TC-01: Login', async ({ page }) => {\n    await page." + "waitForTimeout(3000);\n    expect(true).toBe(true);\n});")
            tmp_p = Path(f.name)
        try:
            violations = lint_file(tmp_p)
            self.assertTrue(any(v[1] == "ZERO_SLEEP_VIOLATION" for v in violations))
        finally:
            tmp_p.unlink(missing_ok=True)

    def test_linter_detects_hardcoded_secrets(self):
        """V6: lint_test_code flags hardcoded credentials."""
        from scripts.lint_test_code import lint_file
        with tempfile.NamedTemporaryFile(suffix='.spec.js', delete=False, mode='w', encoding='utf-8') as f:
            pwd_decl = "const " + "pass" + "word = 'RealSecretPassword99';"
            f.write(f"test('TC-02: Auth', async () => {{\n    {pwd_decl}\n    expect(password).toBeDefined();\n}});")
            tmp_p = Path(f.name)
        try:
            violations = lint_file(tmp_p)
            self.assertTrue(any(v[1] == "HARDCODED_SECRET_VIOLATION" for v in violations))
        finally:
            tmp_p.unlink(missing_ok=True)

    def test_linter_passes_clean_senior_dev_spec(self):
        """V6: lint_test_code approves specs adhering to Senior Dev standards."""
        from scripts.lint_test_code import lint_file
        with tempfile.NamedTemporaryFile(suffix='.spec.js', delete=False, mode='w', encoding='utf-8') as f:
            f.write("test('TC-AUTH-001: Clean Spec', async ({ page }) => {\n    const pass = process.env.TEST_PASSWORD;\n    await expect(page.locator('.user')).toBeVisible();\n});")
            tmp_p = Path(f.name)
        try:
            violations = lint_file(tmp_p)
            self.assertEqual(len(violations), 0)
        finally:
            tmp_p.unlink(missing_ok=True)

    def test_export_testcases_build_template_creates_valid_workbook(self):
        """V6: export_testcases.build_template creates template matching 13-column schema."""
        import openpyxl
        from scripts.export_testcases import build_template
        with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as f:
            tmp_p = Path(f.name)
        try:
            build_template(tmp_p)
            wb = openpyxl.load_workbook(tmp_p)
            self.assertEqual(wb.sheetnames, ['Test Cases', 'Requirement Gaps', 'Coverage Summary'])
            self.assertEqual(wb['Test Cases'].max_column, 13)
        finally:
            tmp_p.unlink(missing_ok=True)

    def test_generate_template_wrapper_delegation(self):
        """V6: export_testcases.build_template creates template workbook without error."""
        import openpyxl
        from scripts.export_testcases import build_template
        with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as f:
            tmp_p = Path(f.name)
        try:
            build_template(tmp_p)
            wb = openpyxl.load_workbook(tmp_p)
            self.assertEqual(wb.sheetnames, ['Test Cases', 'Requirement Gaps', 'Coverage Summary'])
        finally:
            tmp_p.unlink(missing_ok=True)

    def test_state_file_lock_stale_pid_recovery(self):
        """V7: StateFileLock automatically breaks lock and succeeds if PID is dead."""
        from scripts.state_manager import StateFileLock
        with tempfile.TemporaryDirectory() as tmp_dir:
            lock_path = Path(tmp_dir) / "test.lock"
            # Write a dead PID (e.g. 99999999)
            lock_path.write_text("99999999\n", encoding="ascii")
            # Should acquire lock without timing out
            with StateFileLock(lock_path, timeout=1.0) as lock:
                self.assertTrue(lock_path.exists())
                current_pid = lock_path.read_text(encoding="ascii").strip()
                self.assertEqual(current_pid, str(os.getpid()))

    def test_state_file_lock_stale_ttl_recovery(self):
        """V7: StateFileLock automatically breaks lock if mtime is older than stale_ttl."""
        from scripts.state_manager import StateFileLock
        import time
        with tempfile.TemporaryDirectory() as tmp_dir:
            lock_path = Path(tmp_dir) / "test.lock"
            # Write current PID but set mtime to 100 seconds ago
            lock_path.write_text(f"{os.getpid()}\n", encoding="ascii")
            old_time = time.time() - 100
            os.utime(lock_path, (old_time, old_time))
            # With stale_ttl=10.0, should consider it stale and acquire
            with StateFileLock(lock_path, timeout=1.0, stale_ttl=10.0) as lock:
                self.assertTrue(lock_path.exists())

    def test_linter_detects_floating_promise(self):
        """V7: lint_test_code flags async assertion missing await (C5)."""
        from scripts.lint_test_code import lint_file
        with tempfile.NamedTemporaryFile(suffix='.spec.js', delete=False, mode='w', encoding='utf-8') as f:
            f.write("test('TC-ORDER-001: Checkout', async ({ page }) => {\n    expect(page.locator('.toast')).toBeVisible();\n});")
            tmp_p = Path(f.name)
        try:
            violations = lint_file(tmp_p)
            self.assertTrue(any(v[1] == "FLOATING_PROMISE_VIOLATION" for v in violations))
        finally:
            tmp_p.unlink(missing_ok=True)

    def test_linter_detects_broken_selector_syntax(self):
        """V7: lint_test_code flags broken attribute selector missing brackets (C3)."""
        from scripts.lint_test_code import lint_file
        with tempfile.NamedTemporaryFile(suffix='.spec.js', delete=False, mode='w', encoding='utf-8') as f:
            f.write("test('TC-DASH-002: Progress', async ({ page }) => {\n    await page.waitForSelector('role=" + "\"progressbar\"');\n    await expect(page.locator('.done')).toBeVisible();\n});")
            tmp_p = Path(f.name)
        try:
            violations = lint_file(tmp_p)
            self.assertTrue(any(v[1] == "SELECTOR_SYNTAX_VIOLATION" for v in violations))
        finally:
            tmp_p.unlink(missing_ok=True)

    def test_linter_detects_static_worker_collision(self):
        """V7: lint_test_code flags static worker identifier causing race conditions (C2)."""
        from scripts.lint_test_code import lint_file
        with tempfile.NamedTemporaryFile(suffix='.spec.js', delete=False, mode='w', encoding='utf-8') as f:
            fld = "worker" + "Code"
            f.write(f"test('TC-USER-003: Create Profile', async ({{ page }}) => {{\n    const payload = {{ {fld}: 'STATIC_WORKER_01' }};\n    await expect(page.locator('.res')).toBeVisible();\n}});")
            tmp_p = Path(f.name)
        try:
            violations = lint_file(tmp_p)
            self.assertTrue(any(v[1] == "COLLISION_DATA_VIOLATION" for v in violations))
        finally:
            tmp_p.unlink(missing_ok=True)

    def test_requirement_gap_skill_and_template_dual_impact(self):
        """V8: requirement-gap-analysis skill and template mandate UX impact and future risk prediction."""
        skill_file = PROJECT_ROOT / "skills" / "requirement-gap-analysis" / "SKILL.md"
        skill_content = skill_file.read_text(encoding="utf-8")
        self.assertIn("Mandatory Dual-Dimension Impact Assessment", skill_content)
        self.assertIn("UX Impact", skill_content)
        self.assertIn("Future Technical Risk", skill_content)

        template_file = PROJECT_ROOT / "references" / "requirement-gaps-template.md"
        tpl_content = template_file.read_text(encoding="utf-8")
        self.assertIn("UX Impact", tpl_content)
        self.assertIn("Future Technical Risk", tpl_content)

    def test_export_testcases_gaps_sheet_has_dual_impact_columns(self):
        """V8: export_testcases creates 8-column Requirement Gaps sheet with UX impact and future risk (without BA question)."""
        import openpyxl
        from scripts.export_testcases import export_to_excel
        sample_data = {
            "testcases": [],
            "gaps": [
                {
                    "id": "GAP-01",
                    "related_flow": "Order Flow",
                    "current_evidence": "order.service.ts:15",
                    "uncertainty": "Timeout handling missing",
                    "ux_impact": "User gets stuck on spinner with no feedback",
                    "future_risk": "Orphaned pending payments in DB",
                    "question": "What is the timeout threshold?",
                    "suggested_options": "A) 10s B) 30s",
                    "status": "Pending"
                }
            ]
        }
        with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as f:
            tmp_p = Path(f.name)
        try:
            export_to_excel(sample_data, tmp_p)
            wb = openpyxl.load_workbook(tmp_p)
            ws_gaps = wb["Requirement Gaps"]
            self.assertEqual(ws_gaps.max_column, 8)
            headers = [cell.value for cell in ws_gaps[1]]
            self.assertIn("UX Impact", headers)
            self.assertIn("Future Technical Risk", headers)
            self.assertNotIn("Question for BA/PO", headers)
            # Verify data row
            row2 = [cell.value for cell in ws_gaps[2]]
            self.assertEqual(row2[4], "User gets stuck on spinner with no feedback")
            self.assertEqual(row2[5], "Orphaned pending payments in DB")
            self.assertEqual(row2[6], "A) 10s B) 30s")
            self.assertEqual(row2[7], "Pending")
        finally:
            tmp_p.unlink(missing_ok=True)

    def test_devtools_diagnostics_and_operational_flowchart_rules(self):
        """Verify DevTools diagnostics harvesting protocol and Mermaid flowchart requirements."""
        playwright_skill = PROJECT_ROOT / "skills" / "playwright-investigation" / "SKILL.md"
        pw_content = playwright_skill.read_text(encoding="utf-8")
        self.assertIn("Mandatory DevTools Diagnostics Protocol", pw_content)
        self.assertIn("browser_console_messages", pw_content)
        self.assertIn("browser_network_requests", pw_content)
        self.assertIn("Anti-Loading-Screen", pw_content)
        self.assertIn("evidence/", pw_content)
        self.assertIn("<module-name>-gaps.md", pw_content)
        self.assertNotIn("tests/repro/", pw_content)

        gaps_template = PROJECT_ROOT / "references" / "requirement-gaps-template.md"
        tpl_content = gaps_template.read_text(encoding="utf-8")
        self.assertIn("DevTools Diagnostics (Console & Network Logs)", tpl_content)
        self.assertIn("browser_console_messages", tpl_content)
        self.assertIn("browser_network_requests", tpl_content)
        self.assertIn("Annotated Visual Evidence & Runtime Proof", tpl_content)
        self.assertIn("evidence/gap-001-step1-input.png", tpl_content)
        self.assertNotIn("tests/repro/", tpl_content)

        codegraph_skill = PROJECT_ROOT / "skills" / "codegraph-context-discovery" / "SKILL.md"
        cg_content = codegraph_skill.read_text(encoding="utf-8")
        self.assertIn("Mandatory Operational Business & Technical Flowchart Specification (Mermaid)", cg_content)
        self.assertIn("flowchart TD", cg_content)

    def test_gap_reproduction_script_standard(self):
        """Verify Step 3 gap verification embeds 2-3 annotated screenshots in <module>-gaps.md without Step 3 repro specs."""
        # 1. Primary owner: skills/gap-reproduction/SKILL.md
        gap_repro_skill = PROJECT_ROOT / "skills" / "gap-reproduction" / "SKILL.md"
        self.assertTrue(gap_repro_skill.exists(), "skills/gap-reproduction/SKILL.md must exist")
        repro_content = gap_repro_skill.read_text(encoding="utf-8")
        self.assertIn("evidence/", repro_content)
        self.assertIn("playwright-annotate-helper.js", repro_content)
        self.assertIn("<module>-gaps.md", repro_content)
        self.assertNotIn("tests/repro/", repro_content)
        self.assertNotIn("npx playwright test tests/repro/", repro_content)

        # 2. Handover contract in requirement-gap-analysis
        req_gap_skill = PROJECT_ROOT / "skills" / "requirement-gap-analysis" / "SKILL.md"
        content = req_gap_skill.read_text(encoding="utf-8")
        self.assertIn("evidence/", content)
        self.assertIn("<module>-gaps.md", content)
        self.assertIn("gap-reproduction", content)
        self.assertNotIn("tests/repro/", content)

    def test_system_architecture_flows_protocol(self):
        """Verify Step 0 system-architecture-flows protocol and template."""
        sys_flow_template = PROJECT_ROOT / "references" / "system-architecture-flows-template.md"
        self.assertTrue(sys_flow_template.exists())
        template_text = sys_flow_template.read_text(encoding="utf-8")
        self.assertIn("High-Level System Landscape", template_text)
        self.assertIn("Cross-System & Inter-Module Interaction Flows", template_text)
        self.assertIn("flowchart TD", template_text)

        intake_skill = PROJECT_ROOT / "skills" / "module-intake" / "SKILL.md"
        intake_text = intake_skill.read_text(encoding="utf-8")
        self.assertIn("system-architecture-flows.md", intake_text)
        self.assertIn("CACHE HIT", intake_text)
        self.assertIn("CACHE MISS", intake_text)
        self.assertIn("invoke_subagent", intake_text)
        self.assertIn("manage_subagents", intake_text)
        self.assertIn("Temporary File Cleanup", intake_text)

        gap_skill = PROJECT_ROOT / "skills" / "requirement-gap-analysis" / "SKILL.md"
        gap_text = gap_skill.read_text(encoding="utf-8")
        self.assertIn("system-architecture-flows.md", gap_text)
        self.assertTrue("Cross-System" in gap_text and "Architectural" in gap_text)

    def test_industry_benchmark_flows_protocol(self):
        """Verify Step 0 external industry benchmark research & synthesis protocol."""
        benchmark_template = PROJECT_ROOT / "references" / "industry-benchmark-flows-template.md"
        self.assertTrue(benchmark_template.exists(), "industry-benchmark-flows-template.md must exist")
        tmpl_text = benchmark_template.read_text(encoding="utf-8")
        self.assertIn("Top Industry Reference Implementations", tmpl_text)
        self.assertIn("Universal Industry Edge Cases", tmpl_text)
        self.assertIn("Standard Industry Operational Flowchart", tmpl_text)
        self.assertIn("flowchart TD", tmpl_text)

        intake_skill = PROJECT_ROOT / "skills" / "module-intake" / "SKILL.md"
        intake_text = intake_skill.read_text(encoding="utf-8")
        self.assertIn("industry-benchmark-flows.md", intake_text)
        self.assertIn("Industry Benchmark Scout", intake_text)
        self.assertIn("CACHE HIT", intake_text)
        self.assertIn("CACHE MISS", intake_text)
        self.assertIn("invoke_subagent", intake_text)
        self.assertIn("manage_subagents", intake_text)

        gap_skill = PROJECT_ROOT / "skills" / "requirement-gap-analysis" / "SKILL.md"
        gap_text = gap_skill.read_text(encoding="utf-8")
        self.assertIn("industry-benchmark-flows.md", gap_text)
        self.assertIn("Industry Benchmark Discrepancy & Domain Blindspot", gap_text)
        self.assertTrue(re.search(r"điểm bất cập", gap_text, re.IGNORECASE))
        self.assertTrue(re.search(r"điểm mù", gap_text, re.IGNORECASE))

        gap_template = PROJECT_ROOT / "references" / "requirement-gaps-template.md"
        gap_tmpl_text = gap_template.read_text(encoding="utf-8")
        self.assertIn("Industry Benchmark Discrepancy & Domain Blindspot", gap_tmpl_text)
        self.assertIn("SIDE-BY-SIDE BENCHMARK & USER FRICTION AUDIT", gap_tmpl_text)
        self.assertIn("User Friction & Frustration Point", tmpl_text)

    # =========================================================================
    # Phase 2 Gate Regression Tests: Unified FSM, Ceilings, Fallbacks
    # =========================================================================
    def test_fsm_single_valid_state_list(self):
        """Verify canonical 14 FSM states are consistent across schema, state_manager, and orchestrator."""
        from scripts.state_manager import VALID_STATES
        canonical_14 = [
            "INITIALIZED",
            "CONTEXT_DISCOVERY",
            "DISCOVERY_INCOMPLETE",
            "GAP_ANALYSIS",
            "WAITING_FOR_REQUIREMENT_CLARIFICATION",
            "RUNTIME_INVESTIGATION",
            "API_INVESTIGATION",
            "TESTCASE_GENERATION",
            "TESTCASE_REVIEW",
            "WAITING_FOR_APPROVED_TESTCASES",
            "AUTOMATION_IMPLEMENTATION",
            "AUTOMATION_EXECUTION",
            "COMPLETED",
            "BLOCKED"
        ]
        self.assertEqual(VALID_STATES, canonical_14, "VALID_STATES in state_manager must match canonical 14 states")

        schema_file = PROJECT_ROOT / "references" / "workflow-state-schema.json"
        self.assertTrue(schema_file.exists(), "workflow-state-schema.json must exist")
        schema = json.loads(schema_file.read_text(encoding="utf-8"))
        schema_states = schema["properties"]["current_state"]["enum"]
        self.assertEqual(schema_states, canonical_14, "Schema current_state enum must match canonical 14 states")

        orch_file = PROJECT_ROOT / "skills" / "workflow-orchestrator" / "SKILL.md"
        orch_text = orch_file.read_text(encoding="utf-8")
        for state in canonical_14:
            self.assertIn(state, orch_text, f"State '{state}' must be documented in workflow-orchestrator state machine")

    def test_fsm_no_invalid_step_skipping(self):
        """Verify WorkflowStateManager strictly forbids invalid step skipping and protects gates."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            mgr = WorkflowStateManager(str(tmppath))
            mgr.init_state("CheckoutModule", {"root": str(tmppath)})
            self.assertEqual(mgr.get_field("current_state"), "INITIALIZED")

            # Illegal transitions from INITIALIZED
            with self.assertRaises(ValueError):
                mgr.transition("TESTCASE_GENERATION", "Skipping to testcase generation is illegal")
            with self.assertRaises(ValueError):
                mgr.transition("AUTOMATION_IMPLEMENTATION", "Skipping to automation is illegal")
            with self.assertRaises(ValueError):
                mgr.transition("COMPLETED", "Skipping to completed is illegal")

            # Valid transition to CONTEXT_DISCOVERY
            mgr.transition("CONTEXT_DISCOVERY", "Begin context discovery")
            self.assertEqual(mgr.get_field("current_state"), "CONTEXT_DISCOVERY")

            # Illegal leap from CONTEXT_DISCOVERY to AUTOMATION_EXECUTION
            with self.assertRaises(ValueError):
                mgr.transition("AUTOMATION_EXECUTION", "Illegal leap")

            # Valid progression to GAP_ANALYSIS
            mgr.transition("GAP_ANALYSIS", "Discovered context, analyze gaps")
            self.assertEqual(mgr.get_field("current_state"), "GAP_ANALYSIS")

            # Illegal bypass from GAP_ANALYSIS to COMPLETED
            with self.assertRaises(ValueError):
                mgr.transition("COMPLETED", "Illegal bypass")

            # Dual-track: RUNTIME_INVESTIGATION
            mgr.transition("RUNTIME_INVESTIGATION", "Investigate UI")
            mgr.transition("TESTCASE_GENERATION", "Design test cases")
            mgr.transition("TESTCASE_REVIEW", "Review and export test cases")
            mgr.transition("WAITING_FOR_APPROVED_TESTCASES", "Core human approval gate")

            # Illegal bypass: cannot transition to AUTOMATION_IMPLEMENTATION without approved workbook & token
            with self.assertRaises(ValueError):
                mgr.transition("AUTOMATION_IMPLEMENTATION", "Attempting automation without approved workbook")

            # User satisfaction exit to COMPLETED from human gate is valid
            mgr.transition("COMPLETED", "User approved manual test suite")
            self.assertEqual(mgr.get_field("current_state"), "COMPLETED")

    def test_pseudo_tools_capability_fallback(self):
        """Verify pseudo-tool instructions specify Branch A (multi-agent) and Branch B (sequential fallback)."""
        intake_file = PROJECT_ROOT / "skills" / "module-intake" / "SKILL.md"
        intake_text = intake_file.read_text(encoding="utf-8")
        self.assertIn("Branch A: Multi-Agent Environment", intake_text)
        self.assertIn("Branch B: Single-Agent Environment", intake_text)
        self.assertIn("Universal Artifact Guarantee", intake_text)
        self.assertIn("industry-benchmark-flows.md", intake_text)

        api_file = PROJECT_ROOT / "skills" / "api-investigation" / "SKILL.md"
        api_text = api_file.read_text(encoding="utf-8")
        self.assertIn("Branch A: Dedicated Subagent Delegation", api_text)
        self.assertIn("Branch B: Sequential Main Thread Execution", api_text)
        self.assertIn("Universal Evidence Guarantee", api_text)
        self.assertIn("scratch/api-response-<id>.json", api_text)
        self.assertIn("<module>-gaps.md", api_text)
        self.assertNotIn("tests/repro/", api_text)

        agent_file = PROJECT_ROOT / "agents" / "api-investigator.md"
        agent_text = agent_file.read_text(encoding="utf-8")
        self.assertIn("Execution Modes & Portability", agent_text)
        self.assertIn("Multi-Agent Environments", agent_text)
        self.assertIn("Single-Agent Environments", agent_text)

    def test_unified_discovery_incomplete_terminology(self):
        """Verify CodeGraph policy uses DISCOVERY_INCOMPLETE without contradictory 'NO Node Limits'."""
        agents_file = PROJECT_ROOT / "AGENTS.md"
        agents_text = agents_file.read_text(encoding="utf-8")
        self.assertIn("DISCOVERY_INCOMPLETE", agents_text)
        self.assertNotIn("NO Node Limits", agents_text)
        self.assertNotIn("no node limits", agents_text.lower())

        orch_file = PROJECT_ROOT / "skills" / "workflow-orchestrator" / "SKILL.md"
        orch_text = orch_file.read_text(encoding="utf-8")
        self.assertIn("DISCOVERY_INCOMPLETE", orch_text)
        self.assertNotIn("no node limits", orch_text.lower())

        cg_skill = PROJECT_ROOT / "skills" / "codegraph-context-discovery" / "SKILL.md"
        cg_text = cg_skill.read_text(encoding="utf-8")
        self.assertIn("DISCOVERY_INCOMPLETE", cg_text)
        self.assertIn("max_depth", cg_text)
        self.assertIn("max_nodes", cg_text)
        self.assertNotIn("no node limits", cg_text.lower())

        cg_script = PROJECT_ROOT / "scripts" / "codegraph_discovery.py"
        cg_script_text = cg_script.read_text(encoding="utf-8")
        self.assertIn("DISCOVERY_INCOMPLETE", cg_script_text)

    # =========================================================================
    # Phase 3 Gate Regression Tests: Lean Modes, Safety Gate, Guard Retention, Benchmark Triaging
    # =========================================================================
    def test_quick_mode_skips_unnecessary_excel(self):
        """Verify quick mode enables lean hotfix/bug repro without mandating 3-sheet Excel."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            mgr = WorkflowStateManager(str(tmppath))
            state = mgr.init_state("HotfixAuthBug", {"root": str(tmppath)}, execution_mode="quick")
            self.assertEqual(state.get("execution_mode"), "quick")
            self.assertEqual(mgr.get_field("current_state"), "INITIALIZED")

            # Quick mode allows direct transition to RUNTIME_INVESTIGATION
            mgr.transition("RUNTIME_INVESTIGATION", "Direct UI reproduction of reported hotfix")
            self.assertEqual(mgr.get_field("current_state"), "RUNTIME_INVESTIGATION")

            # Quick mode allows direct completion without generating 3-sheet Excel or passing through Gate 5
            mgr.transition("COMPLETED", "Bug verified and reproduction proof reported")
            self.assertEqual(mgr.get_field("current_state"), "COMPLETED")
            self.assertIsNone(mgr.get_field("artifacts.excel_testcases"), "Quick mode must not mandate excel testcase artifact")

        # Verify orchestrator skill documents quick mode
        orch_file = PROJECT_ROOT / "skills" / "workflow-orchestrator" / "SKILL.md"
        orch_text = orch_file.read_text(encoding="utf-8")
        self.assertIn("quick", orch_text)
        self.assertIn("standard", orch_text)
        self.assertIn("critical", orch_text)
        self.assertIn("No 3-sheet Excel export, no external benchmark research", orch_text)

    def test_production_safety_gate_blocks_unauthorized_mutation(self):
        """Verify production safety gate blocks state mutations and concurrency on live targets."""
        # Environment classification tests
        self.assertEqual(classify_environment("http://localhost:3000")["tier"], "local")
        self.assertTrue(classify_environment("http://localhost:3000")["allowlist_verified"])
        self.assertEqual(classify_environment("https://dev.company.test")["tier"], "test")
        self.assertTrue(classify_environment("https://dev.company.test")["allowlist_verified"])
        self.assertEqual(classify_environment("https://staging.myapp.io")["tier"], "staging")
        self.assertTrue(classify_environment("https://staging.myapp.io")["allowlist_verified"])
        self.assertEqual(classify_environment("https://production.app.com")["tier"], "production")
        self.assertFalse(classify_environment("https://production.app.com")["allowlist_verified"])

        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            mgr = WorkflowStateManager(str(tmppath))
            # Test on staging
            mgr.init_state("Checkout", {"root": str(tmppath)}, base_url="https://staging.app.io")
            allowed, msg = mgr.check_mutation_allowed()
            self.assertTrue(allowed, "Mutations must be allowed on allowlisted staging")

            # Test on production
            mgr.init_state("CheckoutProd", {"root": str(tmppath)}, base_url="https://app.com")
            allowed, msg = mgr.check_mutation_allowed()
            self.assertFalse(allowed, "Mutations must be blocked on unverified production target")
            self.assertIn("Production Safety Gate", msg)

        # Static linter tests on production safety violations
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            # Test script with unmasked token logging
            bad_log_script = tmppath / "bad_log.spec.ts"
            bad_log_script.write_text(
                "import { test } from '@playwright/test';\n"
                "test('TC-SEC-001: test', async ({ request }) => {\n"
                "  console." + "log(process.env.TEST_TOKEN);\n"
                "  await expect(request).toBeDefined();\n"
                "});\n",
                encoding="utf-8"
            )
            violations = lint_file(bad_log_script)
            rule_names = [v[1] for v in violations]
            self.assertIn("UNMASKED_CREDENTIAL_LOG_VIOLATION", rule_names)

            # Test script with excessive concurrency burst
            bad_concurrency_script = tmppath / "bad_concurrency.spec.ts"
            bad_concurrency_script.write_text(
                "import { test } from '@playwright/test';\n"
                "test('TC-PERF-001: test', async ({ request }) => {\n"
                "  const reqs = Array(2" + "0).fill(0).map(() => request.get('/api'));\n"
                "  await Promise.all(reqs);\n"
                "});\n",
                encoding="utf-8"
            )
            violations_conc = lint_file(bad_concurrency_script)
            rule_names_conc = [v[1] for v in violations_conc]
            self.assertIn("EXCESSIVE_CONCURRENCY_VIOLATION", rule_names_conc)

    def test_classify_environment_hostname_isolation_contract(self):
        """Task 1: Verify environment classification relies exclusively on parsed hostname."""
        # Must be local
        for u in ["http://localhost:3000", "http://127.0.0.1:5173", "http://[::1]:8080"]:
            res = classify_environment(u)
            self.assertEqual(res["tier"], "local", f"Failed for {u}")
            self.assertTrue(res["allowlist_verified"], f"Failed for {u}")

        # Must be test/staging only when hostname label or allowlist confirms
        for u in ["https://test.company.internal", "https://qa.company.internal"]:
            res = classify_environment(u)
            self.assertEqual(res["tier"], "test", f"Failed for {u}")
            self.assertTrue(res["allowlist_verified"], f"Failed for {u}")

        res_staging = classify_environment("https://staging.company.internal")
        self.assertEqual(res_staging["tier"], "staging")
        self.assertTrue(res_staging["allowlist_verified"])

        # Must be production/unverified - never tricked by path, query, user-info, or substring
        tricky_prod_urls = [
            "https://shop.company.com/test/checkout",
            "https://shop.company.com/?environment=staging",
            "https://dev.example.com@shop.company.com/orders",
            "https://shop.company.com/?redirect=localhost",
            "https://contest.company.com",
            "https://latest.company.com",
            "https://dev-vault.company.com",
            "https://dev-db.company.com",
        ]
        for u in tricky_prod_urls:
            res = classify_environment(u)
            self.assertIn(res["tier"], ["production", "unverified"], f"Security vulnerability: {u} classified as {res['tier']}")
            self.assertFalse(res["allowlist_verified"], f"Security vulnerability: {u} marked allowlist_verified")

        # Explicit allowlist overrides sensitive default block
        res_explicit = classify_environment("https://dev-vault.company.com", allowlist=["dev-vault.company.com"])
        self.assertEqual(res_explicit["tier"], "test")
        self.assertTrue(res_explicit["allowlist_verified"])

        # Invalid URLs or missing scheme must fail-safe
        invalid_urls = ["not-a-url", "://broken", "", None, 12345]
        for u in invalid_urls:
            res = classify_environment(u)
            self.assertIn(res["tier"], ["production", "unverified", "unknown"], f"Failed fail-safe for {u}")
            self.assertFalse(res["allowlist_verified"], f"Failed fail-safe for {u}")

    def test_valuable_guard_retention_policy(self):
        """Verify guard registration in state and Step 3 rollback to Verified Security Guards in <module>-gaps.md."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            mgr = WorkflowStateManager(str(tmppath))
            mgr.init_state("AuthModule", {"root": str(tmppath)})
            mgr.register_guard("GUARD-API-001", "Unauthorized payload rejected with 400", "tests/guards/auth-guard-001.spec.ts")
            state = mgr.load()
            self.assertIn("guards", state)
            self.assertEqual(len(state["guards"]), 1)
            self.assertEqual(state["guards"][0]["id"], "GUARD-API-001")
            self.assertEqual(state["guards"][0]["spec_path"], "tests/guards/auth-guard-001.spec.ts")

        # Verify Step 3 skills roll back proven defenses into Verified Security Guards in <module>-gaps.md
        api_skill = PROJECT_ROOT / "skills" / "api-investigation" / "SKILL.md"
        api_text = api_skill.read_text(encoding="utf-8")
        self.assertIn("GUARD-API-", api_text)
        self.assertIn("Verified Security Guards", api_text)
        self.assertIn("False Alarm Rollback", api_text)

        pw_skill = PROJECT_ROOT / "skills" / "playwright-investigation" / "SKILL.md"
        pw_text = pw_skill.read_text(encoding="utf-8")
        self.assertIn("GUARD-xxx", pw_text)
        self.assertIn("Verified Security Guards", pw_text)
        self.assertIn("Guard Rollback", pw_text)

        repro_skill = PROJECT_ROOT / "skills" / "gap-reproduction" / "SKILL.md"
        repro_text = repro_skill.read_text(encoding="utf-8")
        self.assertIn("GUARD-xxx", repro_text)
        self.assertIn("Verified Security Guards", repro_text)
        self.assertIn("Anti-False-Alarm", repro_text)

    def test_benchmark_difference_requires_empirical_grounds_to_become_bug(self):
        """Verify benchmark discrepancies cannot automatically become bugs without empirical grounds."""
        gap_skill = PROJECT_ROOT / "skills" / "requirement-gap-analysis" / "SKILL.md"
        gap_text = gap_skill.read_text(encoding="utf-8")
        self.assertIn("Improvement Opportunity", gap_text)
        self.assertIn("BA Clarification Request", gap_text)
        self.assertIn("Residual Architectural Risk", gap_text)
        self.assertIn("Explicit Business Rule Violation", gap_text)
        self.assertIn("Written Specification Contradiction", gap_text)
        self.assertIn("Internal Code Logic Contradiction", gap_text)
        self.assertIn("Empirical Runtime Failure", gap_text)

        orch_skill = PROJECT_ROOT / "skills" / "workflow-orchestrator" / "SKILL.md"
        orch_text = orch_skill.read_text(encoding="utf-8")
        self.assertIn("Industry Benchmark Triaging (Advisory vs. Defect)", orch_text)
        self.assertIn("Improvement Opportunity", orch_text)
        self.assertIn("Defect Promotion Rule", orch_text)

        template_file = PROJECT_ROOT / "references" / "requirement-gaps-template.md"
        template_text = template_file.read_text(encoding="utf-8")
        self.assertIn("External benchmark differences without empirical grounds are triaged as Advisory", template_text)

    def test_hybrid_ui_investigation_architecture_standardized(self):
        """Verify Hybrid Architecture (Playwright CLI Primary + MCP Fallback) is codified across skills."""
        pw_skill = PROJECT_ROOT / "skills" / "playwright-investigation" / "SKILL.md"
        pw_text = pw_skill.read_text(encoding="utf-8")
        self.assertIn("Primary Engine (White-Box / Grey-Box): Playwright CLI Execution", pw_text)
        self.assertIn("Secondary / Fallback Engine (Black-Box / Obfuscated DOM): Playwright MCP Interactive Tools", pw_text)

        orch_skill = PROJECT_ROOT / "skills" / "workflow-orchestrator" / "SKILL.md"
        orch_text = orch_skill.read_text(encoding="utf-8")
        self.assertIn("Hybrid UI Investigation Architecture", orch_text)
        self.assertIn("Primary Engine (White-Box / Grey-Box): Playwright CLI Execution", orch_text)

        agents_file = PROJECT_ROOT / "AGENTS.md"
        agents_text = agents_file.read_text(encoding="utf-8")
        self.assertIn("Playwright Hybrid (CLI Primary + MCP Fallback)", agents_text)

        gap_repro_skill = PROJECT_ROOT / "skills" / "gap-reproduction" / "SKILL.md"
        gap_repro_text = gap_repro_skill.read_text(encoding="utf-8")
        self.assertIn("Hybrid Architecture", gap_repro_text)

    # =========================================================================
    # Test: Task 3 - Atomic Resumption Card & Single Source of Truth Mapping
    # =========================================================================
    def test_state_to_skill_map_single_source_of_truth_and_canonical(self):
        """Verify STATE_TO_SKILL_MAP covers all 14 canonical states and maps to canonical skills."""
        self.assertEqual(len(VALID_STATES), 14)
        for st in VALID_STATES:
            self.assertIn(st, STATE_TO_SKILL_MAP, f"State {st} missing from STATE_TO_SKILL_MAP")
            mapping = STATE_TO_SKILL_MAP[st]
            self.assertIn("skill", mapping)
            self.assertIn("action", mapping)
            self.assertTrue(len(mapping["skill"]) > 0)
            self.assertTrue(len(mapping["action"]) > 0)
            skill_dir = PROJECT_ROOT / "skills" / mapping["skill"]
            self.assertTrue(skill_dir.exists(), f"Skill directory {skill_dir} must exist")

    def test_resumption_card_format_and_contract(self):
        """Verify Atomic Resumption Card produces exact 7 lines and does not dump raw state/history/tokens."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            mgr = WorkflowStateManager(tmp_dir, module_name="checkout")
            mgr.init_state("checkout", {"root": tmp_dir}, execution_mode="standard")
            mgr.transition("CONTEXT_DISCOVERY", "Discovered context")
            mgr.transition("GAP_ANALYSIS", "Gaps found")
            mgr.transition("RUNTIME_INVESTIGATION", "Investigating live UI")

            card = mgr.generate_resumption_card()
            lines = card.strip().split("\n")
            self.assertEqual(len(lines), 7)
            self.assertEqual(lines[0], "VALID: yes")
            self.assertEqual(lines[1], "MODULE: checkout")
            self.assertEqual(lines[2], "MODE: standard")
            self.assertEqual(lines[3], "STATE: RUNTIME_INVESTIGATION")
            self.assertEqual(lines[4], "NEXT_SKILL: playwright-investigation")
            self.assertEqual(lines[5], "NEXT_ACTION: verify pending runtime gaps")
            self.assertEqual(lines[6], "BLOCKER: none")

            # Check that raw state JSON, tokens, credentials, or history are NOT leaked
            self.assertNotIn("{", card)
            self.assertNotIn("}", card)
            self.assertNotIn("Bearer", card)
            self.assertNotIn("history", card.lower())

    def test_resumption_card_handles_unknown_state(self):
        """Verify unknown or unmapped states safely fall back to NEXT_SKILL: unknown and VALID: no."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            mgr = WorkflowStateManager(tmp_dir, module_name="unknown-test")
            state_file = Path(tmp_dir) / ".qa-state-unknown-test.json"
            state_data = {
                "module_name": "unknown-test",
                "current_state": "NON_EXISTENT_STATE",
                "execution_mode": "standard"
            }
            state_file.write_text(json.dumps(state_data), encoding="utf-8")

            card = mgr.generate_resumption_card()
            lines = card.strip().split("\n")
            self.assertEqual(len(lines), 7)
            self.assertEqual(lines[0], "VALID: no")
            self.assertEqual(lines[1], "MODULE: unknown-test")
            self.assertEqual(lines[3], "STATE: NON_EXISTENT_STATE")
            self.assertEqual(lines[4], "NEXT_SKILL: unknown")
            self.assertEqual(lines[5], "NEXT_ACTION: unknown")
            self.assertIn("Unknown or invalid state", lines[6])

    def test_state_manager_validate_cli_behavior(self):
        """Verify python scripts/state_manager.py validate prints 7 lines and exits non-zero on failure."""
        import subprocess
        with tempfile.TemporaryDirectory() as tmp_dir:
            # 1. Test uninitialized state -> exits non-zero
            res_no_state = subprocess.run(
                [sys.executable, str(PROJECT_ROOT / "scripts" / "state_manager.py"), "validate", "--module", "testmod"],
                cwd=tmp_dir,
                capture_output=True,
                text=True
            )
            self.assertNotEqual(res_no_state.returncode, 0)
            self.assertIn("VALID: no", res_no_state.stdout)
            self.assertIn("BLOCKER:", res_no_state.stdout)
            self.assertEqual(len(res_no_state.stdout.strip().split("\n")), 7)

            # 2. Test valid state -> exits 0 with 7-line card
            mgr = WorkflowStateManager(tmp_dir, module_name="testmod")
            mgr.init_state("testmod", {"root": tmp_dir}, execution_mode="standard")
            res_valid = subprocess.run(
                [sys.executable, str(PROJECT_ROOT / "scripts" / "state_manager.py"), "validate", "--module", "testmod"],
                cwd=tmp_dir,
                capture_output=True,
                text=True
            )
            self.assertEqual(res_valid.returncode, 0)
            lines = res_valid.stdout.strip().split("\n")
            self.assertEqual(len(lines), 7)
            self.assertEqual(lines[0], "VALID: yes")
            self.assertEqual(lines[1], "MODULE: testmod")
            self.assertEqual(lines[2], "MODE: standard")
            self.assertEqual(lines[3], "STATE: INITIALIZED")
            self.assertEqual(lines[4], "NEXT_SKILL: codegraph-context-discovery")
            self.assertEqual(lines[5], "NEXT_ACTION: discover codebase context and call tree")
            self.assertEqual(lines[6], "BLOCKER: none")

    def test_human_gate2_sha256_tamper_detected_in_validate(self):
        """Verify that altering approved workbook causes validate to exit non-zero and block execution."""
        import subprocess
        with tempfile.TemporaryDirectory() as tmp_dir:
            mgr = WorkflowStateManager(tmp_dir, module_name="tamper-test")
            mgr.init_state("tamper-test", {"root": tmp_dir}, execution_mode="standard")
            mgr.transition("CONTEXT_DISCOVERY", "ok")
            mgr.transition("GAP_ANALYSIS", "ok")
            mgr.transition("RUNTIME_INVESTIGATION", "ok")
            mgr.transition("TESTCASE_GENERATION", "ok")
            mgr.transition("TESTCASE_REVIEW", "ok")

            wb_file = Path(tmp_dir) / "tamper-test-testcases.xlsx"
            wb_file.write_bytes(b"initial valid content")
            mgr.transition(
                "WAITING_FOR_APPROVED_TESTCASES",
                "deliver",
                metadata={"artifacts": {"approved_excel": str(wb_file)}}
            )
            mgr.record_human_approval(approved=True, approved_by="human", workbook_path=str(wb_file))
            mgr.transition("AUTOMATION_IMPLEMENTATION", "start automation", approval_token="approved")

            # Validate while intact
            res_before = subprocess.run(
                [sys.executable, str(PROJECT_ROOT / "scripts" / "state_manager.py"), "validate", "--module", "tamper-test"],
                cwd=tmp_dir,
                capture_output=True,
                text=True
            )
            self.assertEqual(res_before.returncode, 0)
            self.assertIn("VALID: yes", res_before.stdout)

            # Tamper with workbook
            wb_file.write_bytes(b"tampered content post approval")

            # Validate after tampering -> must fail with non-zero exit code
            res_after = subprocess.run(
                [sys.executable, str(PROJECT_ROOT / "scripts" / "state_manager.py"), "validate", "--module", "tamper-test"],
                cwd=tmp_dir,
                capture_output=True,
                text=True
            )
            self.assertNotEqual(res_after.returncode, 0)
            self.assertIn("VALID: no", res_after.stdout)
            self.assertIn("BLOCKER: Human Gate 2 Violation", res_after.stdout)

    def test_adaptive_api_workload_threshold_contract(self):
        """Verify adaptive workload threshold: 0 gaps (skip), 2 gaps (sequential), 3 gaps (subagent or fallback)."""
        from scripts.api_workload_manager import determine_api_investigation_strategy, format_api_chat_summary

        # Case 1: 0 gaps -> skip
        strat_0 = determine_api_investigation_strategy([], host_supports_subagent=True)
        self.assertEqual(strat_0["action"], "SKIP")

        # Case 2: 2 independent gaps -> sequential primary execution
        gaps_2 = [
            {"id": "GAP-001", "category": "validation", "title": "Missing field error"},
            {"id": "GAP-002", "category": "status_code", "title": "Wrong HTTP code"}
        ]
        strat_2 = determine_api_investigation_strategy(gaps_2, host_supports_subagent=True)
        self.assertEqual(strat_2["action"], "SEQUENTIAL_PRIMARY")
        self.assertIsNone(strat_2["delegated_agent"])

        # Case 3: 3 gaps with host multi-agent support -> delegate to api-investigator
        gaps_3 = gaps_2 + [{"id": "GAP-003", "category": "header", "title": "Missing header"}]
        strat_3 = determine_api_investigation_strategy(gaps_3, host_supports_subagent=True)
        self.assertEqual(strat_3["action"], "DELEGATE_SUBAGENT")
        self.assertEqual(strat_3["delegated_agent"], "api-investigator")

        # Case 4: 3 gaps with host WITHOUT subagent support -> sequential fallback
        strat_3_fallback = determine_api_investigation_strategy(gaps_3, host_supports_subagent=False)
        self.assertEqual(strat_3_fallback["action"], "SEQUENTIAL_FALLBACK")
        self.assertIsNone(strat_3_fallback["delegated_agent"])

        # Case 5: 1 gap with complex trigger (RBAC / concurrency) -> early delegation
        gap_rbac = [{"id": "GAP-004", "category": "RBAC", "title": "Privilege escalation"}]
        strat_rbac = determine_api_investigation_strategy(gap_rbac, host_supports_subagent=True)
        self.assertEqual(strat_rbac["action"], "DELEGATE_SUBAGENT")
        self.assertIn("rbac", strat_rbac["early_triggers"])

        # Case 6: 1 complex gap on single-agent host -> sequential fallback
        strat_rbac_single = determine_api_investigation_strategy(gap_rbac, host_supports_subagent=False)
        self.assertEqual(strat_rbac_single["action"], "SEQUENTIAL_FALLBACK")

        # Case 7: format_api_chat_summary redacts token and produces single line
        summary = format_api_chat_summary(200, "https://api.test.com/v1/user?token=secret123&action=list", 45.2, "scratch/api-01.json")
        self.assertNotIn("secret123", summary)
        self.assertIn("***REDACTED***", summary)
        self.assertIn("Status: 200", summary)
        self.assertEqual(len(summary.splitlines()), 1)

    def test_playwright_in_process_diagnostic_filtering(self):
        """Verify Playwright diagnostics filter: retains 404/500/errors, discards 200/static, redacts secrets."""
        from scripts.playwright_diagnostics import filter_diagnostics, save_diagnostic_artifact, format_chat_diagnostics_summary

        raw_events = [
            # 1. Static 200 response -> MUST be discarded
            {"event": "response", "status": 200, "url": "https://example.com/assets/logo.png", "method": "GET"},
            # 2. API 200 response -> MUST be discarded from diagnostic error context
            {"event": "response", "status": 200, "url": "https://example.com/api/v1/user", "method": "GET"},
            # 3. API 404 response with secret token -> MUST be retained and redacted
            {"event": "response", "status": 404, "url": "https://example.com/api/v1/orders/99?token=secret_pass_123", "method": "GET", "headers": {"Authorization": "Bearer secret_jwt"}},
            # 4. Console log info -> MUST be discarded
            {"event": "console", "type": "info", "text": "App initialized successfully."},
            # 5. Console error with secret key -> MUST be retained and redacted
            {"event": "console", "type": "error", "text": "Failed to load resource at https://example.com/data?key=secret_key_456"},
            # 6. Page error -> MUST be retained
            {"event": "pageerror", "message": "Uncaught SyntaxError: Unexpected token in JSON"}
        ]

        filtered = filter_diagnostics(raw_events)

        # Assertions on event filtering
        self.assertEqual(filtered["discarded_clean_events"], 3)  # static 200, api 200, console info
        self.assertEqual(len(filtered["failed_responses"]), 1)
        self.assertEqual(filtered["failed_responses"][0]["status"], 404)
        self.assertNotIn("secret_pass_123", filtered["failed_responses"][0]["url"])
        self.assertIn("***REDACTED***", filtered["failed_responses"][0]["url"])
        self.assertEqual(filtered["failed_responses"][0]["headers"].get("Authorization"), "***REDACTED***")

        # Assertions on console and page errors
        self.assertEqual(len(filtered["console_errors"]), 1)
        self.assertNotIn("secret_key_456", filtered["console_errors"][0])
        self.assertIn("***REDACTED***", filtered["console_errors"][0])
        self.assertEqual(len(filtered["page_errors"]), 1)
        self.assertIn("Uncaught SyntaxError", filtered["page_errors"][0])

        # Assertions on artifact output and chat summary
        with tempfile.TemporaryDirectory() as tmp_dir:
            art_file = Path(tmp_dir) / "checkout-diagnostics.json"
            save_diagnostic_artifact(filtered, art_file)
            self.assertTrue(art_file.exists())
            loaded = json.loads(art_file.read_text(encoding="utf-8"))
            self.assertEqual(len(loaded["failed_responses"]), 1)

            chat_msg = format_chat_diagnostics_summary(filtered, str(art_file))
            self.assertIn("Full evidence:", chat_msg)
            self.assertIn(str(art_file), chat_msg)
            self.assertEqual(len(chat_msg.splitlines()), 1)

    def test_traceability_validator_help_and_schema_cli(self):
        """CLI test: traceability_validator.py supports --help and --schema with exit code 0."""
        import subprocess
        script_p = PROJECT_ROOT / "scripts" / "traceability_validator.py"
        res_help = subprocess.run([sys.executable, str(script_p), "--help"], capture_output=True, text=True)
        self.assertEqual(res_help.returncode, 0, f"--help must return exit code 0, got {res_help.returncode}: {res_help.stderr}")
        self.assertIn("Usage:", res_help.stdout)

        res_schema = subprocess.run([sys.executable, str(script_p), "--schema"], capture_output=True, text=True)
        self.assertEqual(res_schema.returncode, 0, f"--schema must return exit code 0, got {res_schema.returncode}")
        parsed = json.loads(res_schema.stdout)
        self.assertIn("requirements", parsed)
        self.assertIn("testcases", parsed)

    def test_export_testcases_help_and_schema_cli(self):
        """CLI test: export_testcases.py supports --help and --schema with exit code 0."""
        import subprocess
        script_p = PROJECT_ROOT / "scripts" / "export_testcases.py"
        res_help = subprocess.run([sys.executable, str(script_p), "--help"], capture_output=True, text=True)
        self.assertEqual(res_help.returncode, 0, f"--help must return exit code 0, got {res_help.returncode}: {res_help.stderr}")
        self.assertIn("Usage:", res_help.stdout)

        res_schema = subprocess.run([sys.executable, str(script_p), "--schema"], capture_output=True, text=True)
        self.assertEqual(res_schema.returncode, 0, f"--schema must return exit code 0, got {res_schema.returncode}")
        parsed = json.loads(res_schema.stdout)
        self.assertIn("testcases", parsed)
        self.assertIn("gaps", parsed)

class TestMultidimensionalTelemetry(unittest.TestCase):
    """
    Task 3: Deterministic & Multidimensional Telemetry Regression Suite.
    Validates:
    1. Parse valid telemetry sources: REAL, SIMULATED, ESTIMATED.
    2. Detect and report missing required fields / corrupt schema.
    3. Graceful handling of corrupted lines in load_telemetry_entries without crash.
    4. Strict separation: visual_tokens is NEVER added into runtime_session_input_tokens.
    5. Mean calculation across >= 2 runs per configuration.
    6. Minimum 2 runs enforcement returning INSUFFICIENT_DATA when < 2.
    7. Cross-workload comparison rejection raising ValueError.
    8. Secret & prompt scrubbing (api_key, password, token, cookie, prompt).
    """

    def test_parse_valid_sources(self):
        from scripts.token_benchmark import validate_telemetry_entry
        for src in ["REAL", "SIMULATED", "ESTIMATED"]:
            entry = {
                "source": src,
                "workload_id": "auth",
                "run_id": f"run_{src}",
                "visual_tokens": 100,
                "ast_context_tokens": 200,
                "runtime_session_input_tokens": 300,
                "runtime_session_output_tokens": 40,
                "tool_call_count": 2,
                "retry_count": 0,
                "wall_time_ms": 1200.0,
            }
            valid, msg = validate_telemetry_entry(entry)
            self.assertTrue(valid, f"Source '{src}' must be valid: {msg}")

    def test_invalid_source_rejected(self):
        from scripts.token_benchmark import validate_telemetry_entry
        entry = {
            "source": "GUESSWORK",
            "workload_id": "auth",
            "run_id": "run_bad",
            "visual_tokens": 0,
            "ast_context_tokens": 0,
            "runtime_session_input_tokens": 0,
            "runtime_session_output_tokens": 0,
            "tool_call_count": 0,
            "retry_count": 0,
            "wall_time_ms": 0.0,
        }
        valid, msg = validate_telemetry_entry(entry)
        self.assertFalse(valid)
        self.assertIn("Invalid source", msg)

    def test_missing_required_fields_reported(self):
        from scripts.token_benchmark import validate_telemetry_entry
        entry = {"source": "REAL", "workload_id": "auth"}
        valid, msg = validate_telemetry_entry(entry)
        self.assertFalse(valid)
        self.assertIn("Missing required field", msg)

    def test_corrupted_lines_handled_gracefully(self):
        from scripts.token_benchmark import load_telemetry_entries
        with tempfile.TemporaryDirectory() as td:
            log_f = Path(td) / "telemetry_test.jsonl"
            lines = [
                '{"source": "REAL", "workload_id": "w1", "run_id": "r1", "visual_tokens": 0, "ast_context_tokens": 0, "runtime_session_input_tokens": 100, "runtime_session_output_tokens": 10, "tool_call_count": 1, "retry_count": 0, "wall_time_ms": 100.0}',
                'CORRUPTED_NOT_JSON{{{{',
                '{"source": "INVALID_SRC", "workload_id": "w1", "run_id": "r2", "visual_tokens": 0, "ast_context_tokens": 0, "runtime_session_input_tokens": 100, "runtime_session_output_tokens": 10, "tool_call_count": 1, "retry_count": 0, "wall_time_ms": 100.0}',
                '{"source": "SIMULATED", "workload_id": "w1", "run_id": "r3", "visual_tokens": 50, "ast_context_tokens": 50, "runtime_session_input_tokens": 200, "runtime_session_output_tokens": 20, "tool_call_count": 2, "retry_count": 0, "wall_time_ms": 200.0}',
            ]
            log_f.write_text("\n".join(lines), encoding="utf-8")
            valid, corrupted = load_telemetry_entries(log_f)
            self.assertEqual(len(valid), 2, "Must recover 2 valid entries despite corrupted lines")
            self.assertEqual(len(corrupted), 2, "Must log exactly 2 corrupted lines")
            self.assertEqual(corrupted[0]["line_number"], 2)
            self.assertEqual(corrupted[1]["line_number"], 3)

    def test_visual_tokens_isolated_from_runtime_session_tokens(self):
        from scripts.token_benchmark import compare_telemetry_runs
        entries = [
            {"source": "REAL", "workload_id": "cart", "run_id": "b1", "visual_tokens": 5000, "ast_context_tokens": 1000, "runtime_session_input_tokens": 1000, "runtime_session_output_tokens": 100, "tool_call_count": 1, "retry_count": 0, "wall_time_ms": 500.0},
            {"source": "REAL", "workload_id": "cart", "run_id": "b2", "visual_tokens": 5000, "ast_context_tokens": 1000, "runtime_session_input_tokens": 1000, "runtime_session_output_tokens": 100, "tool_call_count": 1, "retry_count": 0, "wall_time_ms": 500.0},
            {"source": "REAL", "workload_id": "cart", "run_id": "o1", "visual_tokens": 50, "ast_context_tokens": 100, "runtime_session_input_tokens": 500, "runtime_session_output_tokens": 50, "tool_call_count": 1, "retry_count": 0, "wall_time_ms": 250.0},
            {"source": "REAL", "workload_id": "cart", "run_id": "o2", "visual_tokens": 50, "ast_context_tokens": 100, "runtime_session_input_tokens": 500, "runtime_session_output_tokens": 50, "tool_call_count": 1, "retry_count": 0, "wall_time_ms": 250.0},
        ]
        res = compare_telemetry_runs(entries, "cart", ["b1", "b2"], ["o1", "o2"], source="REAL")
        self.assertEqual(res["status"], "VALID")
        m = res["metrics"]
        self.assertEqual(m["runtime_session_input_tokens"]["baseline_mean"], 1000.0)
        self.assertEqual(m["runtime_session_input_tokens"]["optimized_mean"], 500.0)
        self.assertEqual(m["visual_tokens"]["baseline_mean"], 5000.0)
        self.assertEqual(m["visual_tokens"]["optimized_mean"], 50.0)

    def test_two_runs_compute_exact_arithmetic_mean(self):
        from scripts.token_benchmark import compare_telemetry_runs
        entries = [
            {"source": "SIMULATED", "workload_id": "checkout", "run_id": "b1", "visual_tokens": 0, "ast_context_tokens": 1000, "runtime_session_input_tokens": 10000, "runtime_session_output_tokens": 500, "tool_call_count": 4, "retry_count": 1, "wall_time_ms": 2000.0},
            {"source": "SIMULATED", "workload_id": "checkout", "run_id": "b2", "visual_tokens": 0, "ast_context_tokens": 1200, "runtime_session_input_tokens": 12000, "runtime_session_output_tokens": 700, "tool_call_count": 6, "retry_count": 1, "wall_time_ms": 3000.0},
            {"source": "SIMULATED", "workload_id": "checkout", "run_id": "o1", "visual_tokens": 0, "ast_context_tokens": 200, "runtime_session_input_tokens": 4000, "runtime_session_output_tokens": 200, "tool_call_count": 2, "retry_count": 0, "wall_time_ms": 1000.0},
            {"source": "SIMULATED", "workload_id": "checkout", "run_id": "o2", "visual_tokens": 0, "ast_context_tokens": 200, "runtime_session_input_tokens": 6000, "runtime_session_output_tokens": 400, "tool_call_count": 2, "retry_count": 0, "wall_time_ms": 1200.0},
        ]
        res = compare_telemetry_runs(entries, "checkout", ["b1", "b2"], ["o1", "o2"], source="SIMULATED")
        self.assertEqual(res["status"], "VALID")
        m = res["metrics"]
        self.assertEqual(m["runtime_session_input_tokens"]["baseline_mean"], 11000.0)
        self.assertEqual(m["runtime_session_input_tokens"]["optimized_mean"], 5000.0)
        self.assertEqual(m["runtime_session_input_tokens"]["saving_pct"], 54.55)
        self.assertEqual(m["tool_call_count"]["baseline_mean"], 5.0)
        self.assertEqual(m["tool_call_count"]["optimized_mean"], 2.0)
        self.assertEqual(m["wall_time_ms"]["baseline_mean"], 2500.0)
        self.assertEqual(m["wall_time_ms"]["optimized_mean"], 1100.0)

    def test_insufficient_data_when_fewer_than_two_runs(self):
        from scripts.token_benchmark import compare_telemetry_runs
        entries = [
            {"source": "REAL", "workload_id": "auth", "run_id": "b1", "visual_tokens": 0, "ast_context_tokens": 0, "runtime_session_input_tokens": 1000, "runtime_session_output_tokens": 100, "tool_call_count": 1, "retry_count": 0, "wall_time_ms": 500.0},
            {"source": "REAL", "workload_id": "auth", "run_id": "o1", "visual_tokens": 0, "ast_context_tokens": 0, "runtime_session_input_tokens": 500, "runtime_session_output_tokens": 50, "tool_call_count": 1, "retry_count": 0, "wall_time_ms": 250.0},
        ]
        res = compare_telemetry_runs(entries, "auth", ["b1"], ["o1"], source="REAL")
        self.assertEqual(res["status"], "INSUFFICIENT_DATA")
        self.assertIn("Minimum 2 runs required", res["reason"])

    def test_cross_workload_comparison_prohibited(self):
        from scripts.token_benchmark import compare_telemetry_runs
        entries = [
            {"source": "REAL", "workload_id": "auth", "run_id": "b1", "visual_tokens": 0, "ast_context_tokens": 0, "runtime_session_input_tokens": 1000, "runtime_session_output_tokens": 100, "tool_call_count": 1, "retry_count": 0, "wall_time_ms": 500.0},
            {"source": "REAL", "workload_id": "auth", "run_id": "b2", "visual_tokens": 0, "ast_context_tokens": 0, "runtime_session_input_tokens": 1000, "runtime_session_output_tokens": 100, "tool_call_count": 1, "retry_count": 0, "wall_time_ms": 500.0},
            {"source": "REAL", "workload_id": "checkout", "run_id": "o1", "visual_tokens": 0, "ast_context_tokens": 0, "runtime_session_input_tokens": 500, "runtime_session_output_tokens": 50, "tool_call_count": 1, "retry_count": 0, "wall_time_ms": 250.0},
            {"source": "REAL", "workload_id": "checkout", "run_id": "o2", "visual_tokens": 0, "ast_context_tokens": 0, "runtime_session_input_tokens": 500, "runtime_session_output_tokens": 50, "tool_call_count": 1, "retry_count": 0, "wall_time_ms": 250.0},
        ]
        with self.assertRaises(ValueError) as ctx:
            compare_telemetry_runs(entries, "auth", ["b1", "b2"], ["o1", "o2"], source="REAL")
        self.assertIn("Cross-workload comparison is prohibited", str(ctx.exception))

    def test_secret_scrubbing_and_prompt_redaction(self):
        from scripts.token_benchmark import sanitize_telemetry_dict
        payload = {
            "prompt": "Please act as a QA engineer and test login.",
            "user_input": "Test this payload with admin@corp.com",
            "api_key": "sk-1234567890abcdef",
            "db_password": "super_secret_password!",
            "session_cookie": "session_id_xyz",
            "bearer_token": "Bearer secret_jwt_12345",
            "safe_metadata": {
                "model": "gemini-1.5-pro",
                "nested_token": "ghp_abc1234567890",
                "nested_prompt": "secret internal instructions"
            }
        }
        sanitized = sanitize_telemetry_dict(payload)
        self.assertEqual(sanitized["prompt"], "[REDACTED_PROMPT]")
        self.assertEqual(sanitized["user_input"], "[REDACTED_PROMPT]")
        self.assertEqual(sanitized["api_key"], "***REDACTED***")
        self.assertEqual(sanitized["db_password"], "***REDACTED***")
        self.assertEqual(sanitized["session_cookie"], "***REDACTED***")
        self.assertEqual(sanitized["bearer_token"], "***REDACTED***")
        self.assertEqual(sanitized["safe_metadata"]["model"], "gemini-1.5-pro")
        self.assertEqual(sanitized["safe_metadata"]["nested_token"], "***REDACTED***")
        self.assertEqual(sanitized["safe_metadata"]["nested_prompt"], "[REDACTED_PROMPT]")

    def test_zero_bypass_gate_blocks_gap_analysis_to_testcase_generation(self):
        """Hard Gate: Direct transition from GAP_ANALYSIS to TESTCASE_GENERATION is strictly prohibited."""
        with tempfile.TemporaryDirectory() as td:
            mgr = WorkflowStateManager(workspace_root=td)
            mgr.init_state("ModuleBypass", {"repo": "test"})
            mgr.transition("CONTEXT_DISCOVERY")
            mgr.transition("GAP_ANALYSIS")

            # Direct jump to TESTCASE_GENERATION must raise ValueError (FSM violation)
            with self.assertRaises(ValueError) as ctx:
                mgr.transition("TESTCASE_GENERATION", "Attempting illegal bypass of Step 3")
            self.assertIn("FSM Transition Violation", str(ctx.exception))
            self.assertIn("Cannot transition from 'GAP_ANALYSIS' to 'TESTCASE_GENERATION'", str(ctx.exception))

            # Must legally transition via RUNTIME_INVESTIGATION or API_INVESTIGATION
            mgr.transition("RUNTIME_INVESTIGATION", "Conducting runtime verification")
            s = mgr.transition("TESTCASE_GENERATION", "Now permitted to design test cases")
            self.assertEqual(s["current_state"], "TESTCASE_GENERATION")

    def test_no_debug_flag_and_annotated_visual_evidence_standard(self):
        """Verify Step 3 embeds 2-3 annotated screenshots in <module>-gaps.md with no --debug, no --headed commands, and no separate bug-report.md."""
        gap_repro = (PROJECT_ROOT / "skills" / "gap-reproduction" / "SKILL.md").read_text(encoding="utf-8")
        pw_inv = (PROJECT_ROOT / "skills" / "playwright-investigation" / "SKILL.md").read_text(encoding="utf-8")
        gaps_tpl = (PROJECT_ROOT / "references" / "requirement-gaps-template.md").read_text(encoding="utf-8")
        bug_tpl_path = PROJECT_ROOT / "references" / "bug-report-template.md"

        self.assertTrue(bug_tpl_path.exists(), "references/bug-report-template.md must exist")
        bug_tpl = bug_tpl_path.read_text(encoding="utf-8")

        # 1. Zero --debug or --headed execution commands in skills or templates
        for label, content in [
            ("gap-reproduction", gap_repro),
            ("playwright-investigation", pw_inv),
            ("requirement-gaps-template", gaps_tpl),
            ("bug-report-template", bug_tpl),
        ]:
            self.assertNotIn("--project=chromium-desktop --debug", content, f"{label} must not recommend --debug")
            self.assertNotIn("--project=chromium-desktop --headed", content, f"{label} must not recommend --headed")
            self.assertNotIn("interactive debug", content.lower(), f"{label} must not reference interactive debug")

        # 2. Annotated visual evidence embedded directly in <module>-gaps.md (no separate bug-report.md mandate)
        for content in (gap_repro, pw_inv):
            self.assertIn("evidence/", content)
            self.assertIn("verify_and_embed_images.py", content)
            self.assertIn("qa-agent verify-images", content)
            self.assertNotIn("-bug-report.md", content)

        self.assertIn("evidence/", gaps_tpl)
        self.assertIn("verify_and_embed_images.py", gaps_tpl)
        self.assertNotIn("-bug-report.md", gaps_tpl)
        self.assertIn("evidence/", bug_tpl)
        self.assertIn("verify_and_embed_images.py", bug_tpl)

    def test_option_c_coverage_first_istqb_techniques_no_fixed_quotas(self):
        """Verify testcase-design and risk matrix use Option C: Coverage-First + ISTQB techniques without fixed quotas."""
        tc_skill = (PROJECT_ROOT / "skills" / "testcase-design" / "SKILL.md").read_text(encoding="utf-8")
        rbc_matrix = (PROJECT_ROOT / "references" / "risk-based-coverage-matrix.md").read_text(encoding="utf-8")
        checklist = (PROJECT_ROOT / "references" / "testcase-quality-checklist.md").read_text(encoding="utf-8")

        for label, content in [
            ("testcase-design", tc_skill),
            ("risk-based-coverage-matrix", rbc_matrix),
        ]:
            self.assertIn("Equivalence Partitioning", content, f"{label} must codify Equivalence Partitioning")
            self.assertIn("Boundary Value Analysis", content, f"{label} must codify Boundary Value Analysis")
            self.assertIn("State Transition Testing", content, f"{label} must codify State Transition Testing")
            self.assertIn("Decision Table Testing", content, f"{label} must codify Decision Table Testing")
            self.assertNotIn("Tier S: 5-8", content, f"{label} must not enforce fixed Tier S 5-8 quota")
            self.assertNotIn("Tier M: 10-18", content, f"{label} must not enforce fixed Tier M 10-18 quota")

        self.assertIn("Zero Fixed Count Quotas", checklist)
        self.assertIn("Decision Table", checklist)

    def test_cwe_1236_excel_roundtrip_with_leading_whitespace(self):
        """Verify OWASP CWE-1236 formula sanitization & desanitization preserve values with leading whitespace."""
        from scripts.export_testcases import sanitize_cell_value
        from scripts.read_approved_testcases import desanitize_cell_value

        for original in ("=SUM(A1)", " =SUM(A1)", "  -100", "+cmd", "@risk"):
            escaped = sanitize_cell_value(original)
            self.assertTrue(escaped.startswith("'"), f"Expected escaped apostrophe for {original!r}, got {escaped!r}")
            self.assertEqual(desanitize_cell_value(escaped), original.strip())

        self.assertEqual(desanitize_cell_value("'O'Brien"), "'O'Brien")

if __name__ == "__main__":
    unittest.main(verbosity=2)
