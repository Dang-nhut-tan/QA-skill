#!/usr/bin/env python3
"""
tests/test_workspace_config.py
Tests for dual-root workspace configuration (`qa-workspace.json`), `qa-agent workspace` CLI,
`source_root` auto-resolution in `discover`/`quick-audit`, and opt-in `PW-006` (`no_comments`).
"""

import json
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_default_workspace_config_without_file(tmp_path):
    from scripts.workspace_config import load_workspace_config

    cfg = load_workspace_config(tmp_path)
    assert cfg["config_path"] is None
    assert cfg["is_dual_root"] is False
    assert Path(cfg["source_root"]) == tmp_path.resolve()
    assert Path(cfg["qa_root"]) == tmp_path.resolve()
    assert cfg["quality_gate"]["no_comments"] is False
    assert cfg["quality_gate"]["disabled_rules"] == []


def test_workspace_cli_init_show_and_force(tmp_path):
    dev_repo = tmp_path / "dev-app"
    qa_repo = tmp_path / "qa-app"
    dev_repo.mkdir()
    qa_repo.mkdir()

    cli_py = str(PROJECT_ROOT / "scripts" / "cli.py")
    res_init = subprocess.run(
        [
            sys.executable,
            cli_py,
            "workspace",
            "init",
            "--source",
            "../dev-app",
            "--no-comments",
            "--write-agents-md",
            "--git-init",
        ],
        cwd=str(qa_repo),
        capture_output=True,
        text=True,
        check=True,
    )
    assert "[OK]" in res_init.stdout
    assert "Dual-Root Active  : True" in res_init.stdout
    assert (qa_repo / "qa-workspace.json").is_file()
    assert (qa_repo / ".git").is_dir()
    assert "node_modules/" in (qa_repo / ".gitignore").read_text(encoding="utf-8")
    agents_text = (qa_repo / "AGENTS.md").read_text(encoding="utf-8")
    assert "READ-ONLY" in agents_text and "../dev-app" in agents_text

    # Second init without --force fails cleanly
    res_dup = subprocess.run(
        [sys.executable, cli_py, "workspace", "init", "--source", "../dev-app"],
        cwd=str(qa_repo),
        capture_output=True,
        text=True,
    )
    assert res_dup.returncode == 1

    # With --force succeeds
    subprocess.run(
        [sys.executable, cli_py, "workspace", "init", "--source", "../dev-app", "--no-comments", "--force"],
        cwd=str(qa_repo),
        capture_output=True,
        text=True,
        check=True,
    )

    # Show resolves upward from nested subdirectory
    nested = qa_repo / "tests" / "specs"
    nested.mkdir(parents=True)
    res_show = subprocess.run(
        [sys.executable, cli_py, "workspace", "show", "--json"],
        cwd=str(nested),
        capture_output=True,
        text=True,
        check=True,
    )
    shown = json.loads(res_show.stdout)
    assert shown["is_dual_root"] is True
    assert shown["source_root_exists"] is True
    assert Path(shown["source_root"]) == dev_repo.resolve()
    assert Path(shown["qa_root"]) == qa_repo.resolve()
    assert shown["quality_gate"]["no_comments"] is True


def test_resolve_source_root_and_discover_dual_root(tmp_path):
    from scripts.workspace_config import resolve_source_root

    qa_repo = tmp_path / "stalent-qa"
    qa_repo.mkdir()
    eval_app = PROJECT_ROOT / "evals" / "voucher-mini-app"
    cli_py = str(PROJECT_ROOT / "scripts" / "cli.py")

    subprocess.run(
        [sys.executable, cli_py, "workspace", "init", "--source", str(eval_app)],
        cwd=str(qa_repo),
        capture_output=True,
        text=True,
        check=True,
    )

    assert resolve_source_root(None, qa_repo) == eval_app.resolve()
    override_dir = tmp_path / "override-repo"
    assert resolve_source_root(str(override_dir), qa_repo) == override_dir.resolve()

    # Running `qa-agent discover` from isolated qa_repo WITHOUT `--repo` reads eval_app automatically
    res_disc = subprocess.run(
        [sys.executable, cli_py, "discover", "handleRedeem", "--scope", "public", "--json"],
        cwd=str(qa_repo),
        capture_output=True,
        text=True,
        check=True,
    )
    assert "handleRedeem" in res_disc.stdout
    assert "app.js" in res_disc.stdout


