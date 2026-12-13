# Module Context: Order Management (`order-management`)

> **Nguồn phân tích:** [`tests/fixtures/golden-sample-project/src/order.ts`](../../tests/fixtures/golden-sample-project/src/order.ts) · [`order-app.html`](../../tests/fixtures/browser/order-app.html)  
> **Đặc tả đối chiếu:** [`tests/fixtures/golden-sample-project/spec.md`](../../tests/fixtures/golden-sample-project/spec.md)

## PHẦN 1: BA CÂU HỎI CỐT LÕI (3 GOLDEN QUESTIONS)

### 1. Module này dùng để làm gì?
* Cho phép tạo đơn hàng mới, tính phí vận chuyển và áp dụng điểm thưởng khi thanh toán.

### 2. Ai dùng?
* **Người mua hàng / Nhân viên đặt đơn:** Nhập tên sản phẩm, số lượng, đơn giá, kiểm tra phí vận chuyển và xác nhận tạo đơn.

### 3. Luồng hoạt động ra sao? (Sơ đồ nghiệp vụ thuần Việt)
```mermaid
flowchart TD
    Start(["Bắt đầu: Mở màn hình tạo đơn"]) --> CheckInput{"Tên món và số lượng có hợp lệ không?"}
    CheckInput -->|Chưa hợp lệ| ShowInputErr["Báo lỗi tại ô nhập và khóa nút xác nhận"]
    CheckInput -->|Hợp lệ| WantShip{"Người dùng có bấm tính phí vận chuyển không?"}
    WantShip -->|Có| ShipCalc["Hệ thống tính và hiển thị phí giao hàng"]
    WantShip -->|Không| SubmitOrder["Gửi yêu cầu tạo đơn hàng"]
    ShipCalc --> SubmitOrder
    SubmitOrder --> CheckBiz{"Đơn giá, mức giảm giá và điểm thưởng có hợp lệ?"}
    CheckBiz -->|Có điểm thưởng| ApplyReward["Áp dụng ưu đãi từ điểm thưởng"]
    CheckBiz -->|Không dùng điểm thưởng| ConfirmOrder["Xác nhận tạo đơn và cấp mã đơn hàng"]
    ApplyReward --> ConfirmOrder
    ConfirmOrder --> End(["Kết thúc: Hiển thị thông báo đặt đơn thành công"])
```

## PHẦN 2: CHI TIẾT KỸ THUẬT & TRUY VẾT MÃ NGUỒN

| Symbol | File & Line | Vai trò |
| :--- | :--- | :--- |
| `createOrder` | `order.ts#L23-L34` | Kiểm tra tên món & số lượng, trả về `ORD-1001` (`confirmed`) |
| `validateOrderQuantity` | `order.ts#L39-L44` | Chốt chặn validate `quantity > 0` và `Number.isInteger(quantity)` |
| `handleApiOrder` | `order.ts#L51-L72` | API handler nhận `OrderItem` (đang thiếu validate giá âm / giảm giá > 50%) |
| `applyLoyaltyPoints` | `order.ts#L78-L82` | Tính giảm giá từ điểm thưởng (chưa có trong `spec.md`) |

* **UI Form (`order-app.html`):** `#item-name`, `#item-qty`, `#item-price`, `#btn-calc-shipping`, `#btn-submit-order`; listener `#item-qty` bật `#error-qty` và disable `#btn-submit-order` khi `quantity <= 0`.
* **Độ nhạy:** Tier `M/L` — chạm nghiệp vụ giá đơn hàng, giảm giá, và backend API contract.
