# BUSINESS TERMINOLOGY STANDARDIZATION GUIDE
## Accessible, User-Centric Test Case Phrasing Standards for Non-Technical Stakeholders

> **Core Objective:**  
> Ensure that any stakeholder (Manual Tester, Business Analyst, Product Owner, or Executive) reading the Excel test suite can **immediately understand the business objective in natural Vietnamese (tiếng Việt nghiệp vụ)** and **effortlessly reproduce every step on screen**, while **preserving 100% of risk coverage, boundary checks, and negative security testing**.
>
> **Language Standard for Excel Workbooks:** All human-readable content cells across all 3 sheets (`Module`, `Test Case Name`, `Preconditions`, `Test Data`, `Test Steps`, `Expected Result`, `Automation Blocker`, `Notes`, `Requirement Gaps`, `Coverage Summary`) MUST be written in **Vietnamese**. Keep only column headers, IDs (`TC-xxx`, `GAP-xxx`), code/spec references, and standard dropdown enums (`Critical`/`Major`/`Minor` or `Chặn`/`Sai`/`Nhỏ`, `Yes`/`No`, `Pass`/`Fail`/`Pending`/`Skip`) in schema format so `qa-agent read-approved` parses reliably.

---

## 1. CORE PRINCIPLES

1. **User-Centric Visual Perspective:**
   * Every test case must start from the end user's action on the application interface (what to input, what button to click, what feedback appears).
   * Strictly avoid internal developer implementation phrasing (e.g., do not write *"trigger hook"*, *"intercept event"*, *"dispatch payload"*).

2. **Prohibition of Raw Developer Jargon:**
   * Prohibit awkward machine translations or cryptic internal terms.
   * Prohibit raw internal variable names or developer acronyms: `UI`, `DB`, `RPC`, `web_anon`, `DOM`, `insufficient_privilege`, `UUID`.

3. **Two-Tier Outcome Verification ("UI Presentation" & "Underlying Data State"):**
   * If a test case verifies both on-screen feedback and underlying data integrity, articulate both tiers clearly:
     - **Tier 1 (User Screen):** What message is displayed, how button states transition, modal visibility.
     - **Tier 2 (Underlying System Data - if applicable):** Whether a new persistence record is generated or rejected, explained in clean business terms.

4. **Preservation of Rigorous Risk Coverage:**
   * Never dumb down test cases to the point of omitting security boundaries, throttling limits, or race condition checks.
   * Maintain appropriate severity distributions across Critical, Major, and Minor tiers.

---

## 2. TERMINOLOGY MAPPING TABLE (TIẾNG VIỆT NGHIỆP VỤ)

| Technical Jargon / Cryptic Term | Chuẩn Tiếng Việt Nghiệp Vụ (Business-Friendly Vietnamese) | Ví Dụ Diễn Đạt Chuẩn |
| :--- | :--- | :--- |
| **Throttling / Rate limiting** | **Giới hạn tần suất gửi / Chặn gửi liên tục** | *Kiểm tra giới hạn tần suất: Chặn gửi thêm yêu cầu khi tài khoản đã gửi quá 3 lần trong 24 giờ* |
| **Silent drop** | **Xử lý bảo mật: Báo thành công chung nhưng không tạo bản ghi mới** | *Màn hình hiển thị thông báo tiếp nhận chung để bảo mật và không tạo thêm yêu cầu trùng lặp* |
| **UI returns error...** | **Màn hình hiển thị thông báo / Hiện cảnh báo...** | *Màn hình hiển thị thông báo: "Yêu cầu đã được ghi nhận"* |
| **No DB insert / DB row not inserted** | **Hệ thống không lưu thêm bản ghi mới** | *Hệ thống không tạo thêm giao dịch trùng lặp trong danh sách quản lý* |
| **RPC / Endpoint / API** | **Đường dẫn dịch vụ / API trực tiếp** | *Gọi trực tiếp đường dẫn dịch vụ khi chưa có phiên đăng nhập hợp lệ* |
| **web_anon / Unauthenticated role** | **Người dùng chưa đăng nhập / Khách vãng lai** | *Người dùng chưa đăng nhập cố truy cập chức năng nội bộ* |
| **insufficient_privilege / 403 Forbidden** | **Từ chối truy cập do không có quyền** | *Hệ thống từ chối truy cập và báo: "Bạn không có quyền thực hiện thao tác này"* |
| **useSubmitOnce / Double click prevention** | **Khóa tạm thời nút gửi khi đang xử lý** | *Nút xác nhận chuyển sang trạng thái đang xử lý (bị khóa) để tránh bấm đúp sinh trùng dữ liệu* |
| **Payload / Request body** | **Dữ liệu nhập trên biểu mẫu** | *Nhập đầy đủ thông tin hợp lệ vào các trường trên biểu mẫu* |
| **Preconditions: Un-auth** | **Điều kiện tiên quyết: Người dùng chưa đăng nhập hệ thống** | *Người dùng mở trình duyệt ở trạng thái chưa đăng nhập* |
| **Password hashing / Bcrypt** | **Lưu trữ mật khẩu dạng mã hóa an toàn** | *Mật khẩu được lưu bảo mật, không hiển thị dạng văn bản thuần* |

