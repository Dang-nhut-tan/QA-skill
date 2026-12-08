# QA Agent Testing System

<div align="center">

![Platform: Google Antigravity Only](https://img.shields.io/badge/Platform-Google_Antigravity_Only-4285F4?style=for-the-badge&logo=google&logoColor=white)
![Engine: CodeGraph](https://img.shields.io/badge/Core_Engine-CodeGraph_SQLite-2563EB?style=for-the-badge&logo=sqlite&logoColor=white)
![Automation: Playwright](https://img.shields.io/badge/Execution-Playwright_CLI_&_MCP_Hybrid-2EAD33?style=for-the-badge&logo=playwright&logoColor=white)
![Skills: 13 Canonical Skills](https://img.shields.io/badge/Skills-13_Canonical_Skills-2563EB?style=for-the-badge)
![Security: Recursive Redaction](https://img.shields.io/badge/Security-Recursive_Redaction-EA580C?style=for-the-badge)
![Test Suite: Automated Regression Suite](https://img.shields.io/badge/Test_Suite-244_PASSED-16A34A?style=for-the-badge)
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
| **⚡ `quick`** *(Fast-Track)* | Triage lỗi, hotfix, PR review<br>⏱️ **≤ 60s** (thực tế ~3.6s) | • Targeted AST Discovery (depth 1–3) & Audit 5 nhóm ức chế người dùng.<br>• Xác minh thực tế 1–2 lỗi cao nhất kèm 2–3 ảnh chú thích tô đỏ (`evidence/`).<br>• Báo cáo QA Flash trực tiếp trên chat (không xuất Excel). |
| **📋 `standard`** *(Tiêu chuẩn)* | Kiểm thử phân hệ thông thường<br>⏱️ **5 – 15 phút** | • Khám phá CodeGraph toàn diện & đối chiếu chuẩn ngành (Industry Benchmark).<br>• **Hard Gate Zero-Bypass:** Bắt buộc kiểm chứng UI/API tại Step 3.<br>• Xuất file Excel 3-sheet 13 cột Pastel Badges; dừng xin duyệt tại Chốt Hài Lòng. |
| **🛡️ `critical`** *(Trọng yếu)* | Thanh toán, tài chính, RBAC<br>⏱️ Toàn diện | • Toàn bộ tính năng Standard + Dual-Track song song (cả UI và API).<br>• **Production Safety Gate:** Chặn đứng thao tác sửa đổi trên Production.<br>• Concurrency Burst Cap ≤ 5 req/s (chống DoS); lưu trữ regression guards. |

---

## 🔄 2. Quy Trình 8 Bước & 2 Chốt Chặn Kiểm Soát Người Dùng

> Hệ thống vận hành theo nguyên tắc **“Hiểu đúng code $\rightarrow$ Chạy thử tận mắt $\rightarrow$ Chờ người duyệt $\rightarrow$ Mới viết tự động”** — đảm bảo AI không bao giờ đoán mò hay tự ý hành động.

```mermaid
flowchart TD
    START(["🚀 Bắt đầu: Bạn giao tính năng cần kiểm thử"])
    B0["1️⃣ Bước 0 · Tiếp nhận yêu cầu\nĐọc tài liệu & tham khảo sản phẩm chuẩn ngành"]
    B1["1️⃣ Bước 1 · Vẽ bản đồ tính năng\nĐọc mã nguồn thật & dựng sơ đồ luồng hoạt động"]
    B2["1️⃣ Bước 2 · Soi lỗi & điểm gây khó chịu\nTìm chỗ code lệch tài liệu & điểm người dùng dễ bực"]
    C1{"🟡 CHỐT 1 (Tùy chọn)\nTài liệu có chỗ nào mâu thuẫn?"}
    H1["💬 Hỏi BA / PO chốt nghiệp vụ"]
    B3["2️⃣ Bước 3 · Chạy thử tận mắt (BẮT BUỘC)\nMở web & API xác minh lỗi thật, chụp ảnh khoanh đỏ"]
    B4["3️⃣ Bước 4 · Thiết kế kịch bản kiểm thử\nPhủ đủ mọi nhánh luồng, giá trị biên & tình huống xấu"]
    B5["3️⃣ Bước 5 · Kiểm tra chéo & Xuất Excel\nĐảm bảo không sót yêu cầu, không trùng lặp"]
    C2{"🔴 CHỐT 2 (BẮT BUỘC DỪNG)\nBạn xem file Excel — đã hài lòng chưa?"}
    DONE_M(["📋 Dừng để bạn tự kiểm thử thủ công"])
    B6["4️⃣ Bước 6 · Viết kịch bản chạy tự động\nTái sử dụng phiên đăng nhập & kiểm tra chất lượng code"]
    B7["4️⃣ Bước 7 · Chạy thử & Tự rút kinh nghiệm\nChạy lặp chống chập chờn, đề xuất bài học chờ duyệt"]
    DONE_A(["🎉 Hoàn tất bàn giao bộ kiểm thử"])

    START --> B0
    B0 --> B1
    B1 --> B2
    B2 --> C1
    C1 -->|"Có — cần hỏi lại"| H1
    H1 --> B3
    C1 -->|"Rõ ràng rồi"| B3
    B3 --> B4
    B4 --> B5
    B5 --> C2
    C2 -->|"Chưa — sửa lại"| B4
    C2 -->|"Hài lòng — test tay"| DONE_M
    C2 -->|"Hài lòng — chạy tự động"| B6
    B6 --> B7
    B7 --> DONE_A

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
| **3** | **Bắt buộc chạy thử trực tiếp** trên trình duyệt và API để chứng minh lỗi có thật, chụp 2–3 ảnh khoanh đỏ + chữ chú thích. | Cập nhật thẳng `<module>-gaps.md` kèm 2–3 ảnh `evidence/` & log DevTools/API (không tạo file bug report riêng hay code `--headed`) |
| **4** | Thiết kế bộ kịch bản kiểm thử phủ đủ mọi nhánh luồng và giá trị biên bằng ngôn ngữ dễ hiểu. | Bộ testcase đầy đủ, không trùng lặp |
| **5** | Tự kiểm tra độ phủ 100%, xuất file Excel 3 sheet đẹp mắt rồi **dừng lại chờ bạn duyệt**. | File `<module>-testcases.xlsx` (Khóa chữ ký SHA-256) |
| **6** | Chỉ khi bạn đồng ý mới viết mã Playwright tự động chuẩn Senior và tự quét sạch lỗi code. | Bộ mã kiểm thử tự động `tests/specs/` sạch 0 lỗi |
| **7** | Chạy thực tế trên trình duyệt, tự sửa lỗi locator (tối đa 2 lần) và đề xuất bài học cho lần sau. | Báo cáo chạy xanh & bài học tích lũy (chờ bạn duyệt) |

---

## 🎭 3. Bằng Chứng Ảnh Chú Thích Trong `<module>-gaps.md` & Kiến Trúc Lai Playwright

1. **2–3 ảnh chú thích từng bước nhúng thẳng vào `<module>-gaps.md` (`evidence/`):**
   * Khi xác minh bug sống ở Step 3 qua **Playwright CLI** hoặc **Playwright MCP**, agent dùng helper chuẩn hóa [`templates/playwright-annotate-helper.js`](templates/playwright-annotate-helper.js) (`captureAnnotatedScreenshot`) để chụp **2–3 ảnh** đã tải xong với khung đỏ `#dc2626` + nhãn tiếng Việt ở bước gây lỗi và khung cam `#b45309` ở bước trung gian/kết quả, nhúng trực tiếp dưới từng `GAP-xxx` trong `<module>-gaps.md`, rồi kiểm chứng 100% ảnh tồn tại bằng `qa-agent verify-images <module>-gaps.md`.
   * **Gọn file & không sinh code thừa ở Step 3:** Không đẻ thêm file `<module>-bug-report.md` và không viết code Playwright `--headed` (`tests/repro/`) ở Step 3 — bộ mã Playwright POM chính thức chỉ được viết ở **Step 6** sau khi bạn duyệt file Excel tại Gate 2.
2. **Playwright MCP (`browser_*`) — Dự phòng:**
   * Kích hoạt khi kiểm thử hộp đen trên môi trường không có shell CLI hoặc DOM bị obfuscate.

---

## 📦 4. Bảng 13 Kỹ Năng Chuẩn Tắc (13 Canonical Skills)

| Kỹ năng (Skill) | Vai trò chính |
| :--- | :--- |
| [`module-intake`](skills/module-intake/SKILL.md) | Khởi tạo workflow, nạp tài liệu, nghiên cứu đối chiếu chuẩn ngành. |
| [`codegraph-context-discovery`](skills/codegraph-context-discovery/SKILL.md) | Quét cây gọi hàm BFS, trích xuất data model, sinh sơ đồ Mermaid luồng chuẩn. |
| [`requirement-gap-analysis`](skills/requirement-gap-analysis/SKILL.md) | Đối chiếu spec vs code, lập danh mục kẽ hở đánh số kèm phân tích rủi ro UX & kỹ thuật. |
| [`gap-reproduction`](skills/gap-reproduction/SKILL.md) | Chuẩn Step 3: chụp 2–3 ảnh chú thích tô đỏ (`evidence/`) nhúng thẳng vào `<module>-gaps.md` (không `--headed`/`--debug`, không `bug-report.md`). |
| [`playwright-investigation`](skills/playwright-investigation/SKILL.md) | Kiểm chứng UI sống (Step 3A), thu hoạch DevTools, nhúng 2–3 ảnh chú thích trực tiếp vào `<module>-gaps.md`. |
| [`api-investigation`](skills/api-investigation/SKILL.md) | Kiểm chứng API/RPC trực tiếp (Step 3B), phát hiện bypass UI & race condition (≤ 5 req đồng thời), nhúng bằng chứng HTTP vào `<module>-gaps.md`. |
| [`testcase-design`](skills/testcase-design/SKILL.md) | Thiết kế testcase Coverage-First + ISTQB (EP, BVA, State Transition, Decision Table, không fix cứng số lượng) & đường dẫn độc lập Grey-Box. |
| [`testcase-review-export`](skills/testcase-review-export/SKILL.md) | Kiểm toán RTM (`qa-agent traceability`) + Grey-Box Path (`qa-agent path-coverage`), xuất Excel 3-sheet $\rightarrow$ **Dừng tại Gate 2**. |
| [`automation-readiness`](skills/automation-readiness/SKILL.md) | Đọc Excel đã duyệt, xác thực chữ ký SHA-256, lọc `Automation Ready = Yes`, chống sửa kỳ vọng. |
| [`automation-implementation`](skills/automation-implementation/SKILL.md) | Triển khai Page Object Model theo chuẩn an toàn C1–C6 (Zero sleeps, định danh chống xung đột). |
| [`test-execution-debugging`](skills/test-execution-debugging/SKILL.md) | Chạy test Playwright CLI, chẩn đoán lỗi, tự động sửa locator (tối đa 2 lần). |
| [`continuous-learning`](skills/continuous-learning/SKILL.md) | Đúc kết kinh nghiệm dự án (propose/approve/reject) và nạp vào tri thức hệ thống. |
| [`workflow-orchestrator`](skills/workflow-orchestrator/SKILL.md) | FSM Governor điều phối 14 trạng thái, khóa chặt Zero-Bypass Gate, khôi phục phiên ngắt quãng. |

---

## 📊 5. Hiệu Suất & Đo Lường Tiết Kiệm Token (`qa-agent benchmark`)

Đo trực tiếp bằng `qa-agent benchmark tests/fixtures/golden-sample-project` và đối chiếu `git show` trên kho mã nguồn *(ước lượng chuẩn hóa `~4 chars/token`; tiếng Việt có mật độ token thực tế cao hơn 1.2×–1.4× trên SentencePiece)*:

| Hạng mục đo | Trước tối ưu (Baseline) | Sau tối ưu (Optimized) | Mức giảm | Loại dữ liệu |
| :--- | :---: | :---: | :---: | :---: |
| **Ngữ cảnh nạp sẵn mỗi phiên (Always-on: 13 frontmatters + `rules/AGENTS.md`)** | 1,883t | **849t** | **-54.9%** | `ESTIMATED` (Repo thật) |
| **Skill nặng nhất (`codegraph-context-discovery`; `playwright-investigation`: 1,950t)** | 5,084t *(đỉnh 6,282t)* | **3,402t** | **-33.1%** *(-45.8%)* | `ESTIMATED` (Repo thật) |
| **Tổng tài liệu Markdown (`skills/` + `references/` + root + `agents/`, 29 files)** | 55,898t *(24 files)* | **54,476t** *(29 files)* | **-1,422t** | `ESTIMATED` (Repo thật) |
| **Nạp ngữ cảnh AST (`CodeGraph` vs đọc full file)** | 44t | **17t** | **-61.4%** | `ESTIMATED` (Fixture) |
| **Lưu ảnh bằng chứng UI (3 ảnh: Base64 vs `evidence/`)** | 9,600t | **54t** | **-99.4%** | `ESTIMATED` (Isolated) |
| **Phiên chạy workload `checkout` (Input / Tool Calls / Time)** | 38,450t · 8.5 calls · 14.5s | **12,525t · 4.0 calls · 5.88s** | **-67.43%** | `BENCHMARK` (N=2 runs) |

*Cơ chế tiết kiệm runtime bổ sung:* tra schema bằng `qa-agent export-testcases --schema` (tránh đọc 594 dòng script ~6,810t), gộp lệnh trạng thái `qa-agent state step-complete`, tra cứu tài nguyên plugin qua `qa-agent path <rel-path>`, và nén stdout qua `--compact`.

---

## 🎯 6. Ví Dụ Đầu Ra Thực Tế (`examples/order-management/`)

Xem trước bộ kết quả mẫu của một vòng kiểm thử hoàn chỉnh cho phân hệ Order Management:
* [`examples/order-management/module-context.md`](examples/order-management/module-context.md) — Ngữ cảnh AST & sơ đồ luồng Mermaid ở Step 1.
* [`examples/order-management/order-gaps.md`](examples/order-management/order-gaps.md) — Danh mục kẽ hở đánh số kèm **2–3 ảnh chụp chú thích tô đỏ nhúng trực tiếp** (`evidence/`), log DevTools/API và guard bảo vệ.
* [`examples/order-management/order.pom.spec.ts`](examples/order-management/order.pom.spec.ts) — Script Playwright POM chuẩn Senior (`test.extend()`, Component Object, `test.step()`).

---

## 🚀 7. Bắt Đầu Nhanh (Hướng Dẫn Cài Đặt & Chạy Cho Cả Team)

**Yêu cầu môi trường:** Python `>= 3.10`, Node.js (kèm `npm`), Git, và **Google Antigravity**.

### Bước 1: Cài đặt Plugin vào Google Antigravity (Chỉ chạy 1 lần / máy)
```powershell
# 1. Clone plugin vào thư mục plugins của Google Antigravity
git clone https://github.com/Dang-nhut-tan/QA-skill.git ~/.gemini/config/plugins/qa-agent-system

# 2. Cài CLI `qa-agent` & hook `qa-agent-hook` ở chế độ editable (-e) để dễ cập nhật
pip install -e ~/.gemini/config/plugins/qa-agent-system

# Tùy chọn: cài thêm MarkItDown để chuyển đổi tài liệu Word/PDF/Excel sang Markdown
# pip install -e "~/.gemini/config/plugins/qa-agent-system[docs]"

# 3. Cài CodeGraph & Playwright CLI
npm install -g @colbymchenry/codegraph playwright
npx playwright install chromium
```
*(Plugin tự động kích hoạt `rules/AGENTS.md`, `hooks.json`, 13 skills và subagent `api-investigator` khi bạn thao tác QA; có thể bật/tắt 1 chạm trong trang **Customizations** của Google Antigravity.)*

### Bước 2: Kiểm tra xác thực từ bất kỳ thư mục nào
```powershell
qa-agent validate --compact
# Kết quả mong đợi: [SUCCESS] 9/9 PASS, 0 WARN (exit code 0)
```

### Bước 3: Mở repo dự án của team trong Google Antigravity và ra lệnh
Mở **bất kỳ repo dự án sản phẩm nào** trong Google Antigravity, rồi chat trực tiếp theo nhu cầu:

* **Chế độ `quick` (Triage nhanh / review PR / soi lỗi gấp):**
  ```text
  Chạy Fast-Track QA Audit (quick mode) cho module đang mở.
  ```
* **Chế độ `standard` (Kiểm thử đầy đủ 8 bước + xuất Excel Gate 2 + Playwright POM):**
  ```text
  Hãy thực hiện kiểm thử phân hệ "Quản lý Đơn hàng" (Order Management) theo chế độ standard.
  ```
* **Chế độ `critical` (Thanh toán, tài chính, RBAC — chạy song song UI + API):**
  ```text
  Kiểm thử phân hệ Thanh toán theo chế độ critical trên môi trường staging.
  ```
* **Tiếp tục phiên bị ngắt giữa chừng:**
  ```text
  Kiểm tra trạng thái .qa-state.json và tiếp tục quy trình QA.
  ```

Agent sẽ tự động nạp quy tắc từ `rules/AGENTS.md`, gọi lệnh `qa-agent ...` xuyên dự án, tự gác cổng chất lượng test bằng `hooks.json`, dừng xin duyệt tại **Gate 2** (file Excel) và bàn giao bộ kiểm thử Playwright hoàn chỉnh.

### Bước 4: Lệnh CLI hay dùng & Cập nhật bản mới cho cả team
```powershell
# Quét chất lượng code test thủ công trước khi merge PR
qa-agent quality-gate tests/

# Chạy quick-audit trực tiếp trên 1 module/file
qa-agent quick-audit --module Order --target src/order.ts --compact

# Cập nhật plugin khi có bản mới trên GitHub (nhờ đã cài -e ở Bước 1)
git -C ~/.gemini/config/plugins/qa-agent-system pull
```
*(Lưu ý cho team: mọi file đầu ra như `.qa-state.json`, `*-gaps.md`, `evidence/`, `*-testcases.xlsx`, `.qa-learnings.json` đều nằm trong repo dự án sản phẩm, không sửa trực tiếp vào thư mục plugin.)*

---

## 🧪 8. Bộ Đề Eval Chuẩn & Tự Động Chấm Điểm AI (`qa-agent eval`, `v1.2.0`)

Để đo định lượng chất lượng phát hiện lỗi của mỗi phiên bản Skill hoặc model AI (thay vì đánh giá cảm tính):

1. **Mini-app benchmark ([`evals/voucher-mini-app`](evals/voucher-mini-app)) & đáp án gốc ([`evals/ground_truth.json`](evals/ground_truth.json)):**
   * Cài sẵn **3 bug thật** (`BUG-001` Client–Server Drift bỏ qua `expired`/`stock <= 0`, `BUG-002` sai `quantity` gây cộng ngược/âm điểm, `BUG-003` UI nuốt lỗi `500` thành thông báo thành công giả) và **2 chốt bảo vệ đúng** (`GUARD-001` chặn vai không phải `student` bằng `403`, `GUARD-002` chặn đổi trùng bằng `409`).
   * Trọng số chấm điểm: **`50%` Bug Recall** + **`30%` Guard Precision (Anti-False-Alarm)** + **`20%` Code Grounding**.
2. **Chấm điểm & so sánh A/B trực tiếp qua CLI:**
   ```powershell
   # Chấm phiên chạy A và B
   qa-agent eval --gaps run-a-gaps.md --label "Skill v1.1" --json -o run-a.json
   qa-agent eval --gaps run-b-gaps.md --label "Skill v1.2" --baseline run-a.json -o eval-report.md
   ```
3. **Đóng gói chuẩn `.whl` (`v1.2.0`):** Gói build `qa_agent_system-1.2.0-py3-none-any.whl` bao gồm đầy đủ `agents/*.md` và `evals/ground_truth.json`, được CI kiểm chứng tự động trong `venv` cô lập trên cả Linux và Windows.

---

<div align="center">
  <b>QA Agent Testing System — Plugin Kiểm Thử Phần Mềm Chuyên Biệt Cho Google Antigravity</b>
</div>
