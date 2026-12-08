# REQUIREMENT GAP INVESTIGATION & SECURITY GUARD VERIFICATION REPORT
## Module: [Module Name]

> **Generated:** [YYYY-MM-DD HH:MM:SS] | **Status:** `RUNTIME_INVESTIGATION` *(or `WAITING_FOR_REQUIREMENT_CLARIFICATION` if blocking spec ambiguity)*  
> **Tools:** CodeGraph AST & Playwright Hybrid (`npx playwright cli` Primary + MCP Fallback) | **Spec:** [Doc or Direct AST Audit]  
> **Visual Evidence:** [`evidence/`](./evidence/) *(2–3 red-annotated screenshots embedded below; verified via `qa-agent verify-images <module>-gaps.md` / `verify_and_embed_images.py`)*

## 1. EXECUTIVE SUMMARY
* **Total True Gaps:** `[N]` *(0 if compliant)* | **Total Verified Security Guards:** `[M]` *(PASS — never count as defects)*
* **Step 3 Verification:** `[X]` live-verified with annotated `evidence/` screenshots and/or sanitized API proof; `[Y]` backend-only AST rules.

## 2. VERIFIED SECURITY GUARDS & CONSTRAINTS (IF ANY)
| Guard ID | Protected Flow | Code Evidence (AST) | Live Verification (Playwright / API) | Result |
| :---: | :--- | :--- | :--- | :---: |
| **GUARD-001** | [e.g., Prevent self-approval] | `Symbol: isOwnRequest` | Action button hidden / API 403 | **PASS** |

## 3. CLASSIFICATION OF TRUE GAPs (IF ANY)
*(Record actual contradictions, missing specs causing confusion, or runtime crashes. External benchmark differences without empirical grounds are triaged as Advisory under Improvement Opportunity, BA Clarification, or Residual Risk, not active GAP defects.)*

| Issue ID | Classification | Related Flow | Code Evidence (AST) & UI | UX Impact | Future Technical Risk | Severity |
| :---: | :--- | :--- | :--- | :--- | :--- | :---: |
| **GAP-001** | Requirement Ambiguity / Defect / Cross-System / Industry Benchmark Discrepancy & Domain Blindspot | [Flow] | `path/to/file.ts#L45-L60` | [Operational friction / confusion] | [Race condition / DB desync / security] | Critical / Major / Minor |

*(If zero gaps: `No requirement gaps or defects detected. All business flows comply with system specifications.`)*

## 3.5. SIDE-BY-SIDE BENCHMARK & USER FRICTION AUDIT
*(Compare `industry-benchmark-flows.md` against current module flow)*

| Operational Phase | Industry Leader Flow | Current Project Flow | Technical Inadequacy | User Friction & Frustration Point |
| :--- | :--- | :--- | :--- | :--- |
| **1. Data Entry** | Inline validation, draft preservation | [Observed] | [Missing validation / reset] | [Data loss / rework] |
| **2. Submission** | Disable on click, idempotency key | [Observed] | [No debounce / double submit] | [Double-click duplicate trap] |
| **3. Async Wait** | Progress + timeout + retry | [Observed] | [Unhandled reject / no timeout] | [Infinite spinner / frozen UI] |
| **4. Error Recovery** | Specific actionable message | [Observed] | [Generic error / raw 500] | [Ambiguous failure / dead end] |
| **5. Completion** | Receipt ID + undo/control | [Observed] | [Silent redirect / no trace] | [Loss of state visibility] |

## 4. DETAILED CLARIFICATION CARDS FOR BA / PO

### [GAP-001]: [Concise Issue Title]
* **Category:** [Requirement Ambiguity / Confirmed Defect / Cross-System Inconsistency / Industry Benchmark Discrepancy & Domain Blindspot] | **Flow:** [Flow] | **Severity:** [Critical / Major / Minor]

#### 1. Technical Evidence & Spec Discrepancy
* **Code:** [`path/to/file.ts#L45-L60`](file:///path/to/file.ts#L45-L60) | **Observed:** [Logic summary] | **Spec:** [Citation or Unspecified]

#### 2. UX Impact & Future Technical Risk
* **UX Impact:** [Operational friction, behavioral traps, trust degradation]
* **Future Technical Risk:** [Data corruption/desync, concurrency/race conditions, cascading downstream failures, security/audit liability]

#### 3. Annotated Visual Evidence & Runtime Proof (2–3 Screenshots in `evidence/`)
*(Capture settled UI via `templates/playwright-annotate-helper.js` with red `#dc2626` / orange `#b45309` frames; verify via `qa-agent verify-images <module>-gaps.md` / `verify_and_embed_images.py`.)*

1. **Bước 1 — Điều kiện kích hoạt:** [Mô tả ngắn]  
   ![Bước 1: Thao tác gây lỗi](evidence/gap-001-step1-input.png)
2. **Bước 2 — Thao tác gửi / chuyển trạng thái:** [Mô tả ngắn]  
   ![Bước 2: Trạng thái sau thao tác](evidence/gap-001-step2-action.png)
3. **Bước 3 — Kết quả lỗi quan sát được *(tùy chọn)*:** [Mô tả ngắn]  
   ![Bước 3: Kết quả lỗi quan sát được](evidence/gap-001-step3-error.png)

* **Direct API Proof *(if Step 3B applies)*:** `POST /api/v1/... -> 200 (Expected 400/422) | Full artifact: scratch/api-response-gap-001.json`

#### 4. DevTools Diagnostics (Console & Network Logs)
* **Console (`browser_console_messages`):** `[CLEAN | ERRORS_DETECTED]` — `[trace if any]`
* **Network (`browser_network_requests`):** `[CLEAN | FAILED_REQUESTS_DETECTED]` — `[endpoint, status, sanitized body]`

#### 5. Clarification Question & Options
* **Question:** *"[Neutral question for BA/PO]"*
* **Option A (Recommended):** [Safe UX-friendly fix] | **Option B:** [Keep behavior + clear message] | **Option C:** [Custom policy]

## 5. OPTIONAL GATE 1 (ONLY IF BLOCKING SPEC AMBIGUITY)
> [!NOTE]
> Step 3 proceeds directly to Step 4 (`TESTCASE_GENERATION`) by default. Pause here only for unresolved blocking spec contradictions. Reply **`proceed`** or **`Answer GAP-xxx: Option A`**.
