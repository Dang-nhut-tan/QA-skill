# Dynamic Risk-Based Coverage (RBC) Matrix

> **Coverage-First, Risk-Tiered ISTQB Model (Option C):** Zero fixed test count quotas. Test volume scales organically from verified requirements, AST branches, and confirmed gaps; **Complexity Tiers (S / M / L)** govern which ISTQB techniques activate.

## 1. Complexity Tiers & ISTQB Technique Activation

| Tier | Scope | Mandatory ISTQB Techniques | Guardrail |
| :--- | :--- | :--- | :--- |
| **Tier S — Simple** | Static UI, 1-step forms, basic lookup/reset | Happy Path, **Equivalence Partitioning (EP)**, **Boundary Value Analysis (BVA)** (`min-1`, `min`, `max`, `max+1`) | No fixed quota; never pad trivial cases. |
| **Tier M — Standard** | Multi-step forms, search/filter, uploads, booking, rate limits | Tier S + **State Transition Testing** (valid/invalid, reload/back) + **Error Guessing / Negative Validation** | Cover every real form constraint and state transition. |
| **Tier L — Complex / Core** | Payments, billing, multi-tier approval, RBAC/consent, distributed sync | Tier M + **Decision Table Testing** (`Role × State × Rule`) + **Concurrency / Race & RBAC Boundaries** | **Soft Guardrail:** If > ~40 cases, group by sub-flow or suggest splitting at Gate 2 — never drop valid risk coverage. |

## 2. Quantitative Risk Priority
`Risk Score = Impact (1–3) × Likelihood (1–3)`
* **Impact:** `3` = financial loss/PII leak/500/blocked flow; `2` = wrong calculation/state/validation breach; `1` = cosmetic/typo.
* **Likelihood:** `3` = async/nested/3rd-party/high concurrency; `2` = cross-field forms/multi-table joins; `1` = static/linear.
* **Execution Priority:** **P0** (Score 6–9, CI release gate) | **P1** (Score 4–5, pre-release) | **P2** (Score 1–3, periodic regression).
* **Severity (Column H):** Strictly separate from Priority; see `references/severity-guidelines.md`. Never use Severity as a quota.

## 3. Agent Decision Workflow
1. **Classify Tier (S / M / L)** from CodeGraph AST metrics (files, routes, entities, roles/states).
2. **Activate ISTQB Techniques** mandated for that tier.
3. **Derive Cases Organically** from requirements, AST branches, and gaps; group by sub-flow if > ~40 cases.
