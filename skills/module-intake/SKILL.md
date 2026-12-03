---
name: module-intake
description: Intakes testing requests, runs CodeGraph preflight, checks env safely without storing secrets, and caches benchmark flows; use when starting QA.
---

# Skill: Module Intake (Step 0)

## 1. Description & Trigger Conditions
* **Purpose:** Intake the user's testing request, assess repository context, inspect existing documentation, verify environment configuration safely without storing plaintext secrets, and initialize workflow tracking in `.qa-state.json`.
* **Triggers:**
  * User requests testing for a feature or module (e.g., *"Test the Login module"*, *"Analyze and test Checkout"*, *"Create test cases for User Settings"*).
  * Direct invocation by `workflow-orchestrator`.

## 2. Inputs
* **Required:**
  * Target module name or description.
* **Optional:**
  * Requirement documents (`.md`, `.pdf`, `.docx`, Swagger/OpenAPI specs).
  * Staging URL and test account metadata (via `.env.local` or runtime environment variables).
  * Explicit test focus (e.g., negative tests, security edge cases).

## 3. Prerequisites
* Current workspace or repository is accessible.
* Python 3 and basic shell tools available.

## 4. Step-by-Step Execution Instructions
1. **Identify Module & Scope:**
   * Extract the exact target module name.
   * If the user's request is ambiguous, record initial assumptions without blocking execution.
2. **Scan & Convert Available Documentation (Microsoft MarkItDown):**
   * Check project directories (e.g., `docs/`, `specs/`, root files) or user-provided files for specifications.
   * **On-Demand Preprocessing via Offline MarkItDown CLI & Section Chunking:**
     * If the input file is a binary format like **PDF (`.pdf`), Excel (`.xlsx`, `.xls`), Word (`.docx`), or PPTX**:
       Execute MarkItDown offline via CLI (0 token runtime, no MCP overhead):
       `markitdown "<input_file>" -o "<output_file>.md"`
     * **Graceful Fallback:** If `markitdown` CLI is missing or throws an error on the current environment, fallback to direct text/markdown reading or standard Python extraction (`python -c "import pypdf..."` / `docx2txt`) to ensure the intake flow never breaks.
     * **Section Chunking & Token Cap Rule:** If the converted document exceeds 2,000 tokens, apply section-level chunking to extract ONLY the specific module requirements relevant to the current test scope. Never inject raw monolithic multi-page documents into subsequent LLM prompts.
     * Use the extracted, scoped text specification for CodeGraph ingestion and Step 2 Gap Analysis.
   * Record paths and compute SHA-256 hashes of input and converted documents for traceability.
3. **Inspect Repository Environment & CodeGraph Preflight:**
   * Determine project structure (root directory, language, package manager).
   * Check tool availability: `codegraph`, `python`, `node`, `playwright`.
   * **Mandatory CodeGraph Preflight Check (Auto-Recovery & Health Check):**
     * Execute preflight validation script:
       `qa-agent preflight "<repo_path>"`
     * Script performs 5-point verification:
       1. CodeGraph CLI availability (`codegraph --version`).
       2. Target repository validity (detects markers `package.json`, `.git`, `pyproject.toml` and write permissions).
       3. Knowledge graph initialization (detects `.codegraph/codegraph.db`; auto-runs `codegraph init` if missing in valid repos).
       4. Database schema & SQLite integrity check (PRAGMA quick_check, validates `nodes`, `edges`, `files` tables).
       5. Index freshness check (compares git commit hash / file mtime; runs `codegraph sync` if stale).
     * If preflight reports `READY`: proceed to Step 4 and persist preflight metadata in `.qa-state.json`.
     * If preflight reports `BLOCKED` (e.g. invalid repo path, missing node/codegraph environment): log actionable remediation and alert the user.
4. **Proactive Staging & Environment Configuration Check:**
   * Inspect existing project configuration (`.env`, `.env.local`, test fixtures, mock data) for:
     1. Staging Web URL (e.g., staging domain, local dev port).
     2. Staging test user identifiers and Admin Portal URL.
   * **Security Rule (Zero Plaintext Secrets):**
     - Never persist plaintext passwords, tokens, or sensitive API keys into `.qa-state.json`.
     - Instruct the user to place test secrets in `.env.local` (already gitignored) or provide them as runtime environment variables for Playwright MCP:
       ```text
       To support live browser UI verification (Playwright MCP) and role-based access testing:
       Please configure test credentials in .env.local (or temporary environment variables):
       1. STAGING_URL=<Target Web Application URL>
       2. TEST_USER=<Test Username / Email>
       3. TEST_PASSWORD=<Test Password>
       (Security Note: The system will never store plaintext passwords in .qa-state.json).
       ```
     - Only record non-sensitive environment metadata (e.g., `environment.base_url`, `environment.auth_method`, `environment.has_admin_portal`) in `.qa-state.json`.
