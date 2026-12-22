"""
tests/test_antigravity_native.py
Regression suite for Google Antigravity native plugin capabilities:
- G1: Cross-workspace `qa-agent` & `qa-agent-hook` CLI entry points
- G2: `rules/AGENTS.md` (no YAML frontmatter, scope guard, team-neutral, CLI mapping) & `plugin.json`
- G3: `hooks.json` schema & fail-open `antigravity_hook.py` (`SessionStart`, `PreToolUse`)
"""

import io
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.cli import SUBCOMMANDS, main as cli_main
from scripts.antigravity_hook import (
    handle_pre_tool_guard,
    handle_session_start,
    handle_stop_gate,
    is_qa_test_file,
)
from scripts.state_manager import WorkflowStateManager

HOOK_SCRIPT = PROJECT_ROOT / "scripts" / "antigravity_hook.py"


def test_cli_help_and_unknown_subcommand(capsys):
    """G1: Verify `qa-agent --help` exits 0 and unknown subcommand exits 2."""
    rc_help = cli_main(["--help"])
    out_help = capsys.readouterr().out
    assert rc_help == 0
    assert "Usage: qa-agent" in out_help
    assert "state" in SUBCOMMANDS and "quality-gate" in SUBCOMMANDS

    rc_bad = cli_main(["nonexistent-subcommand"])
    err_bad = capsys.readouterr().err
    assert rc_bad == 2
    assert "Unknown subcommand" in err_bad


def test_cli_cross_workspace_execution_from_tmp_path(tmp_path, monkeypatch):
    """G1: Verify invoking `qa-agent state init/validate` from outside repo root updates caller cwd."""
    monkeypatch.chdir(tmp_path)
    assert cli_main(["state", "init", "Billing", '{"repo": "client"}']) == 0
    assert (tmp_path / ".qa-state-billing.json").exists()
    assert cli_main(["state", "validate", "--module", "Billing"]) == 0


def test_installed_qa_agent_console_script_help():
    """G1: Verify `qa-agent` console entry point is installed and exits 0."""
    exe = shutil.which("qa-agent")
    if not exe:
        res = subprocess.run(
            [sys.executable, "-m", "scripts.cli", "--help"],
            capture_output=True,
            text=True,
            cwd=str(PROJECT_ROOT),
        )
    else:
        res = subprocess.run([exe, "--help"], capture_output=True, text=True)
    assert res.returncode == 0
    assert "qa-agent" in res.stdout


