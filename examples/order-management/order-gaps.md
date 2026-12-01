# Requirement Gaps & Empirical Verification: Order Management

> **Chế độ kiểm thử:** `standard` · **Phạm vi:** `order-app.html` + `src/order.ts` vs `spec.md`  
> **Báo cáo lỗi trực quan:** [`order-bug-report.md`](./order-bug-report.md)

---

## 1. Confirmed Defects (`BUG-xx`) & Undocumented Logic (`GAP-xxx`)

### 1. GAP-001 -> BUG-01: Nút "Calculate Shipping Rates" đóng băng vĩnh viễn khi gặp lỗi runtime
- **Loại lỗi:** `ASYNC_RECOVERY` / Frontend Unhandled `TypeError`
- **Vị trí mã nguồn:** `tests/fixtures/browser/order-app.html#L82-L92`
- **Bằng chứng kép (Dual Proof):**
  - Ảnh chú thích: [`evidence/bug-01-step1-click.png`](./evidence/bug-01-step1-click.png), [`evidence/bug-01-step2-frozen.png`](./evidence/bug-01-step2-frozen.png)
  - Chi tiết & Console diagnostics: [`order-bug-report.md#bug-01`](./order-bug-report.md#bug-01-nút-calculate-shipping-rates-bị-đóng-băng-vĩnh-viễn-calculating-sau-uncaught-typeerror)
  - Chạy lại xác minh có giao diện (`--headed`):
    ```powershell
    npx playwright test tests/fixtures/browser/order-ui-bug-repro.spec.js --project=chromium-desktop --headed
    ```

### 2. GAP-002 -> BUG-02: Lỗ hổng Bypass UI — Backend `handleApiOrder` chấp nhận đơn giá âm & giảm giá > 50% với HTTP `200 OK`
- **Loại lỗi:** `ERROR_CONTRACT` / `API-DEF-01` (UI Validation Bypass)
- **Mâu thuẫn đặc tả:** `SPEC-ORDER-002` yêu cầu từ chối giảm giá > 50% và tổng tiền âm; nhưng `order.ts#L53-L63` trả về `status: 200` với `status: 'accepted_without_validation'`.
- **Chạy lại xác minh (`--headed` / CLI):**
  ```powershell
  npx playwright test tests/fixtures/browser/order-api-bug-repro.spec.js --project=chromium-desktop --headed
  ```

### 3. GAP-003: Logic ngầm chưa có trong đặc tả (`applyLoyaltyPoints`)
- **Loại phát hiện:** `HIDDEN_LOGIC` (BA Clarification Request)
- **Vị trí mã nguồn:** `tests/fixtures/golden-sample-project/src/order.ts#L78-L82`
- **Ghi chú:** Hàm `applyLoyaltyPoints(orderId, points)` đã được triển khai nhưng hoàn toàn vắng mặt trong `spec.md`. Cần BA/PO xác nhận giữ và bổ sung đặc tả hoặc gỡ bỏ.

---

## 2. Verified Security Guards (`GUARD-xxx`, PASS)

- **GUARD-001 (Quantity <= 0 Inline & Backend Validation — PASS):**
  - UI hiển thị `#error-qty` và vô hiệu hóa `#btn-submit-order` khi nhập `quantity <= 0` (`order-app.html#L62-L71`); backend `validateOrderQuantity` (`order.ts#L39-L44`) ném ngoại lệ chuẩn xác.
  - Regression guard spec: `tests/fixtures/browser/order-guard-verification.spec.js`
  ```powershell
  npx playwright test tests/fixtures/browser/order-guard-verification.spec.js --project=chromium-desktop
  ```