5. **External Industry Benchmark & Similar System Flow Discovery (Run-Once Cache Protocol):**
   * **Execution Mode Exemption:**
     - In **`quick` mode** (hotfixes, single bug reproduction, smoke tests), **SKIP benchmark research entirely** to optimize speed and minimize token consumption.
     - In **`standard` mode**, benchmark research MAY be **skipped** for simple internal CRUD screens that do not involve payments, RBAC/permissions, file uploads, external integrations, or multi-step workflows. It remains **mandatory** in **`critical` mode** and complex `standard` workflows.
   * **Purpose:** For `critical` and complex `standard` workflows, prevent local module tunnel vision by researching leading external systems / competitors that implement a similar module or domain (e.g. how mature platforms like Stripe, Shopify, Auth0, Amazon handle similar workflows). Extract standard user journeys, best practices, universal fail-safes (idempotency, timeouts/TTL, auto-compensation, rate limiting), and common anti-patterns.
   * **Idempotent Cache Check (Run ONLY if not already present):**
     - Check if `industry-benchmark-flows.md` (or `system-architecture-flows.md`) exists in the project root or workspace root.
     - **CACHE HIT:** If `industry-benchmark-flows.md` (or `system-architecture-flows.md`) already exists: **SKIP execution completely** (0 token consumption, 0 execution latency). Reuse the existing benchmark flows.
     - **CACHE MISS (Capability-Aware Execution with Sequential Fallback):**
       If `industry-benchmark-flows.md` is missing, check platform capabilities to execute research:
       1. **Branch A: Multi-Agent Environment (Native Tool Available):**
          - If the host platform provides native multi-agent tools (e.g. `invoke_subagent` in Antigravity):
            * Invoke ephemeral subagent (`Role: "Industry Benchmark Scout"`, `TypeName: "self"`, `Model: "flash"`), or execute `search_web` directly in the primary agent when lightweight. Never dispatch read-only subagent types that lack file-write capability to author `industry-benchmark-flows.md`.
            * Scout researches similar mature industry platforms via `search_web` and drafts `industry-benchmark-flows.md` adhering to `references/industry-benchmark-flows-template.md` (`qa-agent path references/industry-benchmark-flows-template.md`).
            * **Mandatory Temporary File Cleanup:** Subagent deletes all temporary scratch scripts or intermediate logs before exit.
            * Parent agent immediately terminates the subagent session via `manage_subagents(Action="kill", ConversationIds=[subagent_id])` (when a subagent was spawned; skip if executed directly in the main thread via `search_web`).
       2. **Branch B: Single-Agent Environment (Standard Sequential Fallback):**
          - If native multi-agent tools are not available (Single-thread fallback) or direct main-thread lookup is preferred:
            * The primary agent executes `search_web` / benchmark research sequentially in the main thread.
            * Directly generates `industry-benchmark-flows.md` following `references/industry-benchmark-flows-template.md` (`qa-agent path references/industry-benchmark-flows-template.md`).
            * **Mandatory Temporary File Cleanup:** Cleans up any scratch files upon completion.
       3. **Universal Artifact Guarantee & Strict Anti-Hallucination:**
          - Both branches MUST produce the exact same verified artifact `industry-benchmark-flows.md` on disk.
          - The agent is STRICTLY PROHIBITED from claiming that a subagent was spawned or terminated without verified platform tool call evidence.
   * **Strict Isolation Rule:** Strictly do NOT place industry benchmark flows or external architecture into `module-context.md`. `industry-benchmark-flows.md` is a standalone artifact reused across gap analysis and testcase design to expose domain blindspots and architectural inadequacies.
6. **Initialize Workflow State:**
   * Invoke `qa-agent state init "<ModuleName>" --mode "<quick|standard|critical>"` to create or reset `.qa-state.json`.
   * Record discovered document paths, repository metadata, environment details, and `industry-benchmark-flows.md` (or `system-architecture-flows.md`) path.

## 5. Expected Outputs
* Initialized `.qa-state.json` with status `INITIALIZED`.
* Standalone reference artifact `industry-benchmark-flows.md` (or `system-architecture-flows.md`) (authored on first run, reused on subsequent runs, when benchmark research is required; omitted when skipped in `quick` or simple CRUD `standard` mode).
* Intake summary report presented in chat:
  * **Language Rule:** Chat communications and intake summary presented to the user must match the user's preferred language per `rules/AGENTS.md` (keep schemas, enums, and technical identifiers in standard English).
  * Details: Target module name, discovered documentation, available testing tools, environment/credentials status, next action transition.

## 6. Failure Handling
* If repository root is invalid or inaccessible: halt and request the correct path.
* If documentation is missing: do NOT halt. Proceed using source code as the primary discovery source, but record that requirements are unverified.
* If user credentials are not provided: fall back to local mock data/test accounts (or unauthenticated flows) and note that external staging was unverified.

## 7. Human Approval Requirements
* None at Step 0. Automatically proceed to `codegraph-context-discovery`.