def test_native_rules_agents_md_and_plugin_manifest():
    """G2: Verify rules/AGENTS.md has no frontmatter, has scope guard & team-neutral wording, and plugin.json follows spec."""
    rules_path = PROJECT_ROOT / "rules" / "AGENTS.md"
    assert rules_path.is_file()
    rules_text = rules_path.read_text(encoding="utf-8")
    assert not rules_text.lstrip().startswith("---"), "rules/AGENTS.md must not include YAML frontmatter"
    assert "Activation Scope Guard" in rules_text
    assert "qa-agent" in rules_text
    assert "Tan" not in rules_text

    root_agents = (PROJECT_ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "interacting with Tan" not in root_agents

    plugin_data = json.loads((PROJECT_ROOT / "plugin.json").read_text(encoding="utf-8"))
    allowed_keys = {
        "name",
        "displayName",
        "version",
        "description",
        "logo",
        "suggestedPrompts",
        "author",
        "homepage",
        "repository",
        "disabled",
    }
    assert set(plugin_data.keys()).issubset(allowed_keys)
    assert len(plugin_data.get("suggestedPrompts", [])) <= 3


def test_hooks_json_structure():
    """G3: Verify hooks.json at plugin root defines SessionStart and PreToolUse on write_file|edit_file."""
    hooks_path = PROJECT_ROOT / "hooks.json"
    assert hooks_path.is_file()
    data = json.loads(hooks_path.read_text(encoding="utf-8"))
    assert "SessionStart" in data["qa-session-resumption"]
    pre_groups = data["qa-test-quality-guard"]["PreToolUse"]
    write_matchers = [g.get("matcher", "") for g in pre_groups]
    assert any(
        all(t in m.split("|") for t in ("write_file", "edit_file", "write_to_file", "replace_file_content", "multi_replace_file_content"))
        for m in write_matchers
    )
    assert any(
        all(t in m.split("|") for t in ("read_file", "view_file"))
        for m in write_matchers
    )
    post_groups = data["qa-test-quality-guard"]["PostToolUse"]
    assert any(
        all(t in g.get("matcher", "").split("|") for t in ("write_file", "edit_file", "write_to_file", "replace_file_content", "multi_replace_file_content"))
        for g in post_groups
    )
    stop_hooks = data["qa-stop-verification-gate"]["Stop"]
    assert any("stop-gate" in h.get("command", "") for h in stop_hooks)


def test_session_start_hook_behavior(tmp_path):
    """G3: Verify SessionStart returns {} when idle or COMPLETED, and injects card when active."""
    empty_res = handle_session_start({"workspacePaths": [str(tmp_path)]})
    assert empty_res == {}

    mgr = WorkflowStateManager(str(tmp_path), module_name="Checkout")
    mgr.init_state("Checkout", {"root": str(tmp_path)}, execution_mode="standard")
    active_res = handle_session_start({"workspacePaths": [str(tmp_path)]})
    assert "injectSteps" in active_res
    msg = active_res["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "MODULE: Checkout" in msg
    assert "STATE: INITIALIZED" in msg

    mgr.transition("RUNTIME_INVESTIGATION", "Verify")
    mgr.transition("COMPLETED", "Done")
    done_res = handle_session_start({"workspacePaths": [str(tmp_path)]})
    assert done_res == {}


def test_pre_tool_guard_allows_app_and_clean_tests_and_blocks_bad_tests():
    """G3: Verify PreToolUse guard skips normal app files, allows clean specs, and blocks PW-001/002/004/SEC-001."""
    assert is_qa_test_file("src/App.tsx") is False
    assert is_qa_test_file("tests/repro/order-gap-001.spec.ts") is True

    app_payload = {
        "toolCall": {
            "name": "write_file",
            "args": {"Path": "src/App.tsx", "Content": "export const app = 1;"},
        }
    }
    assert handle_pre_tool_guard(app_payload)["decision"] == "allow"

    bad_sleep_snippet = "await page." + "waitForTimeout(2000);"
    bad_network_snippet = "await page.waitForLoad" + "State('networkidle');"
    bad_focus_snippet = "test." + "only('focused', async () => {});"
    for bad in (bad_sleep_snippet, bad_network_snippet, bad_focus_snippet):
        res = handle_pre_tool_guard({
            "toolCall": {
                "name": "write_file",
                "args": {"Path": "tests/repro/checkout-gap-01.spec.ts", "Content": bad},
            }
        })
        assert res["decision"] == "deny"
        assert "Quality Gate" in res["reason"]

    clean_spec = (
        "test('TC-CHK-001: submits valid cart', async ({ page }) => {\n"
        "  await expect(page.getByRole('alert')).toBeVisible();\n"
        "});\n"
    )
    clean_res = handle_pre_tool_guard({
        "toolCall": {
            "name": "write_file",
            "args": {"Path": "tests/repro/checkout-gap-01.spec.ts", "Content": clean_spec},
        }
    })
    assert clean_res["decision"] == "allow"


def test_hook_subprocess_fail_open_on_invalid_stdin():
    """G3: Verify malformed stdin JSON never crashes hook and fails open cleanly."""
    for mode, expected_key in (("session-start", None), ("pre-tool-guard", "allow")):
        res = subprocess.run(
            [sys.executable, str(HOOK_SCRIPT), mode],
            input="{{{invalid-json",
            capture_output=True,
            text=True,
            cwd=str(PROJECT_ROOT),
        )
        assert res.returncode == 0
        parsed = json.loads(res.stdout)
        if expected_key is None:
            assert parsed == {}
        else:
            assert parsed.get("decision") == expected_key


def test_skills_frontmatter_token_budget_and_rules_streamlining():
    """T1: Verify 11 skill frontmatters and rules/AGENTS.md meet always-on token budget ceilings."""
    skills_dir = PROJECT_ROOT / "skills"
    skill_files = sorted(skills_dir.glob("*/SKILL.md"))
    assert len(skill_files) == 11

    total_desc_chars = 0
    total_inner_fm_chars = 0
    for skill_file in skill_files:
        text = skill_file.read_text(encoding="utf-8")
        assert text.startswith("---")
        parts = text.split("---", 2)
        assert len(parts) >= 3
        inner_fm = parts[1].strip("\r\n")
        total_inner_fm_chars += len(inner_fm)

        meta = yaml.safe_load(inner_fm)
        assert isinstance(meta, dict)
        assert meta.get("name") == skill_file.parent.name
        desc = meta.get("description")
        assert isinstance(desc, str) and desc.strip()
        assert "\n" not in desc.strip(), f"{skill_file.parent.name} description must be single-line"
        assert len(desc) <= 165, f"{skill_file.parent.name} description too long: {len(desc)}"
        total_desc_chars += len(desc)

    assert total_desc_chars <= 2000, f"Parsed description total {total_desc_chars} exceeds 2000 chars"
    assert total_inner_fm_chars <= 2500, f"Inner YAML frontmatter total {total_inner_fm_chars} exceeds 2500 chars"

    rules_text = (PROJECT_ROOT / "rules" / "AGENTS.md").read_text(encoding="utf-8")
    assert len(rules_text) <= 1600, f"rules/AGENTS.md length {len(rules_text)} exceeds 1600 chars"
    assert "quick-audit" in rules_text and "--compact" in rules_text


def test_module_intake_no_research_subagent_and_benchmark_scope():
    """T2: Verify module-intake removes TypeName: research, adds standard CRUD skip, and aligns language rule."""
    intake_text = (PROJECT_ROOT / "skills" / "module-intake" / "SKILL.md").read_text(encoding="utf-8")
    assert not re.search(r'TypeName\s*:\s*["\']?research["\']?', intake_text, re.IGNORECASE)
    assert 'TypeName: "self"' in intake_text
    assert 'Model: "flash"' in intake_text
    assert "search_web" in intake_text
    assert "clear, professional English" not in intake_text
    assert "Industry Benchmark Scout" in intake_text
    assert "industry-benchmark-flows.md" in intake_text
    assert "system-architecture-flows.md" in intake_text
    assert "CACHE HIT" in intake_text
    assert "CACHE MISS" in intake_text
    assert "CRUD" in intake_text
    assert "rules/AGENTS.md" in intake_text


def test_zero_executable_python_scripts_in_skills_and_retain_image_notes():
    """T3 & T7: Verify 0 executable `python scripts/` calls across 11 skills and retain image script notes."""
    skill_files = sorted((PROJECT_ROOT / "skills").glob("*/SKILL.md"))
    assert len(skill_files) == 11
    hits = []
    cmd_pattern = re.compile(r"python3?(?:\s+-[^\s]+)*\s+(?:-m\s+scripts\.|scripts/)")
    for skill_file in skill_files:
        for line_no, line in enumerate(skill_file.read_text(encoding="utf-8").splitlines(), 1):
            if cmd_pattern.search(line):
                hits.append(f"{skill_file.parent.name}:{line_no}: {line.strip()}")
    assert hits == [], f"Found residual executable python scripts/ commands: {hits}"

    assert not (PROJECT_ROOT / "skills" / "gap-reproduction").exists()
    for merged_skill in ("automation-readiness", "testcase-review-export", "continuous-learning"):
        assert not (PROJECT_ROOT / "skills" / merged_skill).exists()
    for skill_name in ("playwright-investigation",):
        text = (PROJECT_ROOT / "skills" / skill_name / "SKILL.md").read_text(encoding="utf-8")
        assert "qa-agent verify-images" in text
        assert "verify_and_embed_images.py" in text

    impl_text = (PROJECT_ROOT / "skills" / "automation-implementation" / "SKILL.md").read_text(encoding="utf-8")
    assert "qa-agent read-approved <approved_workbook.xlsx> --ready-only -o approved-ready.json" in impl_text


def test_quick_audit_compact_cli_output(tmp_path, monkeypatch, capsys):
    """T7: Verify `qa-agent quick-audit --compact` writes full report on disk and handles DISCOVERY_INCOMPLETE & OSError."""
    from scripts.quick_audit import FastTrackQAAuditor

    target_file = tmp_path / "checkout.ts"
    target_file.write_text(
        "export async function submitOrder(payload: any) {\n"
        "  const res = await fetch('/api/orders', { method: 'POST', body: JSON.stringify(payload) });\n"
        "  return res.json();\n"
        "}\n",
        encoding="utf-8",
    )

    rc_compact = cli_main([
        "quick-audit",
        "--module",
        "Checkout",
        "--target",
        str(target_file),
        "--workspace",
        str(tmp_path),
        "--compact",
    ])
    out_compact = capsys.readouterr().out
    assert rc_compact == 0

    lines = [ln for ln in out_compact.splitlines() if ln.strip()]
    assert 4 <= len(lines) <= 6, f"Expected <=6 compact summary lines, got {len(lines)}: {lines}"
    assert "module=Checkout" in out_compact
    assert "CONFIRMED_BUG=" in out_compact
    assert "CONFIRMED_GUARD=" in out_compact
    assert "SUSPECTED=" in out_compact
    assert "Runtime:" in out_compact
    assert "Checkout-quick-audit.md" in out_compact

    report_path = tmp_path / "Checkout-quick-audit.md"
    assert report_path.is_file()
    assert "# " in report_path.read_text(encoding="utf-8")
    assert (tmp_path / ".qa-state-checkout.json").is_file()

    # DISCOVERY_INCOMPLETE with --compact
    rc_missing = cli_main([
        "quick-audit",
        "--module",
        "CheckoutMissing",
        "--target",
        str(tmp_path / "nonexistent.ts"),
        "--workspace",
        str(tmp_path),
        "--compact",
    ])
    out_missing = capsys.readouterr().out
    assert rc_missing == 0
    missing_lines = [ln for ln in out_missing.splitlines() if ln.strip()]
    assert 4 <= len(missing_lines) <= 6
    assert "status=INCOMPLETE" in out_missing
    assert "state=DISCOVERY_INCOMPLETE" in out_missing
    assert (tmp_path / "CheckoutMissing-quick-audit.md").is_file()

    # Direct run_audit() exposes report_path
    auditor = FastTrackQAAuditor(workspace_root=tmp_path, module_name="CheckoutDirect")
    direct_res = auditor.run_audit(target_path=str(target_file))
    assert direct_res.get("report_path") == str(tmp_path / "CheckoutDirect-quick-audit.md")

    # Write failure (OSError) sets report_path=None and warns cleanly in --compact
    orig_write_text = Path.write_text

    def failing_write_text(self, *args, **kwargs):
        if self.name.endswith("-quick-audit.md"):
            raise OSError("Simulated read-only disk")
        return orig_write_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", failing_write_text)
    rc_fail = cli_main([
        "quick-audit",
        "--module",
        "CheckoutReadOnly",
        "--target",
        str(target_file),
        "--workspace",
        str(tmp_path),
        "--compact",
    ])
    out_fail = capsys.readouterr().out
    assert rc_fail == 0
    assert "Report: [WARN] not written to disk" in out_fail
    assert "Markdown report was not saved" in out_fail
    assert not (tmp_path / "CheckoutReadOnly-quick-audit.md").exists()
    monkeypatch.undo()

    rc_full = cli_main([
        "quick-audit",
        "--module",
        "CheckoutFull",
        "--target",
        str(target_file),
        "--workspace",
        str(tmp_path),
    ])
    out_full = capsys.readouterr().out
    assert rc_full == 0
    assert len(out_full.splitlines()) > 10
    assert "# " in out_full


def test_quick_audit_strict_cp1252_non_ascii_module(tmp_path, monkeypatch):
    """T7: Verify quick-audit never raises UnicodeEncodeError on strict non-reconfigurable cp1252 streams."""
    from scripts.quick_audit import run_quick_audit_cli

    class NonReconfigurableTextIOWrapper(io.TextIOWrapper):
        def reconfigure(self, *args, **kwargs):
            raise io.UnsupportedOperation("reconfigure disabled")

    target_file = tmp_path / "login.ts"
    target_file.write_text("export function loginUser(name: string) { return Boolean(name); }\n", encoding="utf-8")

    # 1. Direct run_quick_audit_cli() with strict cp1252 stream (--compact)
    buf_compact = io.BytesIO()
    cp1252_compact = NonReconfigurableTextIOWrapper(buf_compact, encoding="cp1252", errors="strict")
    monkeypatch.setattr(sys, "stdout", cp1252_compact)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "quick_audit.py",
            "--module",
            "Đăng nhập",
            "--target",
            str(target_file),
            "--workspace",
            str(tmp_path),
            "--compact",
        ],
    )
    run_quick_audit_cli()
    cp1252_compact.flush()
    out_cp1252 = buf_compact.getvalue().decode("cp1252")
    assert "[QA QUICK AUDIT]" in out_cp1252
    assert "state=COMPLETED" in out_cp1252
    assert "-quick-audit.md" in out_cp1252

    report_path = tmp_path / "Đăng nhập-quick-audit.md"
    assert report_path.is_file()
    report_text = report_path.read_text(encoding="utf-8")
    assert "Đăng nhập" in report_text

    # 2. cli_main() with strict non-reconfigurable cp1252 stream in default (full report) mode
    buf_default = io.BytesIO()
    cp1252_default = NonReconfigurableTextIOWrapper(buf_default, encoding="cp1252", errors="strict")
    monkeypatch.setattr(sys, "stdout", cp1252_default)
    rc_default = cli_main([
        "quick-audit",
        "--module",
        "Đăng nhập",
        "--target",
        str(target_file),
        "--workspace",
        str(tmp_path),
    ])
    cp1252_default.flush()
    assert rc_default == 0
    assert "FAST-TRACK QA AUDIT V2" in buf_default.getvalue().decode("cp1252")

    # 3. Normal UTF-8 stream preserves exact non-ASCII path and module name
    buf_utf8 = io.BytesIO()
    utf8_stream = io.TextIOWrapper(buf_utf8, encoding="utf-8", errors="strict")
    monkeypatch.setattr(sys, "stdout", utf8_stream)
    rc_utf8 = cli_main([
        "quick-audit",
        "--module",
        "Đăng nhập",
        "--target",
        str(target_file),
        "--workspace",
        str(tmp_path),
        "--compact",
    ])
    utf8_stream.flush()
    out_utf8 = buf_utf8.getvalue().decode("utf-8")
    assert rc_utf8 == 0
    assert "module=Đăng nhập" in out_utf8
    assert "Đăng nhập-quick-audit.md" in out_utf8


