# Business Terminology Standardization Guide (Tiếng Việt Nghiệp Vụ)

> All human-readable Excel cells across all 3 sheets (`Module`, `Test Case Name`, `Preconditions`, `Test Data`, `Test Steps`, `Expected Result`, `Automation Blocker`, `Notes`, `Requirement Gaps`, `Coverage Summary`) MUST be written in clear **Vietnamese** (tiếng Việt nghiệp vụ). Keep only column headers, IDs (`TC-xxx`, `GAP-xxx`), code/spec refs, and dropdown enums (`Critical`/`Major`/`Minor`, `Yes`/`No`, `Pass`/`Fail`/`Pending`/`Skip`) in schema format.

## Core Principles
1. Start from end-user screen actions; ban raw dev jargon (`UI`, `DB`, `RPC`, `web_anon`, `DOM`, `insufficient_privilege`, `UUID`, `trigger hook`, `dispatch payload`).
2. State **Tầng 1** (visible screen feedback) and **Tầng 2** (persisted data state, if applicable) in plain business terms.
3. Preserve full risk coverage (security boundaries, throttling, race conditions, severity distribution).
4. Format steps chronologically (`1. Mở màn hình... 2. Nhập... 3. Bấm... 4. Quan sát...`).

## Terminology Mapping Table
| Technical Jargon | Tiếng Việt Nghiệp Vụ |
| :--- | :--- |
| Throttling / Rate limiting | Giới hạn tần suất gửi / Chặn gửi liên tục |
| Silent drop | Báo tiếp nhận chung để bảo mật và không tạo bản ghi mới |
| UI returns error | Màn hình hiển thị thông báo / Hiện cảnh báo |
| No DB insert / row not inserted | Hệ thống không lưu thêm bản ghi mới |
| RPC / Endpoint / API | Đường dẫn dịch vụ / API trực tiếp |
| web_anon / Unauthenticated role | Người dùng chưa đăng nhập / Khách vãng lai |
| insufficient_privilege / 403 | Từ chối truy cập do không có quyền |
| useSubmitOnce / double-click guard | Khóa tạm thời nút gửi khi đang xử lý |
| Payload / Request body | Dữ liệu nhập trên biểu mẫu |
| Preconditions: Un-auth | Người dùng chưa đăng nhập hệ thống |
| Password hashing / Bcrypt | Lưu trữ mật khẩu dạng mã hóa an toàn |

## Contrastive Example
- ❌ `Throttling check 2: Silent drop when >3/24h` → `DB does not insert row.`
- ✅ `Kiểm tra giới hạn tần suất gửi yêu cầu đặt lại mật khẩu khi vượt quá 3 lần trong 24 giờ` → Tầng 1: Hiển thị thông báo tiếp nhận chung để bảo mật tài khoản. Tầng 2: Không tạo thêm yêu cầu mới.
