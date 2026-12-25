# Module Context: <Module Name>

> **Timestamp:** `<YYYY-MM-DD HH:MM:SS>` | **Commit:** `<git-hash>` | **Repo:** `<repo-path>` | **Level:** L1-3 / L4 selective

## PHẦN 1: BA CÂU HỎI CỐT LÕI (3 GOLDEN QUESTIONS)

### 1. Module này dùng để làm gì?
* **Mục đích & Giá trị:** [Tóm tắt ngắn bài toán nghiệp vụ & giá trị người dùng]
* **Tính năng cốt lõi:** [Liệt kê gạch đầu dòng ngắn gọn]

### 2. Ai dùng?
* **Tác nhân người dùng:** `[Guest / User / Admin]` — phạm vi quyền hạn.
* **Tác nhân hệ thống:** `[Cron / Webhook / 3rd-party API]` — RBAC/route guards.

### 3. Luồng hoạt động ra sao? *(Thuần Việt nghiệp vụ — KHÔNG ghi tên hàm, URL API, mã HTTP, cột DB)*
```mermaid
flowchart TD
    Start(["Bắt đầu"]) --> Input["Nhập thông tin & bấm xác nhận"]
    Input --> Valid{"Hợp lệ?"}
    Valid -->|Không| ErrIn["Báo lỗi tại ô nhập"] --> EndFail(["Chờ sửa lại"])
    Valid -->|Có| Auth{"Có quyền?"}
    Auth -->|Không| ErrAuth["Báo thiếu quyền / đăng nhập"] --> EndFail
    Auth -->|Có| Save["Xử lý & lưu kết quả"] --> Done(["Hoàn tất"])
```

## PHẦN 2: CHI TIẾT KỸ THUẬT & TRUY VẾT MÃ NGUỒN
### 4. Entry Points & Call Tree
* UI Page / Controller / Route (`file:line`), Call Graph (`UI -> Hooks -> Services -> API -> DB`), ceilings/status.
### 5. Data Models & Validations
* Schemas (Zod/Yup/DTO) & boundary rules.
### 6. Risks & Error Handling
* Race conditions, timeouts, session leaks, unhandled rejections.