def test_quick_audit_compact_confirmed_bug_count(tmp_path, monkeypatch, capsys):
    """T7: Verify --compact mode formats CONFIRMED_BUG > 0 and Repro scripts count accurately."""
    target_file = tmp_path / "payment.ts"
    target_file.write_text(
        "export function processPayment(amount: number) {\n"
        "  if (amount <= 0) {\n"
        "    return { status: 200, ok: true };\n"
        "  }\n"
        "  return { status: 201, ok: true };\n"
        "}\n",
        encoding="utf-8",
    )
    repro_dir = tmp_path / "tests" / "repro"
    repro_dir.mkdir(parents=True, exist_ok=True)
    repro_spec = repro_dir / "payment-api-repro.spec.ts"
    repro_spec.write_text("// repro spec fixture\n", encoding="utf-8")

    monkeypatch.setattr(shutil, "which", lambda cmd: "npx" if cmd == "npx" else None)
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args=args[0] if args else [], returncode=0, stdout="", stderr=""),
    )

    rc = cli_main([
        "quick-audit",
        "--module",
        "Payment",
        "--target",
        str(target_file),
        "--workspace",
        str(tmp_path),
        "--compact",
    ])
    out = capsys.readouterr().out
    assert rc == 0
    assert "CONFIRMED_BUG=1" in out
    assert "Repro scripts: 1" in out
    report_text = (tmp_path / "Payment-quick-audit.md").read_text(encoding="utf-8")
    assert "CONFIRMED_BUG" in report_text


