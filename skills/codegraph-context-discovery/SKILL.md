---
name: codegraph-context-discovery
description: Maps entry points, cycle-safe AST call trees, and non-IT Mermaid flowcharts into module-context.md.
---

# CodeGraph Context Discovery (Step 1)

Map module structure via CodeGraph with cycle-safe bounded traversal (*optimize context, never discovery coverage*).

## 1. Ceilings & Progressive Loading
* **Bounded Traversal (`DISCOVERY_INCOMPLETE`):** Cycle-safe BFS excluding `node_modules/`, `dist/`, `.git/`, bounded by `max_depth`, `max_nodes`, and timeout. On ceiling/crash/lock/timeout, log `discovery_status: TRUNCATED`, list untraversed nodes, and transition to `DISCOVERY_INCOMPLETE`.
* **5-Level Retrieval:** L1 Symbol (~15t) | **L2 Signature & Types (default, ~50–100t)** | L3 Callers/Callees | L4 Targeted Snippet (`<= 60` lines for math/branching/security/errors) | L5 Full File (exception only).
* **Reuse Discovery:** `qa-agent discover --actions "a1,a2,a3" --repo "<repo_path>" --compact` -> `DIRECT_REUSE`, `CONDITIONAL_REUSE`, `NOT_REUSABLE`, `NOT_FOUND`.

## 2. Execution Steps
1. **Cache:** If `HEAD`/source hashes match `.qa-state*.json` and `reports/<module>/module-context.md` exists, reuse (0 tokens).
2. **Graph:** Reuse Step 0 `preflight` index; run `codegraph sync <repo-path>` only if Step 0 was skipped or commits changed. Trace via `codegraph path "<Entry>" "<Target>"`.
3. **Tag Facts:** Label `[CODE-CONFIRMED]`, `[DOC-CONFIRMED]`, `[RUNTIME-CONFIRMED]`, `[INFERRED]`, or `[UNKNOWN]`.
4. **Export & Transition:** Save `reports/<module>/module-context.md` (template: `qa-agent path references/module-context-template.md`), then run `qa-agent state step-complete GAP_ANALYSIS --artifact module_context=reports/<module>/module-context.md "Completed context discovery"` (or `transition DISCOVERY_INCOMPLETE` if truncated).

## 3. Mandatory Operational Business & Technical Flowchart Specification (Mermaid)
* **Part 1 (Plain Non-IT Vietnamese — 3 Golden Questions):**
  1. **Module này dùng để làm gì?** (Purpose & core capabilities)
  2. **Ai dùng?** (User personas, roles, system actors)
  3. **Luồng hoạt động ra sao?** (`flowchart TD` Mermaid): PROHIBIT raw function names, flags, HTTP paths/codes, or DB columns in Part 1 nodes. Use `[Hành động]`, `{Điều kiện}`, `([Bắt đầu/Kết thúc])` with Vietnamese labels (`-->|Có|`, `-->|Không|`, `-->|Lỗi|`).
* **Part 2 (Technical Deep-Dive):** Entry points & call tree (ceilings/status), state transitions, validation schemas, security/concurrency, and exact `file:line` refs.
