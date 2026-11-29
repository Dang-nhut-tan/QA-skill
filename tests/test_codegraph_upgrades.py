#!/usr/bin/env python3
"""
tests/test_codegraph_upgrades.py
Regression & Unit Test Suite for CodeGraph Upgrades in the QA Agent System:
- Group A: CodeGraph Preflight & Auto-Recovery
- Group B: Intelligent Method Discovery & Fallback
- Group C: Method Reusability Classification (DIRECT_REUSE, CONDITIONAL_REUSE, NOT_REUSABLE, NOT_FOUND)
- Group D: Progressive Context & Token Efficiency
"""

import os
import sys
import json
import sqlite3
import tempfile
import subprocess
import unittest
from unittest import mock
from pathlib import Path

# Setup paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from scripts.codegraph_preflight import CodeGraphPreflight
from scripts.codegraph_discovery import MethodDiscoveryEngine
from scripts.token_benchmark import extract_code_signatures

class TestCodeGraphUpgrades(unittest.TestCase):

    # =========================================================================
    # Group A: CodeGraph Preflight & Auto-Recovery
    # =========================================================================

    def test_preflight_cli_available(self):
        preflight = CodeGraphPreflight()
        has_cli, version = preflight.check_cli_available()
        if not has_cli:
            self.skipTest("codegraph CLI not installed in host environment")
        self.assertTrue(has_cli, "codegraph CLI should be detected in the system")
        self.assertTrue(len(version) > 0, "CLI version string should not be empty")

    def test_preflight_cli_detection_mocked(self):
        preflight = CodeGraphPreflight()
        with mock.patch.object(preflight, "_find_codegraph_cli", return_value="/usr/local/bin/codegraph"),              mock.patch("subprocess.run") as mock_run:
            mock_run.return_value = subprocess.CompletedProcess(
                args=["/usr/local/bin/codegraph", "--version"],
                returncode=0,
                stdout="1.6.2\n",
                stderr=""
            )
            has_cli, version = preflight.check_cli_available()
            self.assertTrue(has_cli)
            self.assertEqual(version, "1.6.2")

    def test_preflight_cli_missing_mocked(self):
        preflight = CodeGraphPreflight()
        with mock.patch.object(preflight, "_find_codegraph_cli", return_value=None):
            has_cli, msg = preflight.check_cli_available()
            self.assertFalse(has_cli)
            self.assertIn("CodeGraph CLI not found", msg)

    def test_preflight_invalid_repo(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            preflight = CodeGraphPreflight(Path(tmp_dir))
            is_valid, msg = preflight.check_repo_validity()
            self.assertFalse(is_valid, "Empty temp directory without project markers should be invalid")

    def test_preflight_valid_repo_markers(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            p = Path(tmp_dir)
            (p / "package.json").write_text("{}", encoding="utf-8")
            preflight = CodeGraphPreflight(p)
            is_valid, msg = preflight.check_repo_validity()
            self.assertTrue(is_valid, "Directory with package.json should be recognized as valid repository")

    def test_preflight_uninitialized_detection(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            p = Path(tmp_dir)
            (p / "package.json").write_text("{}", encoding="utf-8")
            preflight = CodeGraphPreflight(p)
            has_db, msg = preflight.check_db_initialized()
            self.assertFalse(has_db, "Uninitialized directory should report missing db")

    def test_preflight_db_corrupted_detection(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            p = Path(tmp_dir)
            (p / "package.json").write_text("{}", encoding="utf-8")
            cg_dir = p / ".codegraph"
            cg_dir.mkdir(parents=True, exist_ok=True)
            db_file = cg_dir / "codegraph.db"
            db_file.write_text("GARBAGE NOT A VALID SQLITE DB", encoding="utf-8")

            preflight = CodeGraphPreflight(p)
            is_healthy, msg, details = preflight.check_db_health()
            self.assertFalse(is_healthy, "Corrupted SQLite file must be reported as unhealthy")

    def test_preflight_healthy_db(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            p = Path(tmp_dir)
            (p / "package.json").write_text("{}", encoding="utf-8")
            cg_dir = p / ".codegraph"
            cg_dir.mkdir(parents=True, exist_ok=True)
            db_file = cg_dir / "codegraph.db"
            
            # Create minimal valid schema
            conn = sqlite3.connect(str(db_file))
            conn.execute("CREATE TABLE nodes (id TEXT PRIMARY KEY, name TEXT, kind TEXT, file_path TEXT, start_line INT, end_line INT, signature TEXT, docstring TEXT, is_exported INT)")
            conn.execute("CREATE TABLE edges (source_id TEXT, target_id TEXT, type TEXT)")
            conn.execute("CREATE TABLE files (path TEXT PRIMARY KEY, mtime REAL, hash TEXT)")
            conn.commit()
            conn.close()

            preflight = CodeGraphPreflight(p)
            is_healthy, msg, details = preflight.check_db_health()
            self.assertTrue(is_healthy, f"Valid SQLite schema should pass health check: {msg}")

    def test_preflight_real_thaihao(self):
        thaihao_path = Path("C:/intern/thaihao")
        if thaihao_path.exists():
            preflight = CodeGraphPreflight(thaihao_path)
            res = preflight.run_preflight(auto_init=False)
            self.assertEqual(res["status"], "READY", "Thaihao repository must pass all preflight checks")
            self.assertGreater(res["checks"]["db_healthy"]["node_count"], 1000)

    # =========================================================================
    # Group B: Intelligent Method Discovery & Fallback
    # =========================================================================

    def test_discovery_class_method_fallback(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            p = Path(tmp_dir)
            pages_dir = p / "tests" / "pages"
            pages_dir.mkdir(parents=True, exist_ok=True)
            
            sample_page = pages_dir / "SamplePage.mjs"
            sample_page.write_text("""
export class SamplePage {
    async submitOrder(orderId) {
        await this.page.click('#submit-btn');
    }
}
""", encoding="utf-8")

            engine = MethodDiscoveryEngine(p)
            cands = engine.discover_candidates("submitOrder")
            engine.close()
            
            self.assertEqual(len(cands), 1)
            self.assertEqual(cands[0]["name"], "submitOrder")
            self.assertEqual(cands[0]["kind"], "method/function")

    def test_discovery_arrow_function_fallback(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            p = Path(tmp_dir)
            pages_dir = p / "04-src" / "tests" / "pages"
            pages_dir.mkdir(parents=True, exist_ok=True)
            
            sample_file = pages_dir / "authHelper.js"
            sample_file.write_text("""
export const loginWithToken = async (token) => {
    return true;
};
""", encoding="utf-8")

            engine = MethodDiscoveryEngine(p)
            cands = engine.discover_candidates("loginWithToken")
            engine.close()

            self.assertEqual(len(cands), 1)
            self.assertEqual(cands[0]["name"], "loginWithToken")

    def test_discovery_nested_object_methods(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            p = Path(tmp_dir)
            pages_dir = p / "page-objects"
            pages_dir.mkdir(parents=True, exist_ok=True)
            
            sample_file = pages_dir / "basketService.ts"
            sample_file.write_text("""
export const basket = {
    add(item: any): boolean {
        return true;
    },
    remove(id: string): void {
        return;
    }
};
""", encoding="utf-8")

            engine = MethodDiscoveryEngine(p)
            cands = engine.discover_candidates("add")
            engine.close()

            self.assertEqual(len(cands), 1)
            self.assertEqual(cands[0]["name"], "add")

    # =========================================================================
    # Group C: Method Reusability Classification
    # =========================================================================

    def test_classification_direct_reuse(self):
        engine = MethodDiscoveryEngine(Path("."))
        cand = {
            "name": "login",
            "file_path": "tests/pages/LoginPage.js",
            "start_line": 10,
            "end_line": 20,
            "signature": "(username, password)",
            "kind": "method"
        }
        res, reason = engine.classify_reusability("login", cand)
        self.assertEqual(res, "DIRECT_REUSE")

    def test_classification_conditional_reuse(self):
        engine = MethodDiscoveryEngine(Path("."))
        cand = {
            "name": "loginWithSso",
            "file_path": "tests/pages/LoginPage.js",
            "start_line": 25,
            "end_line": 35,
            "signature": "(provider, options)",
            "kind": "method"
        }
        res, reason = engine.classify_reusability("login", cand)
        self.assertEqual(res, "CONDITIONAL_REUSE")

    def test_classification_not_reusable_internal(self):
        engine = MethodDiscoveryEngine(Path("."))
        cand = {
            "name": "_internalInitSession",
            "file_path": "tests/pages/LoginPage.js",
            "start_line": 5,
            "end_line": 8,
            "signature": "()",
            "kind": "method"
        }
        res, reason = engine.classify_reusability("InitSession", cand)
        self.assertEqual(res, "NOT_REUSABLE")

    def test_classification_not_found(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            p = Path(tmp_dir)
            engine = MethodDiscoveryEngine(p)
            res = engine.discover_and_evaluate("completelyNonExistentMethod12345")
            engine.close()
            self.assertEqual(res["classification"], "NOT_FOUND")

    # =========================================================================
    # Group D: Progressive Context & Token Efficiency
    # =========================================================================

    def test_progressive_context_hierarchy(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            p = Path(tmp_dir)
            src_dir = p / "src"
            src_dir.mkdir(parents=True, exist_ok=True)
            code_file = src_dir / "calculator.ts"
            code_file.write_text("""
// Complex implementation
export function calculateTax(amount: number, rate: number): number {
    if (amount <= 0) return 0;
    const base = amount * rate;
    const surcharge = base > 1000 ? base * 0.05 : 0;
    return base + surcharge;
}
""", encoding="utf-8")

            cand = {
                "name": "calculateTax",
                "file_path": "src/calculator.ts",
                "start_line": 3,
                "end_line": 8,
                "signature": "(amount: number, rate: number): number",
                "kind": "function"
            }

            engine = MethodDiscoveryEngine(p)
            ctx = engine.get_progressive_context(cand, target_level=4)
            engine.close()

            # Level 1-4 hierarchy verification
            self.assertEqual(ctx["name"], "calculateTax")
            self.assertIn("amount", ctx["signature"])
            self.assertIn("surcharge", ctx["implementation"])
            
            # Token/character count efficiency check: Signature vs Full Implementation
            sig_len = len(ctx["signature"])
            impl_len = len(ctx["implementation"])
            self.assertLess(sig_len, impl_len, "Signature (L2) must be significantly smaller than implementation (L4)")

    def test_token_reduction_comparison(self):
        thaihao_path = Path("C:/intern/thaihao")
        if thaihao_path.exists():
            engine = MethodDiscoveryEngine(thaihao_path)
            res = engine.discover_and_evaluate("basket", scope_hint="quote-basket")
            engine.close()
            
            ctx = res["progressive_context"]
            cand = res["candidate"]
            
            full_file_path = thaihao_path / cand["file_path"]
            full_file_text = full_file_path.read_text(encoding="utf-8")
            
            sig_text = ctx["signature"]
            
            full_tokens_est = len(full_file_text) // 4
            sig_tokens_est = len(sig_text) // 4
            savings_pct = (full_tokens_est - sig_tokens_est) / full_tokens_est * 100
            
            self.assertGreater(savings_pct, 60.0, "Progressive signature retrieval must achieve > 60% token reduction over full file")


    # =========================================================================
    # Group E: Enterprise Hardening (Synonyms, Destructured Params & AST JIT)
    # =========================================================================

    def test_synonyms_loaded_from_external_json(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            engine = MethodDiscoveryEngine(Path(tmp_dir))
            # Verify 30+ domain categories are loaded
            self.assertGreaterEqual(len(engine.synonyms), 30, "Should load at least 30 synonym categories from domain-action-synonyms.json")
            self.assertIn("login", engine.synonyms)
            self.assertIn("order", engine.synonyms)
            self.assertIn("checkout", engine.synonyms)
            self.assertIn("approve", engine.synonyms)
            self.assertIn("upload", engine.synonyms)
            self.assertIn("open_modal", engine.synonyms)
            engine.close()

    def test_synonyms_custom_override(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            p = Path(tmp_dir)
            cg_dir = p / ".codegraph"
            cg_dir.mkdir(parents=True, exist_ok=True)
            custom_synonyms = {
                "custom_action": ["doCustomThing", "performSpecialOps"]
            }
            (cg_dir / "synonyms.json").write_text(json.dumps(custom_synonyms), encoding="utf-8")

            engine = MethodDiscoveryEngine(p)
            self.assertIn("custom_action", engine.synonyms)
            self.assertIn("doCustomThing", engine.synonyms["custom_action"])
            engine.close()

    def test_classification_destructured_parameters(self):
        engine = MethodDiscoveryEngine(Path("."))
        cand = {
            "name": "login",
            "file_path": "tests/pages/LoginPage.ts",
            "start_line": 15,
            "end_line": 25,
            "signature": "({ username, password }: LoginCredentials)",
            "kind": "method"
        }
        res, reason = engine.classify_reusability("login", cand)
        self.assertEqual(res, "DIRECT_REUSE", f"Destructured credentials must be DIRECT_REUSE, got {res} ({reason})")

    def test_classification_click_helper_button(self):
        engine = MethodDiscoveryEngine(Path("."))
        cand = {
            "name": "clickLogin",
            "file_path": "tests/pages/LoginPage.ts",
            "start_line": 30,
            "end_line": 35,
            "signature": "()",
            "kind": "method"
        }
        res, reason = engine.classify_reusability("login", cand)
        self.assertEqual(res, "CONDITIONAL_REUSE", f"Click helper for login should be CONDITIONAL_REUSE, got {res} ({reason})")

    def test_candidate_ranking_prefers_direct_method_over_click_helper(self):
        engine = MethodDiscoveryEngine(Path("."))
        helper_cand = {
            "name": "clickLogin",
            "file_path": "tests/pages/LoginPage.ts",
            "start_line": 30,
            "end_line": 35,
            "signature": "()",
            "kind": "method"
        }
        direct_cand = {
            "name": "login",
            "file_path": "tests/pages/LoginPage.ts",
            "start_line": 15,
            "end_line": 25,
            "signature": "(username: string, password: string)",
            "kind": "method"
        }
        score_helper = engine.score_candidate("login", helper_cand)
        score_direct = engine.score_candidate("login", direct_cand)
        self.assertGreater(score_direct, score_helper, "Direct method should score higher than click helper")

    def test_empirical_ast_signature_extraction(self):
        sample_ts = '''
import { Page } from '@playwright/test';

export interface UserProfile {
    id: string;
    email: string;
    role: string;
}

export class ProfileService {
    private page: Page;

    constructor(page: Page) {
        this.page = page;
    }

    public async updateProfile(profile: UserProfile): Promise<boolean> {
        // Implementation details with many lines of code
        const url = `/api/v1/users/${profile.id}`;
        const resp = await this.page.request.put(url, { data: profile });
        if (!resp.ok()) {
            throw new Error('Failed to update');
        }
        return true;
    }
}
'''
        sig = extract_code_signatures(sample_ts, ".ts")
        self.assertIn("export interface UserProfile", sig)
        self.assertIn("export class ProfileService", sig)
        self.assertIn("public async updateProfile", sig)
        self.assertNotIn("Failed to update", sig, "Method bodies must be stripped in signature extraction")
        self.assertLess(len(sig), len(sample_ts), "Signature extraction must reduce character size")


    # =========================================================================
    # Group F: Deep Hardening V2 (Multi-line fallback, Vietnamese search & unified ranking)
    # =========================================================================
    def test_end_to_end_discover_and_evaluate_ranks_method_over_click_with_whitespace(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            p = Path(tmp_dir)
            pages = p / "tests" / "pages"
            pages.mkdir(parents=True)
            page_file = pages / "LoginPage.ts"
            page_file.write_text('''
export class LoginPage {
    async login(username: string, password: string) {
        return true;
    }

    async clickLogin( ) {
        return false;
    }
}
''', encoding="utf-8")

            engine = MethodDiscoveryEngine(p)
            res = engine.discover_and_evaluate("login")
            engine.close()

            self.assertEqual(res["status"], "FOUND")
            self.assertEqual(res["candidate"]["name"], "login", "Unified class score_candidate must prioritize 'login' over 'clickLogin( )'")
            self.assertEqual(res["classification"], "DIRECT_REUSE")

    def test_fallback_search_multi_line_prettier_typescript(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            p = Path(tmp_dir)
            pages = p / "tests" / "pages"
            pages.mkdir(parents=True)
            page_file = pages / "OrderPage.ts"
            page_file.write_text('''
export class OrderPage {
    async placeOrder(
        { orderId, items, customerId }: OrderRequest,
        options?: OrderOptions
    ): Promise<OrderResult> {
        return { success: true };
    }
}
''', encoding="utf-8")

            engine = MethodDiscoveryEngine(p)
            candidates = engine.fallback_search("placeOrder")
            engine.close()

            self.assertEqual(len(candidates), 1)
            self.assertEqual(candidates[0]["name"], "placeOrder")
            self.assertEqual(candidates[0]["start_line"], 3)
            self.assertIn("orderId", candidates[0]["signature"])

    def test_vietnamese_synonym_search_finds_english_code(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            p = Path(tmp_dir)
            pages = p / "tests" / "pages"
            pages.mkdir(parents=True)
            page_file = pages / "AuthPage.ts"
            page_file.write_text('''
export class AuthPage {
    async login(user: string, pass: string) {
        return true;
    }
}
''', encoding="utf-8")

            engine = MethodDiscoveryEngine(p)
            # Search using Vietnamese synonym 'dang_nhap'
            res = engine.discover_and_evaluate("dang_nhap")
            engine.close()

            self.assertEqual(res["status"], "FOUND")
            self.assertEqual(res["candidate"]["name"], "login", "Vietnamese 'dang_nhap' must discover and rank 'login' method!")

    def test_token_benchmark_extracts_page_object_methods_without_public(self):
        sample_po = '''
export class BasketPage {
    readonly page: Page;

    async goto() {
        await this.page.goto('/basket');
    }

    async checkout(cartId: string): Promise<boolean> {
        if (cartId) {
            await this.page.click('#checkout');
        }
        return true;
    }
}
'''
        sig = extract_code_signatures(sample_po, ".ts")
        self.assertIn("async goto()", sig)
        self.assertIn("async checkout(", sig)
        self.assertNotIn("if (cartId)", sig, "Control structures must NOT be extracted as signatures")

# =========================================================================
    # Group F: Enterprise Hardening V3 (Brace Balancing & Multi-line Signatures)
    # =========================================================================
    def test_codegraph_brace_balancing_exact_end_line(self):
        from scripts.codegraph_discovery import find_block_end
        sample_code = """
export class OrderService {
    async checkout(cart: Cart): Promise<Order> {
        if (cart.items.length === 0) {
            throw new Error("Empty cart");
        }
        return await this.process(cart);
    }

    async getHistory(): Promise<Order[]> {
        return [];
    }
}
"""
        checkout_pos = sample_code.find("async checkout")
        end_line = find_block_end(sample_code, checkout_pos)
        self.assertEqual(end_line, 8, f"checkout method should end at line 8, got {end_line}")

    def test_token_benchmark_multiline_typescript(self):
        sample_ts = """
export async function createOrder(
    userId: string,
    basket: BasketItem[],
    options?: CheckoutOptions
): Promise<OrderResult> {
    const total = basket.reduce((acc, i) => acc + i.price, 0);
    return { orderId: "123", total };
}
"""
        sig = extract_code_signatures(sample_ts, ".ts")
        self.assertIn("export async function createOrder(", sig)
        self.assertIn("userId: string", sig)
        self.assertIn("basket: BasketItem[]", sig)
        self.assertIn("options?: CheckoutOptions", sig)
        self.assertNotIn("const total =", sig, "Implementation body should be excluded")


class TestCodeGraphSnippetLimits(unittest.TestCase):
    """
    Task 2: Regression test suite verifying MAX_SNIPPET_LINES = 60 bounding,
    exact 20/60/61/500 line contracts, metadata continuation hints, and slice queries.
    """

    def test_codegraph_snippet_limit_constant(self):
        from scripts.codegraph_discovery import MAX_SNIPPET_LINES
        self.assertEqual(MAX_SNIPPET_LINES, 60)

    def test_codegraph_snippet_20_lines_untruncated(self):
        """Case 20 lines: Must not be truncated."""
        from scripts.codegraph_discovery import extract_bounded_snippet, MAX_SNIPPET_LINES
        lines = [f"line_{i}" for i in range(1, 21)]  # 20 lines
        res = extract_bounded_snippet(lines, start_line=1, end_line=20, file_path="src/service.ts")
        self.assertFalse(res["truncated"])
        self.assertEqual(res["original_line_count"], 20)
        self.assertEqual(res["returned_line_count"], 20)
        self.assertIsNone(res["continuation_hint"])
        self.assertEqual(len(res["snippet"].splitlines()), 20)

    def test_codegraph_snippet_60_lines_untruncated(self):
        """Case 60 lines: Boundary maximum untruncated."""
        from scripts.codegraph_discovery import extract_bounded_snippet
        lines = [f"line_{i}" for i in range(1, 61)]  # exactly 60 lines
        res = extract_bounded_snippet(lines, start_line=1, end_line=60, file_path="src/service.ts")
        self.assertFalse(res["truncated"])
        self.assertEqual(res["original_line_count"], 60)
        self.assertEqual(res["returned_line_count"], 60)
        self.assertIsNone(res["continuation_hint"])
        self.assertEqual(len(res["snippet"].splitlines()), 60)

    def test_codegraph_snippet_61_lines_truncated_with_metadata(self):
        """Case 61 lines: Boundary off-by-one must be truncated to 60 with continuation hint."""
        from scripts.codegraph_discovery import extract_bounded_snippet
        lines = [f"line_{i}" for i in range(1, 62)]  # 61 lines
        res = extract_bounded_snippet(lines, start_line=1, end_line=61, file_path="src/service.ts")
        self.assertTrue(res["truncated"])
        self.assertEqual(res["original_line_count"], 61)
        self.assertEqual(res["returned_line_count"], 60)
        self.assertEqual(res["continuation_hint"], {
            "file": "src/service.ts",
            "next_start_line": 61
        })
        self.assertEqual(len(res["snippet"].splitlines()), 60)
        self.assertTrue(res["snippet"].startswith("line_1"))
        self.assertTrue(res["snippet"].endswith("line_60"))

    def test_codegraph_snippet_500_lines_truncated_and_continuation_slice(self):
        """Case 500 lines: Truncated to 60 lines, and continuation slice retrieves next segment."""
        from scripts.codegraph_discovery import MethodDiscoveryEngine
        with tempfile.TemporaryDirectory() as td:
            repo_p = Path(td)
            code_dir = repo_p / "src"
            code_dir.mkdir(parents=True)
            big_file = code_dir / "large_function.ts"
            
            # Generate 500 lines function
            file_lines = ["export function processLargePayload() {"]
            for i in range(2, 500):
                file_lines.append(f"  const step_{i} = doStep({i});")
            file_lines.append("  return true;\n}")  # line 500
            big_file.write_text("\n".join(file_lines), encoding="utf-8")

            engine = MethodDiscoveryEngine(repo_p)
            # 1. Initial Level 4 query from start_line 1 to 500
            cand = {
                "name": "processLargePayload",
                "file_path": "src/large_function.ts",
                "start_line": 1,
                "end_line": 500,
                "signature": "(): boolean",
                "kind": "function"
            }
            ctx = engine.get_progressive_context(cand, target_level=4)
            self.assertTrue(ctx["truncated"])
            self.assertEqual(ctx["original_line_count"], 500)
            self.assertEqual(ctx["returned_line_count"], 60)
            self.assertEqual(ctx["continuation_hint"], {
                "file": "src/large_function.ts",
                "next_start_line": 61
            })
            self.assertEqual(len(ctx["implementation"].splitlines()), 60)

            # 2. Query continuation slice by line range
            next_start = ctx["continuation_hint"]["next_start_line"]
            slice_res = engine.get_snippet_slice("src/large_function.ts", start_line=next_start, end_line=500)
            self.assertTrue(slice_res["truncated"])
            self.assertEqual(slice_res["start_line"], 61)
            self.assertEqual(slice_res["returned_line_count"], 60)
            self.assertEqual(slice_res["continuation_hint"]["next_start_line"], 121)
            self.assertEqual(len(slice_res["snippet"].splitlines()), 60)
            self.assertTrue(slice_res["snippet"].startswith("  const step_61 = doStep(61);"))

            engine.close()

    def test_codegraph_snippet_truncation_does_not_break_discovery_status(self):
        """Verify that snippet truncation does not mark discovery status as DISCOVERY_INCOMPLETE."""
        from scripts.codegraph_discovery import MethodDiscoveryEngine
        with tempfile.TemporaryDirectory() as td:
            repo_p = Path(td)
            code_dir = repo_p / "src"
            code_dir.mkdir(parents=True)
            calc_file = code_dir / "complex.ts"
            
            # Function with 80 lines and cyclomatic complexity (branches >= 2)
            func_lines = ["export function complexLogic(x: number) {"]
            for i in range(2, 79):
                if i in (10, 20, 30):
                    func_lines.append(f"  if (x > {i}) {{ return {i}; }}")
                else:
                    func_lines.append(f"  let val_{i} = x + {i};")
            func_lines.append("  return 0;\n}")
            calc_file.write_text("\n".join(func_lines), encoding="utf-8")

            # Setup minimal codegraph DB
            db_dir = repo_p / ".codegraph"
            db_dir.mkdir()
            db_p = db_dir / "codegraph.db"
            conn = sqlite3.connect(str(db_p))
            conn.execute("CREATE TABLE nodes (id TEXT PRIMARY KEY, name TEXT, kind TEXT, file_path TEXT, start_line INTEGER, end_line INTEGER, signature TEXT, is_exported INTEGER)")
            conn.execute("CREATE TABLE edges (id TEXT PRIMARY KEY, source TEXT, target TEXT, kind TEXT, file_path TEXT, line INTEGER)")
            conn.execute("INSERT INTO nodes VALUES ('n1', 'complexLogic', 'function', 'src/complex.ts', 1, 80, 'complexLogic(x: number)', 1)")
            conn.commit()
            conn.close()

            engine = MethodDiscoveryEngine(repo_p)
            snippets = engine.discover_adaptive_core_snippets("Incomplete spec test")
            self.assertEqual(len(snippets), 1)
            snip = snippets[0]
            self.assertTrue(snip["truncated"])
            self.assertEqual(snip["original_line_count"], 80)
            self.assertEqual(snip["returned_line_count"], 60)
            self.assertIn("Cyclomatic Complexity", snip["reason"])

            # Discovery status must NOT be incomplete
            self.assertNotEqual(engine.last_traversal_report.get("discovery_status"), "DISCOVERY_INCOMPLETE")
            engine.close()

if __name__ == "__main__":
    unittest.main()
