# QA Agent Testing System

<div align="center">

![Platform: Google Antigravity Only](https://img.shields.io/badge/Platform-Google_Antigravity_Only-4285F4?style=for-the-badge&logo=google&logoColor=white)
![Engine: CodeGraph](https://img.shields.io/badge/Core_Engine-CodeGraph_SQLite-2563EB?style=for-the-badge&logo=sqlite&logoColor=white)
![Automation: Playwright](https://img.shields.io/badge/Execution-Playwright_CLI_&_MCP_Hybrid-2EAD33?style=for-the-badge&logo=playwright&logoColor=white)
![Skills: 13 Canonical Skills](https://img.shields.io/badge/Skills-13_Canonical_Skills-2563EB?style=for-the-badge)
![Security: Recursive Redaction](https://img.shields.io/badge/Security-Recursive_Redaction-EA580C?style=for-the-badge)
![Test Suite: Automated Regression Suite](https://img.shields.io/badge/Test_Suite-202_PASSED-16A34A?style=for-the-badge)
![Architecture: 9/9 Validated](https://img.shields.io/badge/Architecture-9%2F9_VALIDATED-0D9488?style=for-the-badge)

**Hệ Thống Trợ Lý Kiểm Thử Phần Mềm Thông Minh Đẳng Cấp Doanh Nghiệp**  
*Plugin Chuyên Biệt — THIẾT KẾ ĐỘC QUYỀN CHO GOOGLE ANTIGRAVITY (`gg anti`)*

*"Biến AI từ người đoán mò thành Kiến trúc sư QA thấu hiểu mã nguồn, nói ngôn ngữ nghiệp vụ và luôn vận hành dưới sự kiểm soát an toàn tuyệt đối của con người."*

</div>

> [!IMPORTANT]
> **THÔNG BÁO NỀN TẢNG (PLATFORM EXCLUSIVITY):**  
> Hệ thống này được xây dựng, tối ưu hóa và đóng gói **DÀNH RIÊNG CHO GOOGLE ANTIGRAVITY**.  
> Toàn bộ 13 Canonical Skills, FSM State Machine tự phục hồi, cơ chế cô lập tiến trình Subagents và các chốt chặn an toàn (Production Safety Gate, Human Approval Gates) đều tích hợp sâu vào kiến trúc Antigravity Plugin (`plugin.json`, MCP, slash commands). Không hỗ trợ các nền tảng khác.

---

## ⚡ 1. Ba Chế Độ Vận Hành Thích Ứng (Execution Modes)

| Chế độ | Phạm vi & Thời gian | Đặc tính cốt lõi & Đầu ra |
| :--- | :--- | :--- |
| **⚡ `quick`** *(Fast-Track)* | Triage lỗi, hotfix, PR review<br>⏱️ **≤ 60s** (thực tế ~3.6s) | • Targeted AST Discovery (depth 1–3) & Audit 5 nhóm ức chế người dùng.<br>• Tái hiện 1–2 lỗi cao nhất qua Playwright CLI (`tests/repro/`).<br>• Báo cáo QA Flash trực tiếp trên chat (không xuất Excel). |
| **📋 `standard`** *(Tiêu chuẩn)* | Kiểm thử phân hệ thông thường<br>⏱️ **5 – 15 phút** | • Khám phá CodeGraph toàn diện & đối chiếu chuẩn ngành (Industry Benchmark).<br>• **Hard Gate Zero-Bypass:** Bắt buộc kiểm chứng UI/API tại Step 3.<br>• Xuất file Excel 3-sheet 13 cột Pastel Badges; dừng xin duyệt tại Chốt Hài Lòng. |
| **🛡️ `critical`** *(Trọng yếu)* | Thanh toán, tài chính, RBAC<br>⏱️ Toàn diện | • Toàn bộ tính năng Standard + Dual-Track song song (cả UI và API).<br>• **Production Safety Gate:** Chặn đứng thao tác sửa đổi trên Production.<br>• Concurrency Burst Cap ≤ 5 req/s (chống DoS); lưu trữ regression guards. |

---

## 🔄 2. Quy Trình 8 Bước & 2 Chốt Chặn Kiểm Soát Người Dùng

> Hệ thống vận hành theo nguyên tắc **“Hiểu đúng code $\rightarrow$ Chạy thử tận mắt $\rightarrow$ Chờ người duyệt $\rightarrow$ Mới viết tự động”** — đảm bảo AI không bao giờ đoán mò hay tự ý hành động.

```mermaid
flowchart TD
    START(["🚀 Bắt đầu: Bạn giao tính năng cần kiểm thử"])

    subgraph G1 ["1️⃣  HIỂU NGHIỆP VỤ & ĐỌC MÃ NGUỒN"]
        direction TB
        B0["Bước 0 · Tiếp nhận yêu cầu\nĐọc tài liệu & xem các sản phẩm lớn làm thế nào"]
        B1["Bước 1 · Vẽ bản đồ tính năng\nĐọc code thật & dựng sơ đồ luồng hoạt động"]
        B2["Bước 2 · Soi lỗi & điểm gây khó chịu\nTìm chỗ code lệch tài liệu & điểm người dùng dễ bực"]
        B0 --> B1 --> B2
    end

    START --> B0

    C1{"🟡 CHỐT 1 (Tùy chọn)\nTài liệu có chỗ nào mâu thuẫn?"}
    B2 --> C1
    C1 -->|"Có — cần hỏi lại"| H1["💬 Hỏi BA / PO chốt nghiệp vụ"]
    H1 --> B3

    subgraph G2 ["2️⃣  CHẠY THỬ TẬN MẮT TRÊN TRÌNH DUYỆT (BẮT BUỘC)"]
        B3["Bước 3 · Kiểm chứng lỗi thật\nMở web & API chạy thử, chụp ảnh khoanh đỏ chỗ lỗi\nvà loại bỏ hoàn toàn lỗi báo nhầm"]
    end

    C1 -->|"Rõ ràng rồi"| B3

    subgraph G3 ["3️⃣  VIẾT TESTCASE & XUẤT FILE EXCEL"]
        direction TB
        B4["Bước 4 · Thiết kế kịch bản kiểm thử\nPhủ đủ mọi nhánh luồng, giá trị biên & tình huống xấu"]
        B5["Bước 5 · Kiểm tra chéo & Xuất Excel\nĐảm bảo không sót yêu cầu, không trùng lặp"]
        B4 --> B5
    end

    B3 --> B4

    C2{"🔴 CHỐT 2 (BẮT BUỘC DỪNG)\nBạn xem file Excel — đã hài lòng chưa?"}
    B5 --> C2

    C2 -->|"Chưa — cần chỉnh thêm"| B4
    C2 -->|"Hài lòng — tự test tay"| DONE_M(["📋 Dừng tại đây để bạn kiểm thử thủ công"])

    subgraph G4 ["4️⃣  VIẾT MÃ TỰ ĐỘNG & TỰ RÚT KINH NGHIỆM"]
        direction TB
        B6["Bước 6 · Viết kịch bản chạy tự động\nTái sử dụng phiên đăng nhập, kiểm tra chất lượng code"]
        B7["Bước 7 · Chạy thử & Tự sửa lỗi nhỏ\nChạy lặp nhiều lần chống chập chờn, ghi nhận bài học"]
        B6 --> B7
    end

    C2 -->|"Hài lòng — viết tự động luôn"| B6
    B7 --> DONE_A(["🎉 Hoàn tất bàn giao bộ kiểm thử"])

    classDef startend fill:#EEF2FF,stroke:#4F46E5,stroke-width:2px,color:#312E81
    classDef stage1 fill:#EFF6FF,stroke:#3B82F6,stroke-width:1.5px,color:#1E3A8A
    classDef stage2 fill:#FFFBEB,stroke:#F59E0B,stroke-width:1.5px,color:#78350F
    classDef stage3 fill:#F0FDFA,stroke:#14B8A6,stroke-width:1.5px,color:#134E4A
    classDef stage4 fill:#F0FDF4,stroke:#22C55E,stroke-width:1.5px,color:#14532D
    classDef gate1 fill:#FEF9C3,stroke:#CA8A04,stroke-width:2px,color:#713F12
    classDef gate2 fill:#FEF2F2,stroke:#EF4444,stroke-width:2.5px,color:#991B1B

    class START,DONE_M,DONE_A startend
    class B0,B1,B2 stage1
    class B3 stage2
    class B4,B5 stage3
    class B6,B7 stage4
    class C1,H1 gate1
    class C2 gate2
```

| Bước | Hệ thống làm gì? *(Ngôn ngữ dễ hiểu)* | Kết quả bạn nhận được |
| :---: | :--- | :--- |
| **0** | Đọc tài liệu yêu cầu (PDF/Word/Excel) và tham khảo cách các hệ thống lớn xử lý cùng tính năng. | Hồ sơ chuẩn ngành (`industry-benchmark-flows.md`) |
| **1** | Quét mã nguồn thật để hiểu tính năng dùng làm gì, ai được dùng và luồng chạy đi qua đâu. | Bản đồ ngữ cảnh + sơ đồ luồng (`module-context.md`) |
| **2** | Đối chiếu code với tài liệu & 5 bước trải nghiệm để tìm lỗ hổng, tách riêng tính năng bảo vệ đúng. | Danh sách lỗ hổng & rủi ro (`<module>-gaps.md`) |
| **3** | **Bắt buộc chạy thử trực tiếp** trên trình duyệt và API để chứng minh lỗi có thật, chụp ảnh khoanh đỏ. | Báo cáo lỗi có ảnh chú thích (`<module>-bug-report.md`) & script tái hiện |
| **4** | Thiết kế bộ kịch bản kiểm thử phủ đủ mọi nhánh luồng và giá trị biên bằng ngôn ngữ dễ hiểu. | Bộ testcase đầy đủ, không trùng lặp |
| **5** | Tự kiểm tra độ phủ 100%, xuất file Excel 3 sheet đẹp mắt rồi **dừng lại chờ bạn duyệt**. | File `<module>-testcases.xlsx` (Khóa chữ ký SHA-256) |
| **6** | Chỉ khi bạn đồng ý mới viết mã Playwright tự động chuẩn Senior và tự quét sạch lỗi code. | Bộ mã kiểm thử tự động `tests/specs/` sạch 0 lỗi |
| **7** | Chạy thực tế trên trình duyệt, tự sửa lỗi locator (tối đa 2 lần) và đề xuất bài học cho lần sau. | Báo cáo chạy xanh & bài học tích lũy (chờ bạn duyệt) |

---

## 🎭 3. Bằng Chứng Lỗi Kép (Dual Proof) & Kiến Trúc Lai Playwright

1. **Bằng chứng ảnh chú thích từng bước (`evidence/` + `<module>-bug-report.md`):**
   * Khi xác minh bug sống qua **Playwright CLI** hoặc **Playwright MCP**, agent chụp ảnh màn hình đã tải xong, khoanh khung đỏ `#dc2626` + nhãn tiếng Việt ở Bước 1 và khung cam `#b45309` ở Bước 2, rồi kiểm chứng 100% ảnh tồn tại bằng `scripts/verify_and_embed_images.py`.
2. **Playwright Test Runner (`npx playwright test`) — Tái hiện tự động (`--headed`, KHÔNG `--debug`):**
   * Đóng gói kịch bản tái hiện độc lập trong `tests/repro/` (zero sleep) hoặc bảo vệ phòng vệ trong `tests/guards/`.
   * Chạy lại 1-click bằng `--headed` (`npm run <module>:gap:<id>`) hoặc headless (~1.5s, 0 token ngữ cảnh) — bỏ hoàn toàn chế độ dừng từng bước `--debug`.
3. **Playwright MCP (`browser_*`) — Dự phòng:**
   * Kích hoạt khi kiểm thử hộp đen trên môi trường không có shell CLI hoặc DOM bị obfuscate.

---

## 📦 4. Bảng 13 Kỹ Năng Chuẩn Tắc (13 Canonical Skills)

| Kỹ năng (Skill) | Vai trò chính |
| :--- | :--- |
| [`module-intake`](skills/module-intake/SKILL.md) | Khởi tạo workflow, nạp tài liệu, nghiên cứu đối chiếu chuẩn ngành. |
| [`codegraph-context-discovery`](skills/codegraph-context-discovery/SKILL.md) | Quét cây gọi hàm BFS, trích xuất data model, sinh sơ đồ Mermaid luồng chuẩn. |
| [`requirement-gap-analysis`](skills/requirement-gap-analysis/SKILL.md) | Đối chiếu spec vs code, lập danh mục kẽ hở đánh số kèm phân tích rủi ro UX & kỹ thuật. |
| [`gap-reproduction`](skills/gap-reproduction/SKILL.md) | Chuẩn Dual Proof: ảnh chú thích `evidence/`, zero sleep, lệnh `--headed` (cấm `--debug`). |
| [`playwright-investigation`](skills/playwright-investigation/SKILL.md) | Kiểm chứng UI sống (Step 3A), thu hoạch DevTools, xuất `<module>-bug-report.md` & `tests/repro/`. |
| [`api-investigation`](skills/api-investigation/SKILL.md) | Kiểm chứng API/RPC trực tiếp (Step 3B), phát hiện bypass UI & race condition (≤ 5 req đồng thời). |
| [`testcase-design`](skills/testcase-design/SKILL.md) | Thiết kế testcase Coverage-First + ISTQB (EP, BVA, State Transition, Decision Table, không fix cứng số lượng) & đường dẫn độc lập Grey-Box. |
| [`testcase-review-export`](skills/testcase-review-export/SKILL.md) | Kiểm toán RTM (`traceability_validator.py`) + Grey-Box Path (`path_coverage_validator.py`), xuất Excel 3-sheet $\rightarrow$ **Dừng tại Gate 2**. |
| [`automation-readiness`](skills/automation-readiness/SKILL.md) | Đọc Excel đã duyệt, xác thực chữ ký SHA-256, lọc `Automation Ready = Yes`, chống sửa kỳ vọng. |
| [`automation-implementation`](skills/automation-implementation/SKILL.md) | Triển khai Page Object Model theo chuẩn an toàn C1–C6 (Zero sleeps, định danh chống xung đột). |
| [`test-execution-debugging`](skills/test-execution-debugging/SKILL.md) | Chạy test Playwright CLI, chẩn đoán lỗi, tự động sửa locator (tối đa 2 lần). |
| [`continuous-learning`](skills/continuous-learning/SKILL.md) | Đúc kết kinh nghiệm dự án (propose/approve/reject) và nạp vào tri thức hệ thống. |
| [`workflow-orchestrator`](skills/workflow-orchestrator/SKILL.md) | FSM Governor điều phối 14 trạng thái, khóa chặt Zero-Bypass Gate, khôi phục phiên ngắt quãng. |

---

## 📊 5. Hiệu Suất & Đo Lường Tiết Kiệm Token (`scripts/token_benchmark.py`)

Đo trực tiếp bằng `python scripts/token_benchmark.py tests/fixtures/golden-sample-project` và đối chiếu `git show` trên kho mã nguồn *(ước lượng chuẩn hóa `~4 chars/token`; tiếng Việt có mật độ token thực tế cao hơn 1.2×–1.4× trên SentencePiece)*:

| Hạng mục đo | Trước tối ưu (Baseline) | Sau tối ưu (Optimized) | Mức giảm | Loại dữ liệu |
| :--- | :---: | :---: | :---: | :---: |
| **Skill nặng nhất (`playwright-investigation`)** | 5,084t *(đỉnh 6,282t)* | **1,926t** | **-62.1%** *(-69.3%)* | `ESTIMATED` (Repo thật) |
| **Tổng tài liệu Markdown (`skills/` + `references/` + root)** | 55,898t *(24 files)* | **51,415t** *(27 files)* | **-4,483t** | `ESTIMATED` (Repo thật) |
| **Nạp ngữ cảnh AST (`CodeGraph` vs đọc full file)** | 44t | **17t** | **-61.4%** | `ESTIMATED` (Fixture) |
| **Lưu ảnh bằng chứng UI (3 ảnh: Base64 vs `evidence/`)** | 9,600t | **54t** | **-99.4%** | `ESTIMATED` (Isolated) |
| **Phiên chạy workload `checkout` (Input / Tool Calls / Time)** | 38,450t · 8.5 calls · 14.5s | **12,525t · 4.0 calls · 5.88s** | **-67.43%** | `BENCHMARK` (N=2 runs) |

*Cơ chế tiết kiệm runtime bổ sung:* tra schema bằng `export_testcases.py --schema` (tránh đọc 594 dòng script ~6,810t), gộp lệnh trạng thái `state_manager.py step-complete`, và nén stdout qua `--compact`.

---

## 🚀 6. Bắt Đầu Nhanh (3 Bước)

### Bước 1: Cài đặt công cụ nền tảng (Chỉ chạy 1 lần)
```powershell
pip install -r requirements-dev.txt
npm install -g @colbymchenry/codegraph playwright
npx playwright install chromium
```

### Bước 2: Kiểm tra xác thực kiến trúc hệ thống
```powershell
python scripts/validate_system.py --compact
# Kết quả mong đợi: [SUCCESS] 9/9 PASS, 0 WARN (exit code 0)
```

### Bước 3: Ra lệnh cho Google Antigravity Agent
Trong cửa sổ chat Google Antigravity, gõ lệnh yêu cầu kiểm thử phân hệ mong muốn:
```text
Hãy thực hiện kiểm thử phân hệ "Quản lý Đơn hàng" (Order Management) theo chế độ standard.
```
Agent sẽ tự động kích hoạt chuỗi 13 kỹ năng, dừng xin ý kiến tại 2 Chốt Chặn Người Dùng và bàn giao file Excel cùng mã kiểm thử Playwright hoàn chỉnh.

---

<div align="center">
  <b>QA Agent Testing System — Plugin Kiểm Thử Phần Mềm Chuyên Biệt Cho Google Antigravity</b>
</div>