def test_excel_testcase_skills_mandate_vietnamese_content():
    """Verify Step 4/5 skill, rules, and terminology guide mandate Vietnamese Excel content."""
    tc_design = (PROJECT_ROOT / "skills" / "testcase-design" / "SKILL.md").read_text(encoding="utf-8")
    term_guide = (PROJECT_ROOT / "references" / "business-terminology-guide.md").read_text(encoding="utf-8")
    rules_md = (PROJECT_ROOT / "rules" / "AGENTS.md").read_text(encoding="utf-8")

    assert "business English" not in tc_design
    assert "clear, professional **English**" not in tc_design
    assert "Vietnamese" in tc_design
    assert "tiếng Việt" in tc_design
    assert "Mandatory Vietnamese Content Gate" in tc_design
    assert "Vietnamese" in term_guide
    assert "tiếng Việt" in term_guide
    assert "Excel content in Vietnamese" in rules_md


def test_stop_gate_hook_schema_and_behavior(tmp_path):
    """Verify Stop verification gate is silent on non-QA dirs, obeys anti-loop guards, and catches QA/evidence/lint/SEC-003 issues."""
    # 1. Non-QA directory stays silent
    plain_dir = tmp_path / "plain-app"
    plain_dir.mkdir()
    assert handle_stop_gate({"workspacePaths": [str(plain_dir)], "terminationReason": "NO_TOOL_CALL"}) == {"decision": "allow"}

    # 2. Setup active QA git repo with multiple blocking defects
    qa_dir = tmp_path / "qa-repo"
    qa_dir.mkdir()
    subprocess.run(["git", "init"], cwd=str(qa_dir), capture_output=True, check=True)
    (qa_dir / ".gitignore").write_text(".env\n.env.*\n!.env.example\nplaywright/.auth/\n", encoding="utf-8")

    # 2a. State violating QA-001 (COMPLETED without artifacts/runs)
    state_file = qa_dir / ".qa-state-order.json"
    state_file.write_text(
        json.dumps({"module_name": "Order", "current_state": "COMPLETED", "test_runs": [], "artifacts": {}}),
        encoding="utf-8",
    )

    # 2b. Gaps report pointing to missing screenshot
    (qa_dir / "order-gaps.md").write_text(
        "# Order Gaps\n\n![Missing](evidence/missing.png)\n",
        encoding="utf-8",
    )

    # 2c. Dirty spec violating PW-003 and QA-006
    spec_dir = qa_dir / "tests"
    spec_dir.mkdir()
    spec_file = spec_dir / "login.spec.ts"
    spec_file.write_text(
        "import { test } from '@playwright/test';\n"
        "test('no id here', async ({ page }) => {\n"
        "  await page.goto('/login');\n"
        "});\n",
        encoding="utf-8",
    )

    # 2d. Force-staged .env.local violating SEC-003
    env_local = qa_dir / ".env.local"
    env_local.write_text("BASE_URL=http://localhost:5173\n", encoding="utf-8")
    subprocess.run(["git", "add", "-f", ".env.local"], cwd=str(qa_dir), capture_output=True, check=True)

    # 3. Anti-loop & termination guards always allow
    assert handle_stop_gate({
        "workspacePaths": [str(qa_dir)],
        "continuationActive": True,
        "terminationReason": "NO_TOOL_CALL",
    }) == {"decision": "allow"}
    assert handle_stop_gate({
        "workspacePaths": [str(qa_dir)],
        "continuationActive": False,
        "terminationReason": "USER_CANCELED",
    }) == {"decision": "allow"}

    # 4. Active defects trigger continue with actionable compact reasons
    blocked = handle_stop_gate({
        "workspacePaths": [str(qa_dir)],
        "continuationActive": False,
        "terminationReason": "NO_TOOL_CALL",
    })
    assert blocked["decision"] == "continue"
    reason = blocked["reason"]
    assert "[QA-001]" in reason
    assert "[EVIDENCE]" in reason
    assert "[SEC-003]" in reason
    assert "[PW-003]" in reason
    assert "[QA-006]" in reason

    # 5. Clean up all issues -> Stop gate returns allow
    subprocess.run(["git", "rm", "--cached", "-f", ".env.local"], cwd=str(qa_dir), capture_output=True, check=True)
    ev_img = qa_dir / "evidence" / "ok.png"
    ev_img.parent.mkdir(parents=True, exist_ok=True)
    ev_img.write_bytes(b"PNGDATA")
    (qa_dir / "order-gaps.md").write_text("# Order Gaps\n\n![OK](evidence/ok.png)\n", encoding="utf-8")
    spec_file.write_text(
        "import { test, expect } from '@playwright/test';\n"
        "test('TC-LOGIN-001: loads login form', async ({ page }) => {\n"
        "  await expect(page.getByRole('button', { name: 'Sign in' })).toBeVisible();\n"
        "});\n",
        encoding="utf-8",
    )
    state_file.write_text(
        json.dumps({"module_name": "Order", "current_state": "GAP_ANALYSIS", "artifacts": {}}),
        encoding="utf-8",
    )
    assert handle_stop_gate({
        "workspacePaths": [str(qa_dir)],
        "continuationActive": False,
        "terminationReason": "NO_TOOL_CALL",
    }) == {"decision": "allow"}

    # 6. CLI subprocess invocation & malformed stdin fail-open check
    cli_ok = subprocess.run(
        [sys.executable, str(HOOK_SCRIPT), "stop-gate"],
        input=json.dumps({"workspacePaths": [str(qa_dir)], "terminationReason": "NO_TOOL_CALL"}),
        capture_output=True,
        text=True,
        cwd=str(PROJECT_ROOT),
    )
    assert cli_ok.returncode == 0
    assert json.loads(cli_ok.stdout) == {"decision": "allow"}

    cli_bad = subprocess.run(
        [sys.executable, str(HOOK_SCRIPT), "stop-gate"],
        input="{{{bad-json",
        capture_output=True,
        text=True,
        cwd=str(PROJECT_ROOT),
    )
    assert cli_bad.returncode == 0
    assert json.loads(cli_bad.stdout) == {"decision": "allow"}


