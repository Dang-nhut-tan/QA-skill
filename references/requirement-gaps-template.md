# REQUIREMENT GAP INVESTIGATION & SECURITY GUARD VERIFICATION REPORT
## Module: [Module Name]

> **Generated At:** [YYYY-MM-DD HH:MM:SS]  
> **Status:** `RUNTIME_INVESTIGATION` *(or `WAITING_FOR_REQUIREMENT_CLARIFICATION` only if blocking spec ambiguity requires BA/PO sign-off)*  
> **Verification Tools:** CodeGraph AST (Source Code) & Playwright Hybrid (`npx playwright cli` Primary + Playwright MCP Fallback)  
> **Specification Reference:** [Document Name or 'Direct AST Source Code Audit']  
> **Visual Evidence Directory:** [`evidence/`](./evidence/) *(2–3 red-annotated step-by-step screenshots embedded directly below; verified via `qa-agent verify-images <module>-gaps.md`)*

---

## 1. EXECUTIVE SUMMARY & UI VERIFICATION OVERVIEW

* **Total True Gaps Identified:** `[N]` discrepancy items (Subject to BA/PO clarification). If the system is fully compliant, state `0`.
* **Total Verified Security Guards:** `[M]` security / RBAC permission constraints functioning correctly (PASS).
* **Live Verification Status (Step 3):**
  - `[X]` scenarios physically verified live with **2–3 red-annotated screenshots** embedded directly below (`evidence/`) and/or sanitized HTTP API proof.
  - `[Y]` backend-only rules audited via source code AST.
* **Risk Distribution:**
  - Only True GAPs contribute to risk assessment. Verified Security Guards are marked as **PASS** and must never be classified as defects or blockers.

---

## 2. VERIFIED SECURITY GUARDS & CONSTRAINTS (IF ANY)
*(Applicable for access restrictions, self-approval prevention, privilege boundary guards, rate limiters functioning correctly)*

| Guard ID | Protected Business Flow | Source Code Evidence (AST) | Live UI Verification (Playwright) | Safety Assessment |
| :---: | :--- | :--- | :--- | :---: |
| **GUARD-001** | [e.g., Deputy Manager cannot approve requests] | `Symbol: canApprove = false` | Button disabled with explanatory banner | **PASS** |
| **GUARD-002** | [e.g., Prevent self-approval of own requests] | `Symbol: isOwnRequest` | Action buttons completely hidden on personal tab | **PASS** |

---

## 3. CLASSIFICATION OF TRUE GAPs (IF ANY)
*(Recorded only when an actual contradiction occurs: spec forbids but UI allows, spec missing causing confusion, or runtime crash. External benchmark differences without empirical grounds are triaged as Advisory under Improvement Opportunity, BA Clarification, or Residual Risk, not active GAP defects.)*

| Issue ID | Gap Classification | Related Flow | Code Evidence (AST) & UI | UX Impact | Future Technical Risk | Risk Severity |
| :---: | :--- | :--- | :--- | :--- | :--- | :---: |
| **GAP-001** | Requirement Ambiguity | [Affected Flow] | File: `path/to/file.ts#L45-L60` | Operational confusion, missing feedback | Concurrency race condition, DB desync | High / Medium |
| **GAP-002** | Potential Implementation Defect | [Affected Flow] | File: `path/to/service.ts#L102` | Misleading submission status | Security vulnerability, data loss | High |
| **GAP-003** | Architectural / Cross-System Inconsistency | [Cross-Service Flow] | File: `system-architecture-flows.md` & `client.ts` | Missing remote timeout & webhook retry handling | Downstream split-brain, hung workers | High |
| **GAP-004** | Industry Benchmark Discrepancy & Domain Blindspot | [Resource Booking / Checkout Flow] | File: `industry-benchmark-flows.md` vs `orderService.ts` | Silent double-charge on double-click; missing reservation TTL | Race condition, inventory oversell, duplicate billing | Critical |

*(If zero gaps are found, state: `No requirement gaps or defects detected. All business flows comply with system specifications.`)*

---

## 3.5. SIDE-BY-SIDE BENCHMARK & USER FRICTION AUDIT
### (ĐỐI CHIẾU LUỒNG CHUẨN NGÀNH & ĐIỂM GÂY ỨC CHẾ NGƯỜI DÙNG)

*(Bắt buộc đối chiếu trực tiếp giữa luồng chuẩn mực ngành từ `industry-benchmark-flows.md` với luồng thực tế của phân hệ dự án công ty mình)*

