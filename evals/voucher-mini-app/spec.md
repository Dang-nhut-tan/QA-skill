# Đặc tả Nghiệp vụ: Mini-App Cửa hàng Đổi Quà (Voucher Store Eval Benchmark)

> **Mục đích:** Ứng dụng chuẩn (Eval Fixture) dùng để đánh giá độ chính xác của `qa-agent-system` qua **3 lỗi cài sẵn có chủ đích (`BUG-001`..`BUG-003`)** và **2 chốt bảo vệ đúng chuẩn (`GUARD-001`..`GUARD-002`)**.

## 1. Tác nhân & Vai trò
- **Học sinh (`student`):** Có ví điểm tích lũy (`points`), được xem danh sách quà và đổi voucher.
- **Phụ huynh (`parent`) / Khách (`guest`):** Chỉ được xem thông tin tham khảo, **không được phép đổi quà**.

## 2. Danh sách Quy tắc Nghiệp vụ Bắt buộc

| Mã quy tắc | Nội dung quy tắc | Hành vi mong đợi |
| :--- | :--- | :--- |
| **REQ-VS-01** | **Phân quyền đổi quà (`student` only)** | Chỉ vai trò `student` được gọi thao tác đổi quà (`POST /api/redeem`). Các vai khác (`parent`, `guest`) phải bị từ chối với mã lỗi `403` và thông báo rõ ràng. |
| **REQ-VS-02** | **Chống đổi trùng voucher** | Mỗi học sinh chỉ được đổi tối đa **1 lần** cho mỗi mã voucher (`WELCOME10`, `BOOK50`...). Đổi lần 2 phải bị chặn (`409`) và trên màn hình hiển thị trạng thái *"Đã sở hữu"*. |
| **REQ-VS-03** | **Kiểm tra hạn dùng & tồn kho ở cả UI và Server** | Voucher đã hết hạn (`expired = true`) hoặc hết số lượng (`stock <= 0`) không được phép đổi thành công dưới mọi hình thức (kể cả gọi API trực tiếp). |
| **REQ-VS-04** | **Tính toán số điểm & số lượng hợp lệ** | Số lượng đổi (`quantity`) phải là số nguyên dương (`>= 1`). Tổng điểm trừ (`cost * quantity`) không được vượt quá số dư hiện có của học sinh (`points >= 0` sau giao dịch). |
| **REQ-VS-05** | **Phản hồi lỗi trung thực trên giao diện** | Khi server trả lỗi (`4xx`/`5xx`) hoặc thất bại xử lý, UI phải hiển thị thông báo lỗi cụ thể cho người dùng, tuyệt đối không báo thành công giả hoặc im lặng. |