def test_pw007_blocked_in_pre_tool_use_and_stop_gate(tmp_path):
    """Verify PW-007 blocks positional locators in PreToolUse & Stop while allowing filter/locator."""
    from scripts.antigravity_hook import handle_pre_tool_guard, handle_stop_gate

    first_call = ".fir" + "st()"
    last_call = ".la" + "st()"
    nth_call = ".nt" + "h(0)"

    dev_dir = tmp_path / "dev-pw007"
    dev_dir.mkdir(parents=True)
    qa_dir = tmp_path / "qa-pw007"
    (qa_dir / "pages").mkdir(parents=True)
    (qa_dir / "tests" / "ui").mkdir(parents=True)
    (qa_dir / "qa-workspace.json").write_text(
        json.dumps({"version": 1, "source_root": str(dev_dir), "qa_root": "."}),
        encoding="utf-8",
    )

    page_path = qa_dir / "pages" / "suppliers.page.ts"
    spec_path = qa_dir / "tests" / "ui" / "suppliers.spec.ts"

    # 1. PreToolUse denies positional locators on pages/*.page.ts and tests/**/*.spec.ts
    for target, snippet in [
        (page_path, f"await this.page.getByRole('button'){first_call}.click();\n"),
        (page_path, f"await this.page.getByRole('row'){last_call}.click();\n"),
        (spec_path, f"test('TC-1: check', async ({{ page }}) => {{ await page.locator('.row'){nth_call}.click(); }});\n"),
    ]:
        res = handle_pre_tool_guard({
            "toolCall": {"args": {"Path": str(target), "Content": snippet}},
            "workspacePaths": [str(qa_dir)],
        })
        assert res["decision"] == "deny"
        assert "PW-007" in res["reason"]

    # 2. PreToolUse allows .filter({ hasText }) and .locator(...)
    res_ok = handle_pre_tool_guard({
        "toolCall": {
            "args": {
                "Path": str(spec_path),
                "Content": (
                    "test('TC-2: Scoped', async ({ page }) => {\n"
                    "  await page.getByRole('button').filter({ hasText: 'Save' }).click();\n"
                    "  await expect(page.locator('.toast')).toBeVisible();\n"
                    "});\n"
                ),
            }
        },
        "workspacePaths": [str(qa_dir)],
    })
    assert res_ok == {"decision": "allow"}

    # 3. Stop gate catches PW-007 on pages/suppliers.page.ts
    page_path.write_text(
        f"export class SuppliersPage {{ async go() {{ await this.page.getByRole('row'){nth_call}.click(); }} }}\n",
        encoding="utf-8",
    )
    stop_res = handle_stop_gate({
        "workspacePaths": [str(qa_dir)],
        "continuationActive": False,
        "terminationReason": "NO_TOOL_CALL",
    })
    assert stop_res["decision"] == "continue"
    assert "[PW-007]" in stop_res["reason"]


