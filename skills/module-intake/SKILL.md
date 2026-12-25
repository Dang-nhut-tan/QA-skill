---
name: module-intake
description: Intakes QA requests, runs CodeGraph preflight, checks env without secrets, and caches benchmark flows.
---

# Module Intake (Step 0)

Intake request, convert specs offline, run preflight/init, check env safely, and cache benchmark/architecture flows. Rules follow `rules/AGENTS.md`.

## Execution Steps
1. **Scope & Spec Conversion:** Identify module name; convert binary specs (`.pdf`/`.xlsx`/`.docx`/`.pptx`) via `markitdown "<in>" -o "<out>.md"` (fallback: `pypdf`/`docx2txt`). Chunk sections > 2,000 tokens and compute SHA-256.
2. **Preflight + Init (1-Turn Recommended):**
   ```powershell
   qa-agent preflight "<repo_path>" --init-module "<ModuleName>" --mode "<quick|standard|critical>" --compact
   ```
   *(Auto `git pull --ff-only` when dual-root `source_root` is clean + CodeGraph sync + `state init` + benchmark cache check. Optional `--scan-target <rel_path>` runs Step 2 hotspot pre-scan too. Proceed on `READY` or `FALLBACK_AST_ONLY`; halt on `BLOCKED`. Fallback: run `qa-agent preflight --compact` and `qa-agent state init "<ModuleName>" --mode "<mode>"` separately.)*
3. **Environment (No Secret Reads):** Inspect `.env.example` keys ONLY — **do NOT `read_file` or print `.env`/`.env.local`** (blocked post-init by Hook). Ask user only for `BASE_URL`/`STAGING_URL`, `TEST_USER`, `TEST_PASSWORD` via `qa-agent workspace set-env`; auto-detect `API_BASE_URL` & `AUTH_LOGIN_PATH` from `source_root`.
4. **Benchmark & Architecture Cache (Run-Once):**
   * Skip completely in **`quick`** mode; optional for simple internal **CRUD** screens in `standard`; mandatory for `critical` and complex flows.
   * **CACHE HIT:** `industry-benchmark-flows.md` (or `system-architecture-flows.md`) exists -> **SKIP (0 tokens)** and reuse.
   * **CACHE MISS:** Use `qa-agent path references/industry-benchmark-flows-template.md` (`references/system-architecture-flows-template.md` for global architecture):
     * **Branch A: Multi-Agent Environment:** Use `search_web` directly for 1–2 quick queries; dispatch ephemeral subagent (`Role: "Industry Benchmark Scout"`, `TypeName: "self"`, `Model: "flash"`) via `invoke_subagent` only for broad research, do **Mandatory Temporary File Cleanup**, then `manage_subagents(Action="kill", ConversationIds=[id])`.
     * **Branch B: Single-Agent Environment:** Run `search_web` sequentially in main thread, write `industry-benchmark-flows.md`, and run **Mandatory Temporary File Cleanup**.
     * **Universal Artifact Guarantee:** Both branches produce identical `industry-benchmark-flows.md` isolated from `module-context.md`; never claim subagent dispatch without tool evidence.
5. **Summarize & Proceed:** Print concise Vietnamese intake summary and move to Step 1 (`codegraph-context-discovery`).

## Failure Handling
Invalid repo -> halt. Missing specs -> AST-only (flag unverified). Missing creds -> local mock/unauth note.
