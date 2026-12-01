# Module Context: Order Management (`order-management`)

> **Nguồn phân tích:** [`tests/fixtures/golden-sample-project/src/order.ts`](../../tests/fixtures/golden-sample-project/src/order.ts) · [`order-app.html`](../../tests/fixtures/browser/order-app.html)  
> **Đặc tả đối chiếu:** [`tests/fixtures/golden-sample-project/spec.md`](../../tests/fixtures/golden-sample-project/spec.md)

## 1. Entry Points & Exported Symbols

| Symbol | File & Line | Vai trò |
| :--- | :--- | :--- |
| `createOrder` | `order.ts#L23-L34` | Kiểm tra tên món & số lượng, trả về `ORD-1001` (`confirmed`) |
| `validateOrderQuantity` | `order.ts#L39-L44` | Chốt chặn validate `quantity > 0` và `Number.isInteger(quantity)` |
| `handleApiOrder` | `order.ts#L51-L72` | API handler nhận `OrderItem`, hiện có nhánh chấp nhận giá âm / giảm giá > 50% với HTTP `200` |
| `applyLoyaltyPoints` | `order.ts#L78-L82` | Tính giảm giá từ điểm thưởng (chưa có trong `spec.md`) |

## 2. Control-Flow & Independent Path Graph (Mermaid)

```mermaid
flowchart TD
    Start([Start: Submit Order Request]) --> EmptyItem{Item name empty?}
    EmptyItem -->|Yes| ThrowItem([Throw: Item name is required])
    EmptyItem -->|No| CheckQty{Quantity <= 0 or non-integer?}
    CheckQty -->|Yes| ThrowQty([Throw: Invalid quantity])
    CheckQty -->|No| CheckCalcShipping{Click Calculate Shipping?}
    CheckCalcShipping -->|Yes| ShippingBug([Uncaught TypeError: Button stuck Calculating...])
    CheckCalcShipping -->|No| CallAPI{Direct API payload valid?}
    CallAPI -->|price < 0 or discount > 50| SilentBypass([HTTP 200: accepted_without_validation])
    CallAPI -->|Valid payload| CheckLoyalty{Apply loyalty points > 0?}
    CheckLoyalty -->|Yes| ApplyDiscount[Compute loyalty discountAmount]
    CheckLoyalty -->|No| ReturnCreated([HTTP 201: Order ORD-1001 created])
    ApplyDiscount --> ReturnCreated
```

## 3. Data Contracts & Dependencies
- **UI Form (`order-app.html`):** `#item-name`, `#item-qty`, `#item-price`, `#btn-calc-shipping`, `#btn-submit-order`.
- **UI Guard:** `#item-qty` listener bật `#error-qty` và disable `#btn-submit-order` khi `quantity <= 0`.
- **Sensitivity:** Tier `M/L` — chạm nghiệp vụ giá đơn hàng, giảm giá, và backend API contract.