def test_expanded_hooks_command_mcp_postwrite_sprawl_step3_and_stop_2a(tmp_path):
    """Verify 5 hook points, pre-command-guard, 1A MCP guard, post-write-guard, root sprawl, Step 3 guard, and 2A Stop."""
    from scripts.antigravity_hook import (
        handle_post_write_guard,
        handle_pre_command_guard,
        handle_pre_mcp_guard,
        handle_pre_tool_guard,
        handle_stop_gate,
    )

    hooks_data = json.loads((PROJECT_ROOT / "hooks.json").read_text(encoding="utf-8"))
    pre_matchers = {g.get("matcher") for g in hooks_data["qa-test-quality-guard"]["PreToolUse"]}
    assert {
        "write_file|edit_file|write_to_file|replace_file_content|multi_replace_file_content",
        "read_file|view_file",
        "run_command",
        "browser_.*|call_mcp_tool",
    }.issubset(pre_matchers)
    post_matchers = {g.get("matcher") for g in hooks_data["qa-test-quality-guard"]["PostToolUse"]}
    assert "write_file|edit_file|write_to_file|replace_file_content|multi_replace_file_content" in post_matchers
    assert hooks_data["qa-stop-verification-gate"]["Stop"][0]["timeout"] >= 15

    dev_dir = tmp_path / "dev-app"
    qa_dir = tmp_path / "qa-app"
    art_dir = tmp_path / "artifacts"
    dev_dir.mkdir()
    qa_dir.mkdir()
    art_dir.mkdir()
    (qa_dir / "qa-workspace.json").write_text(
        json.dumps({"version": 1, "source_root": str(dev_dir), "qa_root": "."}),
        encoding="utf-8",
    )

    # 1. PreToolUse write_file catches PW-003, QA-006, Root Sprawl, and Step 3 permanent spec creation
    sprawl_res = handle_pre_tool_guard({
        "toolCall": {"name": "write_file", "args": {"Path": str(qa_dir / "order-gaps.md"), "Content": "# Gaps"}},
        "workspacePaths": [str(qa_dir)],
    })
    assert sprawl_res["decision"] == "deny"
    assert "Root Sprawl" in sprawl_res["reason"]

    (qa_dir / ".qa-state-order.json").write_text(
        json.dumps({"module_name": "Order", "execution_mode": "standard", "current_state": "RUNTIME_INVESTIGATION", "artifacts": {}}),
        encoding="utf-8",
    )
    step3_res = handle_pre_tool_guard({
        "toolCall": {"name": "write_file", "args": {"Path": str(qa_dir / "tests" / "ui" / "order.spec.ts"), "Content": "test('TC-1', async () => { await expect(true).toBe(true); });"}},
        "workspacePaths": [str(qa_dir)],
    })
    assert step3_res["decision"] == "deny"
    assert "Step 3 Boundary" in step3_res["reason"]

    # Advance state to AUTOMATION_IMPLEMENTATION -> check PW-003 + QA-006 on full write
    (qa_dir / ".qa-state-order.json").write_text(
        json.dumps({"module_name": "Order", "execution_mode": "standard", "current_state": "AUTOMATION_IMPLEMENTATION", "artifacts": {}}),
        encoding="utf-8",
    )
    no_id_assert = handle_pre_tool_guard({
        "toolCall": {"name": "write_file", "args": {"Path": str(qa_dir / "tests" / "ui" / "order.spec.ts"), "Content": "test('missing id', async ({ page }) => {\n  await page.goto('/x');\n});\n"}},
        "workspacePaths": [str(qa_dir)],
    })
    assert no_id_assert["decision"] == "deny"
    assert "[PW-003]" in no_id_assert["reason"]
    assert "[QA-006]" in no_id_assert["reason"]

    # 2. pre-command-guard blocks --headed, --no-verify, --workers=10, and shell write to source_root
    for bad_cmd in (
        "npx playwright test --headed",
        "git commit --no-verify -m 'bypass'",
        "npx playwright test --workers=10",
        f"Remove-Item -Force {dev_dir}/src/App.tsx",
    ):
        res_cmd = handle_pre_command_guard({
            "toolCall": {"name": "run_command", "args": {"CommandLine": bad_cmd}},
            "cwd": str(qa_dir),
            "workspacePaths": [str(qa_dir)],
        })
        assert res_cmd["decision"] == "deny", f"Expected deny for: {bad_cmd}"

    # Safe read command referencing source_root with 2>&1 is allowed
    safe_cmd = handle_pre_command_guard({
        "toolCall": {"name": "run_command", "args": {"CommandLine": f"git -C {dev_dir} status 2>&1"}},
        "cwd": str(qa_dir),
        "workspacePaths": [str(qa_dir)],
    })
    assert safe_cmd["decision"] == "allow"

    # 3. Decision 1A pre-mcp-guard: denies when local @playwright/test missing; allows up to 8 snapshots when present
    mcp_missing = handle_pre_mcp_guard({
        "toolCall": {"name": "browser_snapshot", "args": {}},
        "workspacePaths": [str(qa_dir)],
        "artifactDirectoryPath": str(art_dir),
        "conversationId": "conv-1",
        "lastUserInput": "verify order",
    })
    assert mcp_missing["decision"] == "deny"
    assert "install-playwright" in mcp_missing["reason"]

    (qa_dir / "node_modules" / "@playwright" / "test").mkdir(parents=True)
    for idx in range(1, 9):
        ok_snap = handle_pre_mcp_guard({
            "toolCall": {"name": "call_mcp_tool", "args": {"ServerName": "playwright", "ToolName": "browser_snapshot"}},
            "workspacePaths": [str(qa_dir)],
            "artifactDirectoryPath": str(art_dir),
            "conversationId": "conv-1",
            "lastUserInput": "verify order",
        })
        assert ok_snap["decision"] == "allow", f"Snapshot {idx} should be allowed"
    ninth_snap = handle_pre_mcp_guard({
        "toolCall": {"name": "browser_snapshot", "args": {}},
        "workspacePaths": [str(qa_dir)],
        "artifactDirectoryPath": str(art_dir),
        "conversationId": "conv-1",
        "lastUserInput": "verify order",
    })
    assert ninth_snap["decision"] == "deny"
    assert "quota exceeded" in ninth_snap["reason"]

    # 4. post-write-guard silently injects file:/// fallback link into *-gaps.md
    rep_dir = qa_dir / "reports" / "Order"
    ev_dir = rep_dir / "evidence"
    ev_dir.mkdir(parents=True)
    (ev_dir / "s1.png").write_bytes(b"PNG")
    gap_md = rep_dir / "order-gaps.md"
    gap_md.write_text("# Gaps\n\n![Shot](evidence/s1.png)\n", encoding="utf-8")
    post_res = handle_post_write_guard({
        "toolCall": {"name": "write_file", "args": {"Path": str(gap_md)}},
        "workspacePaths": [str(qa_dir)],
    })
    assert post_res == {}
    assert "file:///" in gap_md.read_text(encoding="utf-8")

    # 5. Decision 2A stop-gate cleans untracked intermediates when COMPLETED without touching deliverables
    subprocess.run(["git", "init"], cwd=str(qa_dir), capture_output=True, check=True)
    xlsx = rep_dir / "order-testcases.xlsx"
    xlsx.write_bytes(b"XLSX")
    ready_tmp = rep_dir / "approved-ready.json"
    ready_tmp.write_text("{}", encoding="utf-8")
    tc_tmp = rep_dir / "order-testcases.json"
    tc_tmp.write_text("{}", encoding="utf-8")
    bak_tmp = qa_dir / ".qa-state-order.json.bak"
    bak_tmp.write_text("{}", encoding="utf-8")
    api_tmp = qa_dir / "scratch" / "api-response-gap1.json"
    api_tmp.parent.mkdir(parents=True, exist_ok=True)
    api_tmp.write_text("{}", encoding="utf-8")
    (qa_dir / ".qa-state-order.json").write_text(
        json.dumps({"module_name": "Order", "current_state": "COMPLETED", "artifacts": {"excel_testcases": "reports/Order/order-testcases.xlsx"}, "test_runs": [{"test_id": "TC-1", "status": "PASSED", "exit_code": 0}]}),
        encoding="utf-8",
    )
    stop_ok = handle_stop_gate({
        "workspacePaths": [str(qa_dir)],
        "artifactDirectoryPath": str(art_dir),
        "conversationId": "conv-1",
        "lastUserInput": "verify order",
        "continuationActive": False,
        "terminationReason": "NO_TOOL_CALL",
    })
    assert stop_ok == {"decision": "allow"}
    assert not ready_tmp.exists()
    assert not tc_tmp.exists()
    assert not bak_tmp.exists()
    assert not api_tmp.exists()
    assert gap_md.exists() and xlsx.exists() and (ev_dir / "s1.png").exists()