---

## 3. CONTRASTIVE EXAMPLES: BEFORE VS. AFTER

### ❌ Ví dụ 1 (Sai — dùng tiếng Anh / thuật ngữ dev thô):
* **Title:** `Throttling check 2: Silent drop when account exceeds 3 requests in 24h`
* **Steps:** `1. Shoot 4th request with employeeId`  
  `2. Check UI response and password_reset_request table`
* **Expected Result:** `UI returns generic success SEC-RL-03... DB does not insert row due to >3/24h limit.`

### ✅ Ví dụ 1 (Chuẩn — Tiếng Việt nghiệp vụ dễ hiểu):
* **Test Case Name:** `Kiểm tra giới hạn tần suất gửi yêu cầu đặt lại mật khẩu khi vượt quá 3 lần trong 24 giờ`
* **Preconditions:** `Tài khoản người dùng đã gửi đủ 3 yêu cầu đặt lại mật khẩu trong 24 giờ gần nhất.`
* **Test Data:** `Mã tài khoản: USER-102 (đã chạm ngưỡng 3 lần/24h)`
* **Test Steps:**  
  `1. Mở màn hình Quên mật khẩu.`  
  `2. Nhập mã tài khoản USER-102 vào ô tài khoản.`  
  `3. Bấm nút "Gửi yêu cầu" (lần thứ 4).`  
  `4. Quan sát thông báo hiển thị trên màn hình.`  
  `5. Kiểm tra danh sách yêu cầu trong trang quản trị (nếu có quyền).`
* **Expected Result:**  
  `- Trên màn hình: Hiển thị thông báo tiếp nhận chung để bảo mật tài khoản, không tiết lộ ngưỡng giới hạn.`  
  `- Dữ liệu hệ thống: Không tạo thêm yêu cầu đặt lại mật khẩu mới vì đã vượt giới hạn trong ngày.`

---

## 4. STANDARDS FOR EXCEL TEST CASE COLUMNS (VIETNAMESE CONTENT)

1. **Test Case Name (Tiếng Việt):**  
   Bắt đầu bằng động từ hành động rõ ràng:  
   * `Tạo thành công [đối tượng] khi...`  
   * `Kiểm tra thông báo lỗi khi...`  
   * `Kiểm tra giới hạn tần suất khi...`  
   * `Chặn truy cập khi người dùng không có quyền...`

2. **Preconditions (Tiếng Việt):**  
   Nêu rõ vai trò đăng nhập, trạng thái dữ liệu ban đầu, và điều kiện thiết bị/môi trường.

3. **Test Steps (Tiếng Việt):**  
   Luôn đánh số tuần tự theo góc nhìn người dùng cuối (`1. Mở màn hình... 2. Nhập... 3. Bấm... 4. Quan sát...`).

4. **Expected Result (Tiếng Việt):**  
   Nêu rõ kết quả quan sát trên màn hình (thông báo, popup, trạng thái nút) và trạng thái dữ liệu hệ thống (nếu có).
