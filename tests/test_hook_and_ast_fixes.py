"""
tests/test_hook_and_ast_fixes.py
Regression suite for D2.1, D2.2, D2.3 (antigravity_hook.py) and D7.2 (codegraph_discovery.py).
"""

import io
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.antigravity_hook import (
    handle_pre_tool_guard,
    is_qa_test_file,
    main as hook_main,
)
from scripts.codegraph_discovery import (
    JVMGoPHPASTAdapter,
    JavaScriptTypeScriptASTAdapter,
    MethodDiscoveryEngine,
    PythonASTAdapter,
)
from scripts.state_manager import WorkflowStateManager


class _NonReconfigurableTextIOWrapper(io.TextIOWrapper):
    """Strict TextIOWrapper whose encoding cannot be reconfigured at runtime."""

    def reconfigure(self, *args, **kwargs):
        raise AttributeError("reconfigure is disabled on locked stream")


def test_d21_cp1252_locked_stream_vietnamese_module_exits_zero_and_valid_json(tmp_path, monkeypatch):
    """D2.1: Strict non-reconfigurable cp1252 stdout handles Vietnamese cards without UnicodeEncodeError."""
    mgr = WorkflowStateManager(str(tmp_path), module_name="Quản lý Đơn hàng")
    mgr.init_state("Quản lý Đơn hàng", {"root": str(tmp_path)}, execution_mode="standard")

    stdin_payload = json.dumps({"workspacePaths": [str(tmp_path)]})
    fake_stdin = io.StringIO(stdin_payload)
    raw_out = io.BytesIO()
    locked_stdout = _NonReconfigurableTextIOWrapper(
        raw_out,
        encoding="cp1252",
        errors="strict",
        line_buffering=True,
    )

    monkeypatch.setattr(sys, "stdin", fake_stdin)
    monkeypatch.setattr(sys, "stdout", locked_stdout)

    rc = hook_main(["session-start"])
    locked_stdout.flush()

    assert rc == 0
    written_text = raw_out.getvalue().decode("cp1252")
    parsed = json.loads(written_text)
    assert "injectSteps" in parsed
    msg = parsed["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "Quản lý Đơn hàng" in msg


def test_d21_print_failure_falls_back_open_ascii(monkeypatch, capsys):
    """D2.1: If primary print raises UnicodeEncodeError/OSError, hook fails open with valid ASCII JSON."""
    monkeypatch.setattr(sys, "stdin", io.StringIO('{"toolCall": {"name": "write_file", "args": {"Path": "src/App.tsx"}}}'))

    call_count = {"n": 0}
    real_print = print

    def flaky_print(*args, **kwargs):
        call_count["n"] += 1
        if call_count["n"] == 1:
            raise UnicodeEncodeError("cp1252", "x", 0, 1, "mock encode failure")
        return real_print(*args, **kwargs)

    monkeypatch.setattr("builtins.print", flaky_print)

    rc = hook_main(["pre-tool-guard"])
    assert rc == 0
    out = capsys.readouterr().out.strip()
    assert json.loads(out) == {"decision": "allow"}


def test_d22_floating_promise_denied_and_pw005_force_click_allowed():
    """D2.2: Floating promise `page.click('#btn');` is denied [PW-002]; force:true is allowed (PW-005 warning)."""
    floating_action = handle_pre_tool_guard({
        "toolCall": {
            "name": "write_file",
            "args": {
                "Path": "tests/repro/order-gap-01.spec.ts",
                "Content": "page.click('#btn');\n",
            },
        }
    })
    assert floating_action["decision"] == "deny"
    assert "[PW-002]" in floating_action["reason"]

    floating_expect = handle_pre_tool_guard({
        "toolCall": {
            "name": "write_file",
            "args": {
                "Path": "tests/repro/order-gap-01.spec.ts",
                "Content": "expect(page.getByRole('button')).toBeVisible();\n",
            },
        }
    })
    assert floating_expect["decision"] == "deny"
    assert "[PW-002]" in floating_expect["reason"]

    awaited_force_click = handle_pre_tool_guard({
        "toolCall": {
            "name": "write_file",
            "args": {
                "Path": "tests/repro/order-gap-01.spec.ts",
                "Content": "await page.click('#btn', { force: true });\n",
            },
        }
    })
    assert awaited_force_click["decision"] == "allow"

    awaited_wait_selector = handle_pre_tool_guard({
        "toolCall": {
            "name": "write_file",
            "args": {
                "Path": "tests/repro/order-gap-01.spec.ts",
                "Content": "await page.waitForSelector('#btn');\n",
            },
        }
    })
    assert awaited_wait_selector["decision"] == "allow"

    clean_helpers = handle_pre_tool_guard({
        "toolCall": {
            "name": "write_file",
            "args": {
                "Path": "tests/pages/order.page.ts",
                "Content": (
                    "export async function submit(page) {\n"
                    "  const pending = page.click('#btn');\n"
                    "  await Promise.all([pending]);\n"
                    "  return expect(page.getByText('OK')).toBeVisible();\n"
                    "}\n"
                ),
            },
        }
    })
    assert clean_helpers["decision"] == "allow"


def test_d23_test_file_scope_and_multiline_block_comments():
    """D2.3: Scope matches pages/fixtures relative paths and skips multi-line/inline block comments."""
    assert is_qa_test_file("tests/pages/order.page.ts") is True
    assert is_qa_test_file("tests/pages/cart.ts") is True
    assert is_qa_test_file("tests/fixtures/index.ts") is True
    assert is_qa_test_file("src/pages/Home.tsx") is False
    assert is_qa_test_file("src/App.tsx") is False

    commented_sleep = handle_pre_tool_guard({
        "toolCall": {
            "name": "write_file",
            "args": {
                "Path": "tests/pages/order.page.ts",
                "Content": (
                    "/*\n"
                    " await page." + "waitForTimeout(1000);\n"
                    "*/\n"
                    "await page.click('#submit'); /* page." + "waitForTimeout(500); */\n"
                ),
            },
        }
    })
    assert commented_sleep["decision"] == "allow"

    code_after_comment = handle_pre_tool_guard({
        "toolCall": {
            "name": "write_file",
            "args": {
                "Path": "tests/pages/order.page.ts",
                "Content": "/* ok */ page.click('#bad');\n",
            },
        }
    })
    assert code_after_comment["decision"] == "deny"
    assert "[PW-002]" in code_after_comment["reason"]


def test_d72_python_and_jvm_go_php_fallback_discovery(tmp_path):
    """D7.2: MethodDiscoveryEngine.fallback_search discovers Python & Go/Java/C#/PHP symbols with accurate lines."""
    py_dir = tmp_path / "src"
    py_dir.mkdir(parents=True)
    py_file = py_dir / "auth_service.py"
    py_file.write_text(
        "\n".join([
            "class AuthService:",
            "    def login_user(self, username: str, password: str) -> bool:",
            '        """Authenticate user credentials."""',
            "        return bool(username and password)",
            "",
            "async def submit_order(order_id: str) -> dict:",
            '    """Submit pending order."""',
            "    return {'id': order_id}",
        ]),
        encoding="utf-8",
    )

    broken_py = tmp_path / "tests" / "broken.py"
    broken_py.parent.mkdir(parents=True)
    broken_py.write_text("def broken_login(:\n", encoding="utf-8")

    go_dir = tmp_path / "app"
    go_dir.mkdir(parents=True)
    go_file = go_dir / "handler.go"
    go_file.write_text(
        "\n".join([
            "package handlers",
            "",
            "func HandleLogin(username string, password string) bool {",
            "    if username == \"\" {",
            "        return false",
            "    }",
            "    return true",
            "}",
        ]),
        encoding="utf-8",
    )

    java_file = tmp_path / "app" / "OrderController.java"
    java_file.write_text(
        "\n".join([
            "public class OrderController {",
            "    public boolean submitOrder(String orderId) {",
            "        if (orderId == null) { return false; }",
            "        return true;",
            "    }",
            "}",
        ]),
        encoding="utf-8",
    )

    engine = MethodDiscoveryEngine(tmp_path)
    try:
        assert [type(a) for a in engine.adapters] == [
            JavaScriptTypeScriptASTAdapter,
            PythonASTAdapter,
            JVMGoPHPASTAdapter,
        ]

        login_cands = engine.fallback_search("login")
        by_name = {c["name"]: c for c in login_cands}
        assert "login_user" in by_name
        assert by_name["login_user"]["start_line"] == 2
        assert by_name["login_user"]["end_line"] == 4
        assert by_name["login_user"]["docstring"] == "Authenticate user credentials."
        assert by_name["login_user"]["source"] == "fallback_ast_scan"
        assert "def login_user(self, username: str, password: str) -> bool" in by_name["login_user"]["signature"]

        assert "HandleLogin" in by_name
        assert by_name["HandleLogin"]["start_line"] == 3
        assert by_name["HandleLogin"]["end_line"] == 8
        assert by_name["HandleLogin"]["source"] == "fallback_ast_scan"

        order_cands = engine.fallback_search("submit_order")
        order_by_name = {c["name"]: c for c in order_cands}
        assert "submit_order" in order_by_name
        assert order_by_name["submit_order"]["start_line"] == 6
        assert order_by_name["submit_order"]["end_line"] == 8
        assert order_by_name["submit_order"]["docstring"] == "Submit pending order."
        assert order_by_name["submit_order"]["signature"] == "async def submit_order(order_id: str) -> dict"

        assert "submitOrder" in order_by_name
        assert order_by_name["submitOrder"]["start_line"] == 2
        assert order_by_name["submitOrder"]["end_line"] == 5
    finally:
        engine.close()
