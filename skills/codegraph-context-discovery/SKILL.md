---
name: codegraph-context-discovery
description: Maps entry points, cycle-safe AST call trees, and non-IT Mermaid flowcharts into module-context.md.
---

# Skill: CodeGraph Context Discovery (Step 1)

## 1. Purpose, Triggers & Inputs
* **Purpose:** Map module structure and dependencies via CodeGraph with cycle-safe bounded traversal, progressive context loading, and explicit completeness reporting.
* **Philosophy:** *Optimize context consumption, never discovery coverage.*
* **Triggers:** Completed `module-intake` / entering `CONTEXT_DISCOVERY`.
* **Inputs:** Target module name, repo path, `.qa-state*.json`, optional entry files/symbols.

## 2. Discovery Ceilings & 5-Level Progressive Loading
* **Controlled Discovery (`DISCOVERY_INCOMPLETE`):** Traverse with cycle-safe BFS (`visited_set`), auto-excluding `node_modules/`, `dist/`, `.git/`, bounded by `max_depth`, `max_nodes`, and process timeout. If a ceiling, parser crash, SQLite lock, or timeout hits, log `discovery_status: TRUNCATED`, list untraversed nodes, and transition to `DISCOVERY_INCOMPLETE` — never falsely declare completion.
* **5-Level Progressive Retrieval (Never dump full graph or monolithic files):**
  * **L1 (Symbol):** Name + file + lines (~10–20t).
  * **L2 (Signature & Types — default):** Parameters, return types, Zod/Yup schemas (~50–100t; covers ~80% of needs).
  * **L3 (Dependencies):** Upstream callers & downstream callees (~100–250t).
  * **L4 (Targeted Snippet):** Specific function block bounded by `MAX_SNIPPET_LINES = 60` (returns `continuation_hint` if longer; snippet truncation does NOT trigger `DISCOVERY_INCOMPLETE`). Fetch only for complex branching, math, security, or error handling.
  * **L5 (Full File):** Explicit exception only.
* **Method Reuse Discovery:** Run batch `qa-agent discover --actions "a1,a2,a3" --repo "<repo_path>" --compact` (or single `qa-agent discover "<action_name>" --repo "<repo_path>"`; defaults to `--level 2`, `--level 4` on demand, deterministic fallback across Page Object dirs) to classify candidates into: `DIRECT_REUSE`, `CONDITIONAL_REUSE`, `NOT_REUSABLE`, `NOT_FOUND`.

## 3. Execution Steps
1. **Incremental Cache:** If `git rev-parse HEAD` / source hashes match `.qa-state*.json` and `reports/<module>/module-context.md` exists, reuse cached context (0 tokens).
2. **Verify & Reuse Fresh Graph:** Reuse the fresh index synced by Step 0 `qa-agent preflight --compact`; run `codegraph sync <repo-path>` only when Step 0 was skipped or commits changed (check `codegraph --version` if missing), then trace chains via `codegraph path "<Entry>" "<Target>"`.
3. **Extract & Tag Facts:** Inspect L2 signatures first (L4 only for high-risk logic) and label every fact: `[CODE-CONFIRMED]`, `[DOC-CONFIRMED]`, `[RUNTIME-CONFIRMED]`, `[INFERRED]`, or `[UNKNOWN]`.
4. **Export `reports/<module>/module-context.md` & Transition:**
   * Success: `qa-agent state step-complete GAP_ANALYSIS --artifact module_context=reports/<module>/module-context.md "Completed CodeGraph context discovery"`.
   * Truncated/blocked: `qa-agent state transition DISCOVERY_INCOMPLETE "<cause & untraversed nodes>"` (confirm with user before proceeding).

## 4. Mandatory Operational Business & Technical Flowchart Specification (Mermaid)
Every `reports/<module>/module-context.md` follows `references/module-context-template.md` (`qa-agent path references/module-context-template.md`) and answers the **Three Golden Questions** upfront in **plain, non-IT Vietnamese**:
1. **Module này dùng để làm gì?** (Business purpose & core capabilities)
2. **Ai dùng?** (User personas, roles, system actors)
3. **Luồng hoạt động ra sao?** (Verified `flowchart TD` Mermaid diagram):
   * **Strict Non-IT Rule (Part 1 Flowchart):** PROHIBIT raw function names (`fetchVouchers()`), constants/flags (`REWARDS_STORE`), HTTP paths/codes (`POST /api/...`, `401`/`500`), or DB columns (`auth.uid()`) inside Part 1 nodes — keep those in **Part 2 (Entry Points & Call Tree)**.
   * **Notation:** Rectangles `[Bước thao tác / xử lý nghiệp vụ]`, Diamonds `{Điều kiện / rẽ nhánh}`, Stadiums `([Bắt đầu / kết thúc])`, and explicit Vietnamese branch labels (`-->|Có / Hợp lệ|`, `-->|Không / Thiếu|`, `-->|Lỗi hệ thống|`).
* **Part 2 Technical Deep-Dive:** Entry points & dependency call tree (with ceilings/status), state transitions, data/validation schemas, security/concurrency/throttling, and exact `file:line` evidence references.
