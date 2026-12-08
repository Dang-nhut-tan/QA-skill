# Module Context: <Module Name>

> **Discovery Timestamp:** <YYYY-MM-DD HH:MM:SS>  
> **Source Commit / Hash:** `<git-commit-hash>`  
> **Repository Path:** `<repo-path>`  
> **Extraction Level:** Level 1-3 (Progressive JIT) / Level 4 (Selective Deep AST)

---

## 📌 PHẦN 1: BA CÂU HỎI CỐT LÕI (3 GOLDEN QUESTIONS)

### 1. Module này dùng để làm gì? (Purpose & Business Value)
* **Mục đích chính:** Mô tả súc tích chức năng nghiệp vụ trọng tâm của module (giải quyết bài toán gì cho người dùng hoặc hệ thống).
* **Giá trị mang lại:** Lợi ích kinh doanh, tác động trực tiếp đến người dùng cuối và vai trò trong hệ sinh thái phần mềm.
* **Các tính năng cốt lõi (Core Capabilities):**
  * Tính năng 1: [Mô tả ngắn gọn]
  * Tính năng 2: [Mô tả ngắn gọn]
  * Tính năng 3: [Mô tả ngắn gọn]

### 2. Ai dùng? (Target Users, Personas & Roles)
* **Tác nhân chính (Primary Actors):**
  * `[Khách vãng lai / Guest]`: Quyền hạn và phạm vi thao tác trước khi xác thực.
  * `[Người dùng định danh / Authenticated User]`: Thao tác nghiệp vụ thông thường.
  * `[Quản trị viên / Admin / Supervisor]`: Quyền phê duyệt, cấu hình, quản lý dữ liệu đặc quyền.
* **Tác nhân hệ thống (System & Machine Actors):**
  * `[Cron Job / Worker]`: Tiến trình ngầm định kỳ.
  * `[External Webhook / 3rd Party API]`: Hệ thống thanh toán, cổng thông báo bên ngoài.
* **Ràng buộc phân quyền (Access Control & Permissions):**
  * Ma trận phân quyền RBAC/ABAC hoặc các middleware route guards (`@UseGuards()`, `@Roles()`).

### 3. Luồng hoạt động ra sao? (Sơ đồ nghiệp vụ cho người không chuyên IT)
Sơ đồ trình bày hành trình sử dụng và các điều kiện rẽ nhánh bằng **ngôn ngữ nghiệp vụ thuần Việt** (không chứa tên hàm code, tên biến/flag, URL API, mã HTTP hay tên bảng CSDL — toàn bộ chi tiết kỹ thuật nằm ở Phần 2):
* Hình chữ nhật `[...]`: Thao tác của người dùng hoặc việc hệ thống xử lý.
* Hình thoi `{...}`: Câu hỏi kiểm tra điều kiện / quy tắc nghiệp vụ.
* Hình elip/stadium `([...])`: Điểm bắt đầu và kết quả cuối cùng.

```mermaid
flowchart TD
    Start(["Bắt đầu: Người dùng mở chức năng"]) --> CheckFeature{"Tính năng này có đang được mở không?"}

    CheckFeature -->|Đang tắt / Bảo trì| ShowClosed["Hiển thị thông báo tính năng tạm đóng"]
    ShowClosed --> EndClosed(["Kết thúc: Không thể thao tác"])

    CheckFeature -->|Đang mở| Step1["Người dùng nhập hoặc chọn thông tin rồi bấm xác nhận"]
    Step1 --> CheckInput{"Thông tin nhập có đầy đủ và đúng định dạng không?"}

    CheckInput -->|Chưa đúng / Thiếu| ShowInputErr["Báo lỗi ngay tại ô nhập để người dùng sửa"]
    ShowInputErr --> EndCancel(["Kết thúc: Chờ người dùng nhập lại"])

    CheckInput -->|Hợp lệ| CheckAuth{"Người dùng đã đăng nhập và có quyền thao tác không?"}

    CheckAuth -->|Chưa đăng nhập / Không có quyền| ShowAuthErr["Thông báo không có quyền hoặc yêu cầu đăng nhập lại"]
    ShowAuthErr --> EndAuthErr(["Kết thúc: Chuyển về trang đăng nhập"])

    CheckAuth -->|Có quyền| CheckBusinessRule{"Có đủ điều kiện nghiệp vụ để thực hiện không?"}

    CheckBusinessRule -->|Không đủ điều kiện| ShowBizErr["Hiển thị lý do từ chối cụ thể"]
    ShowBizErr --> EndBizErr(["Kết thúc: Yêu cầu bị từ chối"])

    CheckBusinessRule -->|Đủ điều kiện| ProcessData["Hệ thống xử lý và lưu kết quả"]
    ProcessData --> CheckCommit{"Xử lý thành công không?"}

    CheckCommit -->|Gặp sự cố| ShowSysErr["Thông báo hệ thống đang bận, mời thử lại sau"]
    CheckCommit -->|Thành công| UpdateUI["Cập nhật màn hình và báo thành công cho người dùng"]
    UpdateUI --> EndSuccess(["Kết thúc: Hoàn tất thao tác"])
```

---

## 📌 PHẦN 2: CHI TIẾT KỸ THUẬT & TRUY VẾT MÃ NGUỒN (TECHNICAL SPECIFICATIONS)

### 4. Điểm Vào & Cây Gọi Phụ Thuộc (Entry Points & Call Tree)
* **Entry Points:** Danh sách UI Page, Controller, Route Handler (Kèm file path và dòng code).
* **Call Graph:** UI $\rightarrow$ Hooks $\rightarrow$ Services $\rightarrow$ API Clients $\rightarrow$ Database.

### 5. Dữ Liệu & Ràng Buộc Kiểm Tra (Data Models & Validations)
* Danh sách schema (Zod/Yup/DTO).
* Các điều kiện kiểm tra biên (Edge-case boundary rules).

### 6. Rủi Ro Tiềm Ẩn & Xử Lý Lỗi (Risks & Error Handling)
* Điểm nghẽn hiệu năng, race conditions, timeout, rò rỉ session.
