---
name: module-intake
description: Intakes QA requests, runs CodeGraph preflight, checks env without secrets, and caches benchmark flows.
---

# Skill: Module Intake (Step 0)

## 1. Purpose, Triggers & Inputs
* **Purpose:** Intake the testing request, convert specs safely, run CodeGraph preflight, check environment config without storing plaintext secrets, cache benchmark/architecture flows, and initialize `.qa-state*.json`.
* **Triggers:** Starting QA for a module or invoked by `workflow-orchestrator`.
* **Inputs:** Target module name (required); optional specs (`.md`/`.pdf`/`.docx`/OpenAPI), staging URL/env config, explicit test focus.

## 2. Step-by-Step Execution
1. **Scope & Spec Conversion (Offline MarkItDown):**
   * Identify module name (record assumptions if ambiguous without blocking).
   * Convert binary specs (`.pdf`, `.xlsx`, `.docx`, `.pptx`) offline via `markitdown "<input>" -o "<output>.md"` (fallback to `pypdf`/`docx2txt` or plain text if unavailable). If > 2,000 tokens, chunk to only the target module's sections; compute SHA-256 hashes for traceability.
2. **Repo & CodeGraph Preflight:**
   * Inspect project stack and run `qa-agent preflight "<repo_path>" --compact` (5-point check + auto `git pull --ff-only` when dual-root `source_root` is clean + CodeGraph sync).
   * Proceed on `READY` (or dual-root degraded AST mode with warning); halt with remediation on `BLOCKED`.
3. **Environment & Zero-Plaintext-Secret Check:**
   * Inspect `.env.example` for key names ONLY — **do NOT `read_file` or print `.env` / `.env.local`** (blocked post-init by `pre-read-guard` / `pre-command-guard`). Rely on `qa-agent state init` (auto-detects non-secret `BASE_URL`/`STAGING_URL`), NEVER persist plaintext passwords/tokens in `.qa-state*.json`, ask the user ONLY for `BASE_URL`/`STAGING_URL`, `TEST_USER`, `TEST_PASSWORD` in gitignored `.env.local` (via `qa-agent workspace set-env`), and auto-detect/fill `API_BASE_URL` & `AUTH_LOGIN_PATH` from `source_root`.
4. **Industry Benchmark & Architecture Cache (Run-Once):**
   * **Mode Exemption:** SKIP completely in **`quick` mode**. In **`standard` mode**, MAY skip for simple internal CRUD screens without payments, RBAC, file uploads, external integrations, or multi-step flows. Mandatory for **`critical`** and complex `standard` workflows.
   * **Cache Check:** Check workspace root for `industry-benchmark-flows.md` (or `system-architecture-flows.md`):
     * **CACHE HIT:** File exists → **SKIP completely** (0 tokens) and reuse.
     * **CACHE MISS:** Author using `qa-agent path references/industry-benchmark-flows-template.md` (and `qa-agent path references/system-architecture-flows-template.md` for global architecture):
       1. **Branch A: Multi-Agent Environment:** Run `search_web` directly in the main thread for quick 1–2 query lookups (0 subagent overhead); dispatch an ephemeral subagent (`Role: "Industry Benchmark Scout"`, `TypeName: "self"`, `Model: "flash"`) via `invoke_subagent` only for broad multi-query domain research, perform **Mandatory Temporary File Cleanup**, and terminate via `manage_subagents(Action="kill", ConversationIds=[subagent_id])`.
       2. **Branch B: Single-Agent Environment:** Run `search_web` sequentially in the main thread, write `industry-benchmark-flows.md`, and perform **Mandatory Temporary File Cleanup**.
       3. **Universal Artifact Guarantee:** Both branches produce the exact same verified `industry-benchmark-flows.md` on disk; never claim subagent dispatch without tool-call evidence. Keep benchmark flows isolated from `module-context.md`.
5. **Initialize State & Summarize:**
   * Run `qa-agent state init "<ModuleName>" --mode "<quick|standard|critical>"` and record discovered paths/metadata.
   * Present a concise intake summary matching the user's language per `rules/AGENTS.md` (schemas/IDs in English). Proceed automatically to Step 1 (`codegraph-context-discovery`).

## 3. Failure Handling
* Invalid repo path → halt and request valid path. Missing specs → proceed using AST as primary source (flag requirements unverified). Missing credentials → fall back to local mock/unauthenticated flows and note staging unverified.