def test_find_js_ts_comment_lines_edges():
    from scripts.workspace_config import find_js_ts_comment_lines

    sample = "\n".join([
        "// @ts-check",
        "const url = 'https://staging.example.com/login';",
        'const path = "http://localhost:3000//health";',
        "const tmpl = `https://example.com/${id}//edit`;",
        "const reUrl = /https?:\\/\\/example\\.com\\/.*/i;",
        "const ratio = a / b; const y = c / d;",
        "// full line comment",
        "await page.goto(url); // trailing inline comment",
        "/* single line block */",
        "/* multi",
        "   line block */",
        "// eslint-disable-next-line no-console",
    ])

    hits_default = find_js_ts_comment_lines(sample, allow_directives=True)
    assert [ln for ln, _ in hits_default] == [7, 8, 9, 10]

    hits_strict = find_js_ts_comment_lines(sample, allow_directives=False)
    assert [ln for ln, _ in hits_strict] == [1, 7, 8, 9, 10, 12]


def test_lint_file_pw006_and_non_disableable_sec001(tmp_path):
    from scripts.lint_test_code import lint_file

    qa_repo = tmp_path / "qa-no-comments"
    specs_dir = qa_repo / "tests" / "specs"
    specs_dir.mkdir(parents=True)
    spec_file = specs_dir / "login.spec.ts"
    token_literal = "ghp_" + "AbCdEfGhIjKlMnOpQrStUvWxYz123456"
    secret_line = "  const " + "api_key" + " = '" + token_literal + "';\n"
    spec_file.write_text(
        "import { test, expect } from '@playwright/test';\n"
        "// invalid prose comment\n"
        "test('TC-LOGIN-001: visits login page', async ({ page }) => {\n"
        "  const url = 'https://staging.example.com/login';\n"
        f"{secret_line}"
        "  await page.goto(url);\n"
        "  await expect(page.getByRole('heading')).toBeVisible();\n"
        "});\n",
        encoding="utf-8",
    )

    # Without qa-workspace.json, comments are allowed and only SEC-001 fires
    default_violations = lint_file(spec_file)
    assert all(getattr(v, "rule_id", "") != "PW-006" for v in default_violations)
    assert any(getattr(v, "rule_id", "") == "SEC-001" for v in default_violations)

    # Enable no_comments and attempt to disable SEC-001 (must be ignored) and PW-005 (allowed)
    (qa_repo / "qa-workspace.json").write_text(
        json.dumps({
            "version": 1,
            "source_root": str(tmp_path),
            "qa_root": ".",
            "quality_gate": {
                "no_comments": True,
                "allow_comment_directives": True,
                "disabled_rules": ["SEC-001", "PW-005"],
            },
        }),
        encoding="utf-8",
    )

    strict_violations = lint_file(spec_file)
    rule_ids = {getattr(v, "rule_id", "") for v in strict_violations}
    assert "PW-006" in rule_ids
    assert "SEC-001" in rule_ids  # Security rules cannot be disabled
    pw006_lines = [v[0] for v in strict_violations if getattr(v, "rule_id", "") == "PW-006"]
    assert pw006_lines == [2]  # Does not flag https:// on line 4


