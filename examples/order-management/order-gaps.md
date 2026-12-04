# Requirement Gaps & Empirical Verification: Order Management

> **Chế độ kiểm thử:** `standard` · **Phạm vi:** `order-app.html` + `src/order.ts` vs `spec.md`  
> **Thư mục bằng chứng ảnh:** [`evidence/`](./evidence/) *(2–3 ảnh chú thích tô đỏ nhúng trực tiếp dưới từng `GAP-xxx`, kiểm chứng bằng `qa-agent verify-images`)*

---

## 1. Confirmed Defects (`GAP-xxx`) & Undocumented Logic

### 1. GAP-001 (CONFIRMED): Nút "Calculate Shipping Rates" đóng băng vĩnh viễn khi gặp lỗi runtime
- **Loại lỗi:** `ASYNC_RECOVERY` / Frontend Unhandled `TypeError`
- **Vị trí mã nguồn:** `tests/fixtures/browser/order-app.html#L82-L92`
- **Các bước tái hiện & Ảnh chụp chú thích (`evidence/`):**
  1. **Bước 1 — Bấm nút "Calculate Shipping Rates" trên màn hình tạo đơn:**  
     *(Khung đỏ `#dc2626` khoanh nút `#btn-calc-shipping` trước khi bấm)*

     ![Bước 1: Bấm nút Calculate Shipping Rates](./evidence/bug-01-step1-click.png)
  *([Mở ảnh gốc: evidence/bug-01-step1-click.png](file:///C:/Users/TAN/.gemini/config/plugins/qa-agent-system/examples/order-management/evidence/bug-01-step1-click.png))*

  2. **Bước 2 — Quan sát nút bị đóng băng vĩnh viễn ở trạng thái "Calculating...":**  
     *(Khung cam `#b45309` khoanh nút bị `disabled` vĩnh viễn không khôi phục do lỗi không có `try/finally`)*

     ![Bước 2: Nút bị đóng băng ở trạng thái Calculating](./evidence/bug-01-step2-frozen.png)
  *([Mở ảnh gốc: evidence/bug-01-step2-frozen.png](file:///C:/Users/TAN/.gemini/config/plugins/qa-agent-system/examples/order-management/evidence/bug-01-step2-frozen.png))*

- **Chẩn đoán DevTools (Console & Network):**
  - **Console:** `[pageerror] TypeError: Cannot read properties of undefined (reading 'rate') at order-app.html:88`
  - **Network:** `[CLEAN - Client-side uncaught exception before response recovery]`

### 2. GAP-002 (CONFIRMED): Lỗ hổng Bypass UI — Backend `handleApiOrder` chấp nhận đơn giá âm & giảm giá > 50% với HTTP `200 OK`
- **Loại lỗi:** `ERROR_CONTRACT` / `API-DEF-01` (UI Validation Bypass)
- **Mâu thuẫn đặc tả:** `SPEC-ORDER-002` yêu cầu từ chối giảm giá > 50% và tổng tiền âm; nhưng `order.ts#L53-L63` trả về `status: 200` với `status: 'accepted_without_validation'`.
- **Bằng chứng API trực tiếp (Step 3B):**
  ```text
  POST /api/orders -> 200 OK (Kỳ vọng: 400 Bad Request)
  Payload: {"unitPrice": -50, "quantity": 2, "discountPercent": 80}
  Response: {"status": "accepted_without_validation", "total": -20}
  ```

### 3. GAP-003 (BA CLARIFICATION): Logic ngầm chưa có trong đặc tả (`applyLoyaltyPoints`)
- **Loại phát hiện:** `HIDDEN_LOGIC` (BA Clarification Request)
- **Vị trí mã nguồn:** `tests/fixtures/golden-sample-project/src/order.ts#L78-L82`
- **Ghi chú:** Hàm `applyLoyaltyPoints(orderId, points)` đã được triển khai nhưng hoàn toàn vắng mặt trong `spec.md`. Cần BA/PO xác nhận giữ và bổ sung đặc tả hoặc gỡ bỏ.

---

## 2. Verified Security Guards (`GUARD-xxx`, PASS)

- **GUARD-001 (Quantity <= 0 Inline & Backend Validation — PASS):**
  - UI hiển thị `#error-qty` và vô hiệu hóa `#btn-submit-order` khi nhập `quantity <= 0` (`order-app.html#L62-L71`); backend `validateOrderQuantity` (`order.ts#L39-L44`) ném ngoại lệ chuẩn xác.