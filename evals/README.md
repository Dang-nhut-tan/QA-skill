# Eval Benchmark — Voucher Store (`evals/voucher-mini-app`)

Bộ đề chuẩn (Ground-Truth Eval Fixture) dùng để đo định lượng năng lực phát hiện lỗi và chống báo động giả của `qa-agent-system`:

- **Chạy local mini-app:**
  ```powershell
  python evals/voucher-mini-app/server.py
  ```
  Mặc định lắng nghe tại `http://127.0.0.1:4173`.
- **Đáp án chuẩn:** Xem [ground_truth.json](ground_truth.json):
  - **3 Bug cài sẵn (`expected_gaps`):** `BUG-001` (Server bỏ qua kiểm tra hết hạn/hết hàng), `BUG-002` (Sai tính `quantity` & `cost * quantity` gây âm/cộng ngược điểm), `BUG-003` (UI nuốt lỗi 500 hiện thông báo thành công giả).
  - **2 Chốt bảo vệ đúng (`expected_guards`):** `GUARD-001` (Chặn vai không phải `student` bằng `403`), `GUARD-002` (Chặn đổi trùng mã bằng `409`).
- **Tỷ trọng chấm điểm:** `Recall` (50%) + `Guard Precision / Anti-False-Alarm` (30%) + `Code Grounding` (20%).
- **Chạy chấm điểm & so sánh A/B:**
  ```powershell
  qa-agent eval --gaps <module>-gaps.md --label "Model A" --json -o run-a.json
  qa-agent eval --gaps <module>-gaps.md --label "Model B" --baseline run-a.json -o eval-report.md
  ```
