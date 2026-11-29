# DYNAMIC RISK-BASED COVERAGE (RBC) MATRIX
## Test Suite Scaling Framework Based on Complexity Tiers & Business Risk

> **Architectural Objective:**  
> Eliminate all fixed test count quotas (no forced `5-8`, `10-18`, or `18-30` caps).  
> Use a **Coverage-First, Risk-Tiered ISTQB Model (Option C)**: Test suite volume scales organically from verified requirements, code branches, and confirmed gaps, while **Module Complexity Tiers (Tier S / M / L)** determine **which ISTQB test design techniques are activated**.

---

## 1. MODULE COMPLEXITY TIERS & ISTQB TECHNIQUE ACTIVATION

Test design depth is calibrated against codebase architectural complexity (number of routes, database entities, external dependencies) and business/security criticality:

| Module Complexity Tier | Structural & Business Characteristics | Mandatory ISTQB Techniques Activated | Focus Areas & Soft Reviewability Guardrail |
| :--- | :--- | :--- | :--- |
| **Tier S — Simple** *(Cosmetic / 1-Step Form / Lookup)* | Static displays, simple password reset, basic profile edit, 1-step contact forms, read-only directory lookup. | • Happy Path<br>• **Equivalence Partitioning (EP)** *(Valid / Invalid)*<br>• **Boundary Value Analysis (BVA)** *(`min-1`, `min`, `max`, `max+1`)* | Zero fixed count quota. Strictly prohibit padding with trivial cases. |
| **Tier M — Standard** *(Standard Functional Module)* | Multi-step Checkout/Campaign forms, Profile & Security settings, Search & filtering, Resource booking, File upload, Rate-limiting. | • All Tier S techniques<br>• **State Transition Testing** *(Valid & Invalid transitions, reload/back)*<br>• **Error Guessing / Negative Validation** *(File size/MIME, invalid chars, throttling)* | Zero fixed count quota. Cover every real form constraint and state transition without truncating BVA/EP. |
| **Tier L — Complex / Core** *(Financial / Security / Multi-Role Engine)* | Payment gateways, Billing & invoice engines, Multi-tier approvals, Role/Consent workflows, Session security, Distributed sync. | • All Tier M techniques<br>• **Decision Table Testing** *(Role × State × Business Rule matrix)*<br>• **Concurrency / Race Condition & RBAC Security Boundaries** | Zero fixed count quota. **Soft Guardrail:** If a module exceeds **~40 test cases**, group by sub-flow or suggest splitting into sub-modules at Human Gate 2 — never delete valid risk coverage. |

---

## 2. RISK ASSESSMENT FORMULA

Every test scenario is evaluated using the standard quantitative risk formula:

$$\text{Risk Score} = \text{Impact (1-3)} \times \text{Likelihood (1-3)}$$

### 2.1. Impact Scale (1 to 3):
* **Level 3 (Critical Impact):** Financial loss, sensitive data leak (PII), application crash (HTTP 500), complete business process blockage, account takeover.
* **Level 2 (Moderate Impact):** Calculation discrepancies (leave days, allowances), incorrect redirection, invalid record state persistence, business constraint breach.
* **Level 1 (Minor Impact):** Cosmetic layout shift, minor typo, sub-optimal informational feedback without affecting data flow.

### 2.2. Likelihood / Probability Scale (1 to 3):
* **Level 3 (High Likelihood):** Complex asynchronous transitions, deeply nested conditionals, multi-party integrations (SMS, payment gateways, webhooks), high concurrent traffic.
* **Level 2 (Moderate Likelihood):** Multi-field forms with cross-field validation rules, multi-table JOIN queries.
* **Level 1 (Low Likelihood):** Static UI components, read-only data rendering, simple linear sequential flows.

---

## 3. STRICT SEPARATION: SEVERITY VS. RISK PRIORITY

* **Defect Severity (Column H in Workbook):**  
  Reflects the **technical and business damage if the scenario fails**:
  - `Critical` / `Blocker`: Paralyzes business workflow, crashes system, causes data loss or security breach.
  - `Major`: Produces incorrect calculations, saves invalid state, breaks validation rules.
  - `Minor`: Cosmetic, typographical, or pixel alignment flaws.
  *(Strictly prohibit using Severity as a production test quota!)*

* **Execution Priority (Risk Priority):**
  - **P0 (Critical / Blocker):** Risk Score = 6-9. Mandatory first-run in every CI/CD deployment and release gate.
  - **P1 (High):** Risk Score = 4-5. Must pass before feature release.
  - **P2 (Normal / Low):** Risk Score = 1-3. Executed during periodic regression cycles or when time permits.

---

## 4. AGENT DECISION WORKFLOW

1. **Step 1 (Tier Identification):** Analyze CodeGraph AST metrics (file count, endpoint count, database models, role/state complexity) to classify the target module into Tier S, Tier M, or Tier L.
2. **Step 2 (ISTQB Technique Activation):** Enable the mandatory ISTQB techniques for the identified tier (EP & BVA for Tier S+; State Transition & Error Guessing for Tier M+; Decision Table & Concurrency/RBAC for Tier L).
3. **Step 3 (Coverage-First Design Without Artificial Quotas):**
   * Derive exact test cases from verified requirements, AST branches, and confirmed gaps — never pad trivial cases and never truncate legitimate BVA/EP/Decision Table cases to fit an arbitrary number.
   * If total volume exceeds **~40 test cases**, group by sub-flow or recommend sub-module splitting for readability while preserving 100% coverage and zero duplication.