def test_pre_read_and_command_guard_blocks_env_after_init(tmp_path):
    """Verify read_file and shell reads of protected .env files are blocked once qa-workspace.json exists."""
    from scripts.antigravity_hook import handle_pre_command_guard, handle_pre_read_guard

    ws = tmp_path / "qa-repo"
    ws.mkdir()

    # Before project init (no qa-workspace.json): fail-open / allowed
    assert handle_pre_read_guard({
        "toolCall": {"name": "read_file", "args": {"Path": str(ws / ".env.local")}},
        "cwd": str(ws),
    })["decision"] == "allow"
    assert handle_pre_command_guard({
        "toolCall": {"name": "run_command", "args": {"CommandLine": "Get-Content .env.local"}},
        "cwd": str(ws),
    })["decision"] == "allow"

    # After project init (qa-workspace.json exists)
    (ws / "qa-workspace.json").write_text(
        json.dumps({"source_root": str(ws), "qa_root": str(ws)}),
        encoding="utf-8",
    )

    for blocked_name in (".env", ".env.local", ".env.staging"):
        res = handle_pre_read_guard({
            "toolCall": {"name": "read_file", "args": {"Path": str(ws / blocked_name)}},
            "cwd": str(ws),
        })
        assert res["decision"] == "deny", f"Expected deny for {blocked_name}"
        assert "[QA Env Read Guard BLOCK]" in res["reason"]

    for allowed_name in (".env.example", ".env.sample", ".env.template", "src/App.tsx"):
        res = handle_pre_read_guard({
            "toolCall": {"name": "read_file", "args": {"Path": str(ws / allowed_name)}},
            "cwd": str(ws),
        })
        assert res["decision"] == "allow", f"Expected allow for {allowed_name}"

    # Read-only block: write_file on .env.local without secret literals remains allowed
    assert handle_pre_tool_guard({
        "toolCall": {"name": "write_file", "args": {"Path": str(ws / ".env.local"), "Content": "BASE_URL=http://localhost:3000\n"}},
        "cwd": str(ws),
    })["decision"] == "allow"

    blocked_cmds = [
        "Get-Content .env.local",
        "cat .env",
        "type .\\.env.local",
        "python -c \"print(open('.env.local').read())\"",
        "node -e \"console.log(require('fs').readFileSync('.env.local','utf8'))\"",
        "qa-agent workspace set-env --dir . --user u; cat .env.local",
    ]
    for cmd in blocked_cmds:
        res = handle_pre_command_guard({
            "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
            "cwd": str(ws),
        })
        assert res["decision"] == "deny", f"Expected deny for command: {cmd}"
        assert "[QA Env Read Guard BLOCK]" in res["reason"]

    allowed_cmds = [
        "Get-Content .env.example",
        "cat .env.sample",
        "Test-Path .env.local",
        "git check-ignore .env.local",
        "qa-agent workspace set-env --dir . --base-url http://localhost:3000",
        "npx playwright test",
    ]
    for cmd in allowed_cmds:
        res = handle_pre_command_guard({
            "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
            "cwd": str(ws),
        })
        assert res["decision"] == "allow", f"Expected allow for command: {cmd}"

    # Subprocess fail-open check for pre-read-guard
    proc = subprocess.run(
        [sys.executable, str(HOOK_SCRIPT), "pre-read-guard"],
        input="{{{invalid-json",
        capture_output=True,
        text=True,
        cwd=str(PROJECT_ROOT),
    )
    assert proc.returncode == 0
    assert json.loads(proc.stdout).get("decision") == "allow"

    # Antigravity IDE tool names: view_file (AbsolutePath), write_to_file, replace_file_content, multi_replace_file_content
    view_res = handle_pre_read_guard({
        "toolCall": {"name": "view_file", "args": {"AbsolutePath": str(ws / ".env.local")}},
        "cwd": str(ws),
    })
    assert view_res["decision"] == "deny"
    assert "[QA Env Read Guard BLOCK]" in view_res["reason"]

    bad_sleep_line = "await page." + "waitForTimeout(500);"
    assert handle_pre_tool_guard({
        "toolCall": {"name": "replace_file_content", "args": {"TargetFile": "tests/specs/a.spec.ts", "ReplacementContent": bad_sleep_line}},
        "cwd": str(ws),
    })["decision"] == "deny"
    assert handle_pre_tool_guard({
        "toolCall": {"name": "multi_replace_file_content", "args": {"TargetFile": "tests/specs/a.spec.ts", "ReplacementChunks": [{"ReplacementContent": bad_sleep_line}]}},
        "cwd": str(ws),
    })["decision"] == "deny"
    assert handle_pre_tool_guard({
        "toolCall": {"name": "write_to_file", "args": {"TargetFile": "tests/specs/no-id.spec.ts", "CodeContent": "test('missing id', async ({ page }) => {\n  await expect(page.getByRole('alert')).toBeVisible();\n});\n"}},
        "cwd": str(ws),
    })["decision"] == "deny"

    # Dual-root copy guard: reading from source_root is allowed; writing into source_root is blocked
    src_dir = tmp_path / "dev-src"
    qa_dir = tmp_path / "qa-dual"
    src_dir.mkdir()
    qa_dir.mkdir()
    (qa_dir / "qa-workspace.json").write_text(
        json.dumps({"source_root": str(src_dir), "qa_root": str(qa_dir)}),
        encoding="utf-8",
    )
    assert handle_pre_command_guard({
        "toolCall": {"name": "run_command", "args": {"CommandLine": f'Copy-Item "{src_dir}/a.ts" "{qa_dir}/scratch/a.ts"'}},
        "cwd": str(qa_dir),
    })["decision"] == "allow"
    assert handle_pre_command_guard({
        "toolCall": {"name": "run_command", "args": {"CommandLine": f'cp "{src_dir}/a.ts" "{qa_dir}/scratch/"'}},
        "cwd": str(qa_dir),
    })["decision"] == "allow"
    assert handle_pre_command_guard({
        "toolCall": {"name": "run_command", "args": {"CommandLine": f'Copy-Item "{qa_dir}/a.ts" -Destination "{src_dir}/a.ts"'}},
        "cwd": str(qa_dir),
    })["decision"] == "deny"
    assert handle_pre_command_guard({
        "toolCall": {"name": "run_command", "args": {"CommandLine": f'cp "{qa_dir}/a.ts" "{src_dir}/a.ts"'}},
        "cwd": str(qa_dir),
    })["decision"] == "deny"

