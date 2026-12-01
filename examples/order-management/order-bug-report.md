# Báo Cáo Lỗi Xác Minh Thực Tế: Order Management (`order-management`)

> **Phân hệ mục tiêu:** `order-management`  
> **Địa chỉ môi trường thử nghiệm:** Local Fixture (`tests/fixtures/browser/order-app.html`)  
> **Công cụ xác minh:** Playwright CLI (`npx playwright test`) + [`templates/playwright-annotate-helper.js`](../../templates/playwright-annotate-helper.js)  
> **Báo cáo lỗ hổng liên kết:** [`order-gaps.md`](./order-gaps.md)  
> **Thư mục bằng chứng ảnh:** [`evidence/`](./evidence/) *(đã kiểm chứng tồn tại bằng `scripts/verify_and_embed_images.py`)*

---

## 1. Tóm Tắt Lỗi Đã Xác Minh

| Mã Lỗi | Liên Kết GAP | Tiêu Đề Lỗi | Mức Độ | Trạng Thái |
| :---: | :---: | :--- | :---: | :---: |
| **BUG-01** | `GAP-001` | Nút "Calculate Shipping Rates" bị đóng băng vĩnh viễn (`Calculating...`) sau `Uncaught TypeError` | Cao | Đã xác minh |
| **BUG-02** | `GAP-002` | Backend `handleApiOrder` chấp nhận `price < 0` / `discount > 50%` và trả HTTP `200 OK` | Nghiêm trọng | Đã xác minh |

---

## 2. Chi Tiết Từng Lỗi & Bằng Chứng Ảnh Có Chú Thích (Annotated Evidence)

### BUG-01: Nút "Calculate Shipping Rates" bị đóng băng vĩnh viễn (`Calculating...`) sau `Uncaught TypeError`
- **Liên kết truy vết:** `GAP-001` · `order-app.html#L82-L92`
- **Màn hình / Đối tượng:** Form tạo đơn hàng -> nút `#btn-calc-shipping`
- **Bằng chứng mã nguồn (AST):** `shippingBtn.addEventListener('click', ...)` truy cập `window.__nonExistentShippingConfig.rate` không có `try/catch/finally`.

#### Các bước tái hiện & Ảnh chụp chú thích từng bước
1. **Bước 1 — Thực hiện thao tác gây lỗi:** Mở trang tạo đơn hàng và bấm nút `Calculate Shipping Rates` (`#btn-calc-shipping`).
   *(Ảnh chụp chú thích: khung đỏ `#dc2626` khoanh đúng nút trước khi kích hoạt thao tác lỗi)*

   ![Bước 1: Thao tác bấm Calculate Shipping Rates](evidence/bug-01-step1-click.png)

2. **Bước 2 — Quan sát trạng thái hệ thống sau khi bấm:** Trình duyệt ném `Uncaught TypeError: Cannot read properties of undefined (reading 'rate')`, nút giữ nguyên nhãn `Calculating...` và `disabled = true` mãi mãi.
   *(Ảnh chụp chú thích: khung cam `#b45309` khoanh nút bị kẹt ở trạng thái loading vô thời hạn)*

   ![Bước 2: Nút bị đóng băng ở trạng thái Calculating](evidence/bug-01-step2-frozen.png)

#### Chẩn đoán DevTools (Console & Network)
- **Console (`pageerror`):** `Uncaught TypeError: Cannot read properties of undefined (reading 'rate')` tại `order-app.html:90`.
- **Network:** `[CLEAN - Static local fixture, no >=400 HTTP response]`.

#### Kịch bản tái hiện tự động (Không dùng `--debug`)
- **File spec:** `tests/fixtures/browser/order-ui-bug-repro.spec.js`
- **Lệnh tái hiện nhanh (`--headed`):**
  ```powershell
  npx playwright test tests/fixtures/browser/order-ui-bug-repro.spec.js --project=chromium-desktop --headed
  ```
- **Hoặc chạy headless:**
  ```powershell
  npx playwright test tests/fixtures/browser/order-ui-bug-repro.spec.js --project=chromium-desktop
  ```

---

### BUG-02: Backend `handleApiOrder` chấp nhận đơn giá âm và trả HTTP `200 OK`
- **Liên kết truy vết:** `GAP-002` · `tests/fixtures/golden-sample-project/src/order.ts#L51-L63`
- **Phát hiện hợp đồng API:** Payload `{ item: 'Laptop', quantity: 1, price: -500 }` bị UI chặn nhưng gọi trực tiếp `handleApiOrder` vẫn trả `status: 200` (`accepted_without_validation`).
- **Kịch bản tái hiện tự động (`--headed` / CLI):**
  ```powershell
  npx playwright test tests/fixtures/browser/order-api-bug-repro.spec.js --project=chromium-desktop --headed
  ```
