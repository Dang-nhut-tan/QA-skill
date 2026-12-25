# REQUIREMENT GAP INVESTIGATION & SECURITY GUARD VERIFICATION REPORT
## Module: [Module Name]

> **Generated:** `[YYYY-MM-DD HH:MM:SS]` | **Status:** `RUNTIME_INVESTIGATION` | **Tools:** CodeGraph AST + Playwright Hybrid | **Visual Proof:** [`evidence/`](./evidence/) *(verified via `verify_and_embed_images.py`)*

## 1. EXECUTIVE SUMMARY
* **True Gaps:** `[N]` | **Verified Security Guards:** `[M]` (`PASS`) | **Step 3 Verified:** `[X]` live UI/API, `[Y]` AST-only.

## 2. VERIFIED SECURITY GUARDS & CONSTRAINTS (IF ANY)
| Guard ID | Protected Flow | Code Evidence (AST) | Live Verification | Result |
| :---: | :--- | :--- | :--- | :---: |
| **GUARD-001** | [Blocked unsafe action] | `Symbol: ...` | UI disabled / API `403` | **PASS** |

## 3. CLASSIFICATION OF TRUE GAPs (IF ANY)
*(External benchmark differences without empirical grounds are triaged as Advisory, not active GAP defects.)*

| Issue ID | Classification | Related Flow | Code Evidence & UI | UX Impact | Future Technical Risk | Severity |
| :---: | :--- | :--- | :--- | :--- | :--- | :---: |
| **GAP-001** | [Category] | [Flow] | `path/file.ts#L45-L60` | [Friction] | [Desync/Race/Security] | Critical/Major/Minor |

## 3.5. SIDE-BY-SIDE BENCHMARK & USER FRICTION AUDIT
| Operational Phase | Industry Leader Flow | Current Project Flow | Technical Inadequacy | User Friction & Frustration Point |
| :--- | :--- | :--- | :--- | :--- |
| **1. Data Entry** | Inline validation, draft | [Observed] | [Gap] | [Data loss] |
| **2. Submission** | Disable + idempotency | [Observed] | [Gap] | [Double-submit] |
| **3. Async Wait** | Timeout + retry | [Observed] | [Gap] | [Spinner/freeze] |
| **4. Error Recovery** | Specific message | [Observed] | [Gap] | [Ambiguous fail] |
| **5. Completion** | Receipt + undo | [Observed] | [Gap] | [Lost visibility] |

## 4. DETAILED CLARIFICATION CARDS FOR BA / PO

### [GAP-001]: [Concise Title]
* **Category:** [Defect / Ambiguity / Cross-System / Industry Benchmark Discrepancy & Domain Blindspot] | **Flow:** [Flow] | **Severity:** [Critical / Major / Minor]
* **Code:** `path/file.ts#L45-L60` | **Observed:** [Summary] | **Spec:** [Ref or Unspecified]
* **UX Impact:** [Friction / behavioral trap / trust impact]
* **Future Technical Risk:** [Corruption / race / cascading failure / security]

#### Annotated Visual Evidence & Runtime Proof (`evidence/`)
1. **Bước 1 — Điều kiện:** ![Bước 1](evidence/gap-001-step1-input.png)
2. **Bước 2 — Thao tác:** ![Bước 2](evidence/gap-001-step2-action.png)
3. **Bước 3 — Lỗi *(tùy chọn)*:** ![Bước 3](evidence/gap-001-step3-error.png)
* **Direct API Proof *(Step 3B)*:** `METHOD /api/... -> STATUS | scratch/api-response-gap-001.json`

#### DevTools Diagnostics (Console & Network Logs)
* **Console (`browser_console_messages`):** `[CLEAN | ERRORS_DETECTED]` — `[trace]`
* **Network (`browser_network_requests`):** `[CLEAN | FAILED_REQUESTS_DETECTED]` — `[endpoint, status, redacted body]`

#### Clarification Question & Options
* **Question:** *"[Neutral BA/PO question]"*
* **Option A (Recommended):** [...] | **Option B:** [...] | **Option C:** [...]

## 5. OPTIONAL GATE 1 (BLOCKING AMBIGUITY ONLY)
Pause only for unresolved blocking spec contradictions. Reply `proceed` or `Answer GAP-xxx: Option A`.