def test_antigravity_hook_respects_dual_root_and_no_comments(tmp_path):
    from scripts.antigravity_hook import handle_pre_tool_guard, handle_session_start

    # Default temp dir with no qa-workspace.json and no checkpoints stays silent
    assert handle_session_start({"cwd": str(tmp_path)}) == {}

    dev_repo = tmp_path / "dev"
    qa_repo = tmp_path / "qa"
    dev_repo.mkdir()
    qa_repo.mkdir()
    (qa_repo / "qa-workspace.json").write_text(
        json.dumps({
            "version": 1,
            "source_root": "../dev",
            "qa_root": ".",
            "quality_gate": {"no_comments": True, "allow_comment_directives": True},
        }),
        encoding="utf-8",
    )

    start_out = handle_session_start({"cwd": str(qa_repo)})
    injected = start_out["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "[QA Workspace Dual-Root]" in injected
    assert "no_comments=True" in injected

    # Write into a not-yet-existing nested path under qa_repo with a comment -> denied
    new_spec = str(qa_repo / "tests" / "specs" / "voucher.spec.ts")
    res_comment = handle_pre_tool_guard({
        "cwd": str(qa_repo),
        "toolCall": {
            "args": {
                "Path": new_spec,
                "Content": "// bad comment\nawait expect(page.getByText('OK')).toBeVisible();\n",
            }
        },
    })
    assert res_comment["decision"] == "deny"
    assert "PW-006" in res_comment["reason"]

    # Multi-edit payload (`Edits`) with comment -> denied
    res_edits = handle_pre_tool_guard({
        "cwd": str(qa_repo),
        "toolCall": {
            "args": {
                "Path": new_spec,
                "Edits": [{"Target": "x", "Replacement": "/* multi edit comment */"}],
            }
        },
    })
    assert res_edits["decision"] == "deny"
    assert "PW-006" in res_edits["reason"]

    # Clean Playwright with https:// URL literal -> allowed
    res_clean = handle_pre_tool_guard({
        "cwd": str(qa_repo),
        "toolCall": {
            "args": {
                "Path": new_spec,
                "Content": "const baseUrl = 'https://staging.example.com';\nawait page.goto(baseUrl);\n",
            }
        },
    })
    assert res_clean["decision"] == "allow"

    # Writes/edits targeting read-only source_root (non-test or test, relative or absolute) MUST be denied
    res_dev_rel = handle_pre_tool_guard({
        "cwd": str(qa_repo),
        "toolCall": {
            "args": {
                "Path": "../dev/src/order.ts",
                "Content": "export const ok = true;\n",
            }
        },
    })
    assert res_dev_rel["decision"] == "deny"
    assert "Dual-Root Read-Only" in res_dev_rel["reason"]

    res_dev_abs = handle_pre_tool_guard({
        "cwd": str(qa_repo),
        "toolCall": {
            "args": {
                "Path": str(dev_repo / "tests" / "hack.spec.ts"),
                "Content": "await expect(page.getByText('OK')).toBeVisible();\n",
            }
        },
    })
    assert res_dev_abs["decision"] == "deny"
    assert "Dual-Root Read-Only" in res_dev_abs["reason"]


def test_py003_non_disableable_and_qa_root_resolution(tmp_path, monkeypatch):
    from scripts.lint_test_code import lint_file
    from scripts.quality_gate import get_workspace_root
    from scripts.state_manager import WorkflowStateManager

    dev_repo = tmp_path / "dev-src"
    qa_repo = tmp_path / "qa-root"
    nested = qa_repo / "tests" / "specs"
    dev_repo.mkdir()
    nested.mkdir(parents=True)

    (qa_repo / "qa-workspace.json").write_text(
        json.dumps({
            "version": 1,
            "source_root": "../dev-src",
            "qa_root": ".",
            "quality_gate": {"disabled_rules": ["PY-003", "SEC-002"]},
        }),
        encoding="utf-8",
    )

    py_file = nested / "helper.py"
    py_file.write_text("x = " + "eval" + "('1+1')\n", encoding="utf-8")
    violations = lint_file(py_file)
    assert any(getattr(v, "rule_id", "") == "PY-003" for v in violations)

    monkeypatch.chdir(nested)
    assert get_workspace_root() == qa_repo.resolve()
    mgr = WorkflowStateManager(module_name="auth")
    assert mgr.workspace_root == qa_repo.resolve()


def test_codegraph_dev_only_exclude_and_quick_audit_uses_source_root(tmp_path, monkeypatch):
    from scripts.codegraph_preflight import CodeGraphPreflight
    from scripts.quick_audit import FastTrackQAAuditor
    from scripts.workspace_config import ensure_git_info_exclude

    dev_repo = tmp_path / "dev-app"
    qa_repo = tmp_path / "qa-app"
    (dev_repo / ".git" / "info").mkdir(parents=True)
    (dev_repo / "src").mkdir(parents=True)
    (dev_repo / "package.json").write_text('{"name": "dev-app"}\n', encoding="utf-8")
    target_ts = dev_repo / "src" / "voucher.ts"
    target_ts.write_text("export async function redeemVoucher(code: string) { return code.length > 0; }\n", encoding="utf-8")
    qa_repo.mkdir()

    (qa_repo / "qa-workspace.json").write_text(
        json.dumps({"version": 1, "source_root": "../dev-app", "qa_root": "."}),
        encoding="utf-8",
    )

    # ensure_git_info_exclude is idempotent and leaves .gitignore untouched
    assert ensure_git_info_exclude(dev_repo, ".codegraph/") is True
    assert ensure_git_info_exclude(dev_repo, ".codegraph/") is True
    exclude_lines = (dev_repo / ".git" / "info" / "exclude").read_text(encoding="utf-8").splitlines()
    assert exclude_lines.count(".codegraph/") == 1
    assert not (dev_repo / ".gitignore").exists()

    # Read-only source_root in dual-root triggers graceful FALLBACK_AST_ONLY instead of crashing
    monkeypatch.chdir(qa_repo)
    pf = CodeGraphPreflight(dev_repo)
    monkeypatch.setattr("scripts.codegraph_preflight.os.access", lambda p, mode: False)
    ok_repo, _ = pf.check_repo_validity()
    assert ok_repo is True
    assert pf.results["read_only_fallback"] is True
    pf.results["cli_available"] = True
    assert pf._finalize()["status"] == "FALLBACK_AST_ONLY"

    # FastTrackQAAuditor uses source_root (NOT PROJECT_ROOT) in dual-root mode
    auditor = FastTrackQAAuditor(workspace_root=qa_repo, module_name="voucher")
    auditor.state_mgr.init_state("voucher", {"root": str(qa_repo)}, execution_mode="quick")
    auditor._step_1_targeted_code_discovery("src", "redeemVoucher", None, depth=1)
    assert auditor.discovery_complete is True
    assert auditor.discovery_metadata["symbols_count"] >= 1
    assert Path(auditor.discovery_metadata["file"]) == target_ts.resolve()


def test_workspace_init_write_ci_and_preserve_existing_workflow(tmp_path):
    import yaml

    template_path = PROJECT_ROOT / "templates" / "github-actions-playwright.yml"
    template_text = template_path.read_text(encoding="utf-8")
    parsed_tpl = yaml.safe_load(template_text)
    assert isinstance(parsed_tpl, dict)
    triggers = parsed_tpl.get("on") if "on" in parsed_tpl else parsed_tpl.get(True)
    assert isinstance(triggers, dict)
    assert "pull_request" in triggers
    assert "workflow_dispatch" in triggers
    assert "qa-gate-and-e2e" in parsed_tpl.get("jobs", {})
    assert "qa-agent quality-gate --compact" in template_text
    assert "npx playwright test" in template_text
    assert "actions/upload-artifact@v4" in template_text
    assert "gh run view" in template_text

    dev_repo = tmp_path / "dev-app"
    dev_repo.mkdir()
    cli_py = str(PROJECT_ROOT / "scripts" / "cli.py")

    # 1. Opt-in: without --write-ci, no workflow file is created
    qa_no_ci = tmp_path / "qa-no-ci"
    qa_no_ci.mkdir()
    subprocess.run(
        [sys.executable, cli_py, "workspace", "init", "--source", "../dev-app"],
        cwd=str(qa_no_ci),
        capture_output=True,
        text=True,
        check=True,
    )
    assert not (qa_no_ci / ".github" / "workflows" / "playwright.yml").exists()
    res_no_ci = subprocess.run(
        [sys.executable, cli_py, "workspace", "show", "--json"],
        cwd=str(qa_no_ci),
        capture_output=True,
        text=True,
        check=True,
    )
    shown_no_ci = json.loads(res_no_ci.stdout)
    assert shown_no_ci["has_github_ci"] is False
    assert shown_no_ci["github_workflows"] == []

    # 2. With --write-ci on clean repo, generates .github/workflows/playwright.yml inside qa_root only
    qa_with_ci = tmp_path / "qa-with-ci"
    qa_with_ci.mkdir()
    res_init_ci = subprocess.run(
        [sys.executable, cli_py, "workspace", "init", "--source", "../dev-app", "--write-ci"],
        cwd=str(qa_with_ci),
        capture_output=True,
        text=True,
        check=True,
    )
    generated_ci = qa_with_ci / ".github" / "workflows" / "playwright.yml"
    assert generated_ci.is_file()
    assert not (dev_repo / ".github").exists()
    assert "GitHub Actions CI : .github/workflows/playwright.yml" in res_init_ci.stdout
    assert isinstance(yaml.safe_load(generated_ci.read_text(encoding="utf-8")), dict)

    res_show_ci = subprocess.run(
        [sys.executable, cli_py, "workspace", "show", "--json"],
        cwd=str(qa_with_ci),
        capture_output=True,
        text=True,
        check=True,
    )
    shown_ci = json.loads(res_show_ci.stdout)
    assert shown_ci["has_github_ci"] is True
    assert shown_ci["github_workflows"] == [".github/workflows/playwright.yml"]

    # 3. Existing workflow is preserved without creating a duplicate playwright.yml (without --force)
    qa_existing_ci = tmp_path / "qa-existing-ci"
    workflows_dir = qa_existing_ci / ".github" / "workflows"
    workflows_dir.mkdir(parents=True)
    custom_ci = workflows_dir / "custom-ci.yml"
    sentinel = "name: Existing Custom CI\non: [push]\n"
    custom_ci.write_text(sentinel, encoding="utf-8")

    subprocess.run(
        [sys.executable, cli_py, "workspace", "init", "--source", "../dev-app", "--write-ci"],
        cwd=str(qa_existing_ci),
        capture_output=True,
        text=True,
        check=True,
    )
    assert custom_ci.read_text(encoding="utf-8") == sentinel
    assert not (workflows_dir / "playwright.yml").exists()

    res_existing_show = subprocess.run(
        [sys.executable, cli_py, "workspace", "show", "--json"],
        cwd=str(qa_existing_ci),
        capture_output=True,
        text=True,
        check=True,
    )
    shown_existing = json.loads(res_existing_show.stdout)
    assert shown_existing["has_github_ci"] is True
    assert shown_existing["github_workflows"] == [".github/workflows/custom-ci.yml"]

    init_skill = (PROJECT_ROOT / "skills" / "init-project" / "SKILL.md").read_text(encoding="utf-8")
    assert "ask_question" in init_skill
    assert "--write-ci" in init_skill


def test_workspace_init_write_env_and_set_env_security(tmp_path):
    dev_repo = tmp_path / "dev-app"
    dev_repo.mkdir()
    cli_py = str(PROJECT_ROOT / "scripts" / "cli.py")

    # 1. --write-env without --git-init still creates/hardens .gitignore while preserving custom lines
    qa_no_git = tmp_path / "qa-no-git"
    qa_no_git.mkdir()
    (qa_no_git / ".gitignore").write_text("custom-temp/\n", encoding="utf-8")
    subprocess.run(
        [sys.executable, cli_py, "workspace", "init", "--source", "../dev-app", "--write-env"],
        cwd=str(qa_no_git),
        capture_output=True,
        text=True,
        check=True,
    )
    gi_text = (qa_no_git / ".gitignore").read_text(encoding="utf-8")
    assert "custom-temp/" in gi_text
    assert ".env.*" in gi_text
    assert "!.env.example" in gi_text
    assert (qa_no_git / ".env.example").is_file()
    assert (qa_no_git / ".env.local").is_file()

    show_no_git = json.loads(
        subprocess.run(
            [sys.executable, cli_py, "workspace", "show", "--json"],
            cwd=str(qa_no_git),
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )
    assert show_no_git["has_env_example"] is True
    assert show_no_git["has_env_local"] is True
    assert show_no_git["env_local_configured"] is False
    assert show_no_git["env_gitignored"] is True

    # 2. --git-init --write-env installs pre-commit hook, updates .git/info/exclude, and ignores .env.local
    qa_git = tmp_path / "qa-git"
    qa_git.mkdir()
    subprocess.run(
        [sys.executable, cli_py, "workspace", "init", "--source", "../dev-app", "--git-init", "--write-env"],
        cwd=str(qa_git),
        capture_output=True,
        text=True,
        check=True,
    )
    assert (qa_git / ".git" / "hooks" / "pre-commit").is_file()
    exclude_text = (qa_git / ".git" / "info" / "exclude").read_text(encoding="utf-8")
    assert ".env.local" in exclude_text
    assert "playwright/.auth/" in exclude_text
    ignore_chk = subprocess.run(["git", "check-ignore", "-q", ".env.local"], cwd=str(qa_git))
    assert ignore_chk.returncode == 0

    # 3. set-env writes credentials via stdin without echoing secret and flips env_local_configured=True
    pw_input = "QaLocal" + "Pass!2026"
    res_set = subprocess.run(
        [
            sys.executable,
            cli_py,
            "workspace",
            "set-env",
            "--base-url",
            "http://localhost:5173",
            "--api-url",
            "http://localhost:3001",
            "--login-path",
            "/login",
            "--user",
            "qa_admin",
            "--password-stdin",
        ],
        cwd=str(qa_git),
        input=pw_input + "\n",
        capture_output=True,
        text=True,
        check=True,
    )
    assert pw_input not in res_set.stdout
    assert pw_input not in res_set.stderr
    assert "Git ignore verified: True" in res_set.stdout
    env_local_text = (qa_git / ".env.local").read_text(encoding="utf-8")
    assert "BASE_URL=http://localhost:5173" in env_local_text
    assert "API_BASE_URL=http://localhost:3001" in env_local_text
    assert "AUTH_LOGIN_PATH=/login" in env_local_text
    assert "TEST_USER=qa_admin" in env_local_text
    assert f"TEST_PASSWORD={pw_input}" in env_local_text

    show_cfg = json.loads(
        subprocess.run(
            [sys.executable, cli_py, "workspace", "show", "--json"],
            cwd=str(qa_git),
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )
    assert show_cfg["env_local_configured"] is True

    # Production URL blocked by QA-005 unless --allow-production
    res_prod_block = subprocess.run(
        [sys.executable, cli_py, "workspace", "set-env", "--base-url", "https://app.company.com"],
        cwd=str(qa_git),
        capture_output=True,
        text=True,
    )
    assert res_prod_block.returncode == 1
    assert "QA-005" in res_prod_block.stderr

    res_prod_allow = subprocess.run(
        [
            sys.executable,
            cli_py,
            "workspace",
            "set-env",
            "--staging-url",
            "https://app.company.com",
            "--allow-production",
        ],
        cwd=str(qa_git),
        capture_output=True,
        text=True,
    )
    assert res_prod_allow.returncode == 0

    # 4. Force-tracking .env.local triggers set-env error and quality-gate SEC-003 BLOCK
    subprocess.run(["git", "add", "-f", ".env.local"], cwd=str(qa_git), check=True)
    res_tracked = subprocess.run(
        [sys.executable, cli_py, "workspace", "set-env", "--user", "qa_admin2"],
        cwd=str(qa_git),
        capture_output=True,
        text=True,
    )
    assert res_tracked.returncode == 1
    assert "tracked in git" in res_tracked.stderr

    res_qg_env = subprocess.run(
        [sys.executable, cli_py, "quality-gate", "--staged", "--compact"],
        cwd=str(qa_git),
        capture_output=True,
        text=True,
    )
    assert res_qg_env.returncode == 1
    assert "SEC-003" in res_qg_env.stdout

    # Stage playwright/.auth/user.json -> also blocked by SEC-003
    subprocess.run(["git", "rm", "--cached", "-f", ".env.local"], cwd=str(qa_git), check=True)
    auth_file = qa_git / "playwright" / ".auth" / "user.json"
    auth_file.parent.mkdir(parents=True, exist_ok=True)
    auth_file.write_text('{"cookies": []}\n', encoding="utf-8")
    subprocess.run(["git", "add", "-f", "playwright/.auth/user.json"], cwd=str(qa_git), check=True)
    res_qg_auth = subprocess.run(
        [sys.executable, cli_py, "quality-gate", "--staged", "--compact"],
        cwd=str(qa_git),
        capture_output=True,
        text=True,
    )
    assert res_qg_auth.returncode == 1
    assert "SEC-003" in res_qg_auth.stdout

    # Unstage secret files and stage only .env.example -> PASS (exit 0)
    subprocess.run(["git", "rm", "--cached", "-f", "playwright/.auth/user.json"], cwd=str(qa_git), check=True)
    subprocess.run(["git", "add", ".env.example"], cwd=str(qa_git), check=True)
    res_qg_example = subprocess.run(
        [sys.executable, cli_py, "quality-gate", "--staged", "--compact"],
        cwd=str(qa_git),
        capture_output=True,
        text=True,
    )
    assert res_qg_example.returncode == 0

    # 5. init-project SKILL.md documents credential flow
    init_skill = (PROJECT_ROOT / "skills" / "init-project" / "SKILL.md").read_text(encoding="utf-8")
    assert "--write-env" in init_skill
    assert "set-env" in init_skill
    assert ".env.local" in init_skill
    assert "ask_question" in init_skill


def test_ci_workflows_security_hardening():
    import yaml

    # 1. Template CI workflow hardening (CI-01, CI-02, CI-03)
    tpl_path = PROJECT_ROOT / "templates" / "github-actions-playwright.yml"
    tpl_text = tpl_path.read_text(encoding="utf-8")
    parsed_tpl = yaml.safe_load(tpl_text)
    assert isinstance(parsed_tpl, dict)
    assert parsed_tpl.get("permissions") == {"contents": "read"}

    jobs = parsed_tpl.get("jobs", {})
    e2e_job = jobs.get("qa-gate-and-e2e", {})
    checkout_steps = [
        st for st in e2e_job.get("steps", [])
        if str(st.get("uses", "")).startswith("actions/checkout@")
    ]
    assert len(checkout_steps) == 1
    assert checkout_steps[0].get("with", {}).get("persist-credentials") is False

    pr_job = jobs.get("pr-summary", {})
    assert pr_job.get("needs") == ["qa-gate-and-e2e"]
    assert pr_job.get("permissions") == {"pull-requests": "write"}
    pr_script = pr_job["steps"][0]["with"]["script"]
    assert "process.env.QG_OUTCOME" in pr_script
    assert "${{ steps.quality_gate.outcome }}" not in pr_script

    assert "Sanitize Sensitive Auth & Trace Artifacts" in tpl_text
    assert "rm -rf playwright/.auth" in tpl_text
    assert "*trace*.zip" in tpl_text
    assert "retention-days: 7" in tpl_text
    assert "github.event.repository.private == true" in tpl_text
    assert "git ls-files -z" in tpl_text
    assert "SEC-003" in tpl_text

    # 2. Repo CI workflow hardening (CI-03)
    reg_path = PROJECT_ROOT / ".github" / "workflows" / "playwright-regression.yml"
    reg_text = reg_path.read_text(encoding="utf-8")
    parsed_reg = yaml.safe_load(reg_text)
    assert isinstance(parsed_reg, dict)
    assert "Check Tracked Secret Files (SEC-003)" in reg_text
    assert "playwright.config.js" in reg_text
    assert "tests/" in reg_text


def test_pre_commit_hook_auto_install_and_cli(tmp_path):
    dev_repo = tmp_path / "dev-app"
    qa_repo = tmp_path / "qa-app"
    dev_repo.mkdir()
    qa_repo.mkdir()
    subprocess.run(["git", "init"], cwd=str(qa_repo), capture_output=True, text=True, check=True)

    cli_py = str(PROJECT_ROOT / "scripts" / "cli.py")
    # 1. init WITHOUT --git-init still installs pre-commit when .git exists
    res_init = subprocess.run(
        [sys.executable, cli_py, "workspace", "init", "--source", str(dev_repo), "--dir", str(qa_repo)],
        capture_output=True,
        text=True,
        check=True,
    )
    hook_file = qa_repo / ".git" / "hooks" / "pre-commit"
    assert hook_file.is_file()
    assert "Pre-commit Hook   : installed" in res_init.stdout

    # 2. Removing hook shows missing; `workspace install-hook` restores it
    hook_file.unlink()
    res_show_missing = subprocess.run(
        [sys.executable, cli_py, "workspace", "show", "--dir", str(qa_repo), "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(res_show_missing.stdout)["has_pre_commit_hook"] is False

    res_install = subprocess.run(
        [sys.executable, cli_py, "workspace", "install-hook", "--dir", str(qa_repo)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "[OK] Installed pre-commit hook" in res_install.stdout
    assert hook_file.is_file()

    res_show_ok = subprocess.run(
        [sys.executable, cli_py, "workspace", "show", "--dir", str(qa_repo), "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(res_show_ok.stdout)["has_pre_commit_hook"] is True


def test_install_playwright_local_and_cli_flags(tmp_path, monkeypatch):
    import shutil
    from scripts.workspace_config import install_playwright_local, main as ws_main

    dev_repo = tmp_path / "dev-pw"
    qa_repo = tmp_path / "qa-pw"
    dev_repo.mkdir()
    qa_repo.mkdir()

    calls = []

    def fake_which(cmd):
        if cmd in ("npm", "npx"):
            return f"/usr/bin/{cmd}"
        return None

    def fake_run(cmd, cwd=None, capture_output=True, text=True, timeout=None):
        calls.append(list(cmd))
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    monkeypatch.setattr(shutil, "which", fake_which)
    monkeypatch.setattr(subprocess, "run", fake_run)

    assert ws_main(["init", "--source", str(dev_repo), "--dir", str(qa_repo), "--install-playwright"]) == 0
    assert any("init" in c and "-y" in c for c in calls)
    assert any("@playwright/test" in c and "dotenv" in c and "typescript" in c and "@types/node" in c for c in calls)
    assert any("chromium" in c for c in calls)

    tsconfig_path = qa_repo / "tsconfig.json"
    assert tsconfig_path.is_file()
    tsconfig_data = json.loads(tsconfig_path.read_text(encoding="utf-8"))
    opts = tsconfig_data["compilerOptions"]
    assert opts["target"] == "ES2022"
    assert opts["module"] == "CommonJS"
    assert opts["esModuleInterop"] is True
    assert opts["strict"] is True
    assert opts["skipLibCheck"] is True
    assert opts["noEmit"] is True
    assert opts["types"] == ["node"]
    assert "moduleResolution" not in opts

    calls.clear()
    ok, _ = install_playwright_local(qa_repo, install_browser=False)
    assert ok is True
    assert not any("chromium" in c for c in calls)


