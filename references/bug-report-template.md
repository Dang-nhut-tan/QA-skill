# Báo Cáo Lỗi Xác Minh Thực Tế: [Tên Phân Hệ]

> **Lưu ý mặc định (Option 1):** Ở Step 3 tiêu chuẩn, **2–3 ảnh chú thích tô đỏ được nhúng thẳng vào từng `GAP-xxx` trong `<module>-gaps.md`** (không tự đẻ thêm file `<module>-bug-report.md` và không viết code Playwright `--headed` ở Step 3). Template này chỉ dùng khi người dùng chủ động yêu cầu xuất riêng ticket bug gửi bên thứ ba.  
> **Phân hệ mục tiêu:** `[Module Name]`  
> **Địa chỉ môi trường thử nghiệm:** `[Staging / Local URL]`  
> **Công cụ xác minh:** Playwright Hybrid (`npx playwright cli` chính / Playwright MCP dự phòng)  
> **Báo cáo lỗ hổng liên kết:** [`<module>-gaps.md`](./<module>-gaps.md)  
> **Thư mục bằng chứng ảnh:** [`evidence/`](./evidence/) *(đã kiểm chứng tồn tại bằng `qa-agent verify-images` / `verify_and_embed_images.py`)*

---

## 1. Tóm Tắt Lỗi Đã Xác Minh

| Mã Lỗi | Liên Kết GAP / TC | Tiêu Đề Lỗi | Mức Độ | Trạng Thái |
| :---: | :---: | :--- | :---: | :---: |
| **BUG-01** | `GAP-004` / `TC-ERR-003` | Ô nhập số vẫn cho gõ & giữ giá trị âm `-1000000` | Trung bình | Đã xác minh |

---

## 2. Chi Tiết Từng Lỗi & Bằng Chứng Ảnh Có Chú Thích (Annotated Evidence)

### BUG-01: [Tiêu đề ngắn gọn, dễ hiểu cho BA / Dev]
- **Liên kết truy vết:** `GAP-004` · `TC-ERR-003`
- **Màn hình / Đường dẫn:** `[URL hoặc route, ví dụ /partner/create]`
- **Tài khoản kiểm thử:** `[demo account]`
- **Bằng chứng mã nguồn (AST):** `[path/to/Component.tsx#L27-L46]`

#### Các bước tái hiện & Ảnh chụp chú thích từng bước
1. **Bước 1 — Thực hiện thao tác gây lỗi:** [Mô tả ngắn gọn thao tác nhập liệu/click]
   *(Ảnh chụp chú thích: khung đỏ `#dc2626` khoanh đúng ô lỗi + nhãn đỏ `Bước 1 (LỖI NHẬP LIỆU): ...`)*

   ![Bước 1: Lỗi nhập liệu](evidence/bug-01-step1.png)

2. **Bước 2 — Quan sát trạng thái hệ thống sau khi gửi / chuyển bước:** [Mô tả phản hồi thực tế của hệ thống]
   *(Ảnh chụp chú thích: khung cam `#b45309` khoanh trạng thái sau thao tác + mô tả rõ lỗi còn tồn tại)*

   **Ảnh chụp Bước 2 ([Mô tả ngắn trạng thái bước 2]):**
   ![Bước 2: Trạng thái sau khi bấm](evidence/bug-01-step2.png)

#### Chẩn đoán DevTools (Console & Network)
- **Console (`npx playwright cli console error` / `browser_console_messages`):** `[CLEAN - Zero Console Errors]` hoặc trích dẫn lỗi top 1–3.
- **Network (`npx playwright cli requests` / `browser_network_requests`):** `[CLEAN - All Requests 2xx/3xx]` hoặc trích dẫn endpoint `>= 400`.

#### Bằng chứng API / Runtime bổ sung *(nếu có)*
- **Endpoint & Trạng thái:** `POST /api/v1/... -> 200 OK` (Kỳ vọng: `400/422`)
- **Artifact đầy đủ:** `scratch/api-response-gap-001.json` *(không sinh file repro spec ở Step 3; automation code chính thức viết ở Step 6 sau khi duyệt Excel)*

---

## 3. Ghi Chú Kỹ Thuật Chụp Ảnh Chú Thích (DOM Callout Overlay — Zero Dependency)

Khi agent tái hiện lỗi bằng **Playwright CLI** hoặc **Playwright MCP**, sử dụng helper chuẩn hóa [`templates/playwright-annotate-helper.js`](../templates/playwright-annotate-helper.js) (`captureAnnotatedScreenshot`) hoặc chèn overlay tạm thời quanh phần tử lỗi (`getBoundingClientRect()`) rồi gỡ bỏ ngay sau khi chụp:
- **Bước 1 (Lỗi chính):** Viền đỏ `#dc2626` (`3px solid #dc2626`, `border-radius: 8px`) + nhãn nền đỏ chữ trắng phía trên (`Bước 1 (LỖI ...): ...`).
- **Bước 2 (Hệ quả / Trạng thái sau bấm):** Viền cam `#b45309` (`3px solid #b45309`, `border-radius: 8px`) + caption mô tả phía trên ảnh trong Markdown.
- Sau khi nhúng 2–3 ảnh vào `<module>-gaps.md` (hoặc file xuất riêng nếu được yêu cầu), luôn chạy:
  ```powershell
  qa-agent verify-images <module>-gaps.md
  ```
  *(Chạy kiểm chứng qua `verify_and_embed_images.py`)*