| Giai Đoạn Thao Tác (Operational Phase) | Chuẩn Mực Hệ Thống Dẫn Đầu (Industry Leader Flow) | Luồng Thực Tế Dự Án Công Ty Mình (Our Company Project Flow) | Điểm Bất Cập Kỹ Thuật (Technical / Logic Inadequacy) | Điểm Gây Khó Chịu / Ức Chế Cho Người Dùng (User Friction & Frustration Point) |
| :--- | :--- | :--- | :--- | :--- |
| **1. Nhập liệu & Khởi tạo (Data Entry & Initiation)** | Xác thực ngay tại ô (inline validation), tự động lưu nháp (auto-save draft), gợi ý dữ liệu thông minh. | [Mô tả luồng khởi tạo thực tế của dự án] | [Ví dụ: Không validate phía client, reload trang toàn phần] | **Ức chế 1: Mất dữ liệu vừa điền.** Báo lỗi 1 ô là xóa sạch cả form, bắt người dùng nhập lại từ đầu. |
| **2. Gửi yêu cầu & Chuyển trạng thái (Submission & Transit)** | Disable nút submit ngay khi click, gửi kèm Idempotency Key, hiển thị icon loading mượt mà tại nút. | [Mô tả cách xử lý khi bấm nút gửi] | [Ví dụ: Nút vẫn click được bình thường, không debounce] | **Ức chế 2: Bẫy bấm đúp (Double-Click Trap).** Người dùng tưởng nút chưa ăn nên click nhiều lần, sinh đơn trùng lặp hoặc trừ tiền nhiều lần. |
| **3. Chờ xử lý bất đồng bộ (Async Processing / Wait)** | Có thanh tiến trình / bộ đếm thời gian rõ ràng, có timeout tối đa (ví dụ 10s) và nút hủy/thử lại. | [Mô tả cách hệ thống phản hồi khi xử lý lâu] | [Ví dụ: Không bắt Promise reject, không đặt timeout trần] | **Ức chế 3: Treo màn hình / Spinner vô tận.** Màn hình đơ, spinner quay mãi không dừng, không dám F5 vì sợ mất đơn. |
| **4. Thông báo lỗi & Khắc phục (Error Feedback & Recovery)** | Thông báo rõ ràng lý do lỗi và chỉ đích danh thao tác cần sửa để tiếp tục (actionable guidance). | [Mô tả cách ứng dụng hiển thị lỗi] | [Ví dụ: Banner thông báo chung chung 'Có lỗi xảy ra' hoặc văng mã lỗi kỹ thuật 500] | **Ức chế 4: Thông báo mơ hồ hoặc im lặng.** Người dùng không biết tại sao lỗi (do thẻ, do mạng, hay do máy chủ) và không biết phải làm gì tiếp theo. |
| **5. Kết thúc & Hoàn tất (Completion & Control)** | Hiển thị mã biên nhận rõ ràng, có thời gian ân hạn (grace period) cho phép Hủy / Sửa (Undo). | [Mô tả màn hình hoàn tất giao dịch] | [Ví dụ: Điều hướng thẳng về trang chủ mà không có mã xác nhận] | **Ức chế 5: Mất dấu vết & Thiếu quyền kiểm soát.** Không biết đơn đã lưu ở đâu, lỡ bấm nhầm không có nút Undo hoặc hủy. |

---

## 4. DETAILED CLARIFICATION CARDS FOR BA / PO (WITH SCREENSHOT PROOF & DUAL IMPACT)

### [GAP-001]: [Concise Issue Title]
* **Category:** [Requirement Ambiguity / Potential Defect / Missing Documentation / Confirmed Defect / Architectural Cross-System Inconsistency / Industry Benchmark Discrepancy & Domain Blindspot]
* **Related Business Flow:** [Flow Name]
* **Severity:** [Critical/Blocker / Major / Minor]

#### 1. Technical Evidence & Specification Discrepancy
* **Code Location:** [`path/to/file.ts#L45-L60`](file:///path/to/file.ts#L45-L60)
* **Observed Implementation:** [Code snippet or logic summary]
* **Documented Specification:** [Requirement text citation or 'Unspecified in documentation']

#### 2. User Experience (UX) Impact
* **Operational Friction:** [Detailed description: What does the user see or struggle with? Are error messages missing, generic, or misleading?]
* **Behavioral Traps:** [Does the user assume an action succeeded when it silently failed? Risk of accidental duplicate submissions or wrong inputs?]
* **Trust Degradation:** [Does the interface appear unresponsive, broken, or unpolished?]

#### 3. Future Technical Risks & Potential Defects
* **Data Inconsistency & Corruption:** [How will database records become corrupted, orphaned, or desynchronized across tables?]
* **Concurrency & Race Conditions:** [How will this edge case behave under peak concurrent traffic or parallel background workers?]
* **Cascading Downstream Failures:** [How will future reporting, billing, financial ledger, or third-party webhooks break due to dirty data?]
* **Compliance & Security Liabilities:** [Risk of privilege escalation, unauthorized operations, or missing audit trails?]

#### 4. Annotated Visual Evidence & Runtime Proof (2–3 Screenshots in `evidence/`)
*(Embed 2–3 settled step-by-step screenshots captured via `templates/playwright-annotate-helper.js` with red `#dc2626` / orange `#b45309` frames and clear callout text directly here — NO separate bug report file and NO Step 3 repro `.spec.ts` files. Verify all images with `qa-agent verify-images <module>-gaps.md` / `verify_and_embed_images.py`.)*

1. **Bước 1 — Nhập liệu / Điều kiện kích hoạt lỗi:** [Mô tả ngắn gọn thao tác gây lỗi]  
   *(Khung đỏ `#dc2626` khoanh đúng ô nhập liệu / nút bấm kèm nhãn mô tả lỗi)*  
   ![Bước 1: Thao tác gây lỗi](evidence/gap-001-step1-input.png)

2. **Bước 2 — Thực hiện thao tác gửi / chuyển trạng thái:** [Mô tả thao tác bấm nút hoặc phản hồi trung gian]  
   *(Khung cam `#b45309` khoanh trạng thái phản hồi sau thao tác)*  
   ![Bước 2: Trạng thái sau thao tác](evidence/gap-001-step2-action.png)

3. **Bước 3 — Kết quả lỗi thực tế quan sát được (tùy chọn ảnh thứ 3 nếu luồng cần 3 bước):** [Mô tả lỗi xảy ra trên UI hoặc API]  
   *(Khung đỏ `#dc2626` khoanh đúng vùng hiển thị sai / treo / thiếu thông báo lỗi)*  
   ![Bước 3: Kết quả lỗi quan sát được](evidence/gap-001-step3-error.png)

* **Direct API / Backend Proof *(if Step 3B applies)*:**
  ```text
  POST /api/v1/module/action -> 200 OK (Expected: 400/422) | Latency: 145ms
  Payload: {"invalid_field": -999} | Response: {"status": "accepted"}
  Full artifact: scratch/api-response-gap-001.json
  ```

#### 5. DevTools Diagnostics (Console & Network Logs)
* **Console Messages & Runtime Exceptions (`browser_console_messages`):**
  - *Status:* `[ERRORS_DETECTED]` or `[CLEAN - Zero Console Errors]`
  - *Log Trace:*
    ```text
    [error] Uncaught TypeError: Cannot read properties of undefined (reading 'status') at actionHandler.ts:54
    ```
* **Network Traffic & API Diagnostics (`browser_network_requests`):**
  - *Status:* `[FAILED_REQUESTS_DETECTED]` or `[CLEAN - All Requests 2xx/3xx]`
  - *Failed Endpoints:*
    ```text
    POST /api/v1/module/action -> 500 Internal Server Error (Duration: 320ms)
    Response: {"error": "Internal Server Error", "code": "ERR_DB_LOCK_TIMEOUT"}
    ```

#### 6. Targeted Clarification Questions & Suggested Options
* **Core Question:** *"[Clear, neutral clarification question for BA/PO]"*
* **Option A (Recommended):** [Industry-standard, safe, and UX-friendly approach]
* **Option B:** [Keep existing code behavior and add clear user messaging]
* **Option C:** [Custom business policy]

---

## 5. USER INSTRUCTIONS AT OPTIONAL GATE 1 (ONLY IF BLOCKING SPEC AMBIGUITY)

> [!NOTE]
> By default, Step 3 proceeds directly to Step 4 (`TESTCASE_GENERATION`). Pause here ONLY when a blocking specification contradiction cannot be resolved from code or runtime verification.

* **To approve and continue:** Send message: **`proceed`** (or **`continue`**).
* **To provide BA/PO answers:** Send message: **`Answer GAP-xxx: Option A`**.
