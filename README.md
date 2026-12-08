# QA Agent Testing System

<div align="center">

![Platform: Google Antigravity Only](https://img.shields.io/badge/Platform-Google_Antigravity_Only-4285F4?style=for-the-badge&logo=google&logoColor=white)
![Version: v1.2.0](https://img.shields.io/badge/Version-v1.2.0-0EA5E9?style=for-the-badge)
![Engine: CodeGraph](https://img.shields.io/badge/Core_Engine-CodeGraph_SQLite-2563EB?style=for-the-badge&logo=sqlite&logoColor=white)
![Automation: Playwright](https://img.shields.io/badge/Execution-Playwright_CLI_&_MCP_Hybrid-2EAD33?style=for-the-badge&logo=playwright&logoColor=white)
![Skills: 14 Skills](https://img.shields.io/badge/Skills-14_Skills-2563EB?style=for-the-badge)
![Test Suite: 256 Passed](https://img.shields.io/badge/Test_Suite-256_PASSED-16A34A?style=for-the-badge)
![Architecture: 9/9 Validated](https://img.shields.io/badge/Architecture-9%2F9_VALIDATED-0D9488?style=for-the-badge)

**Hệ Thống Trợ Lý Kiểm Thử Phần Mềm Dành Riêng Cho Google Antigravity (`gg anti`)**

*"Hiểu đúng code $\rightarrow$ Chạy thử tận mắt $\rightarrow$ Chờ người duyệt Excel tiếng Việt $\rightarrow$ Mới viết Playwright tự động."*

</div>

> [!IMPORTANT]
> **DÀNH RIÊNG CHO GOOGLE ANTIGRAVITY:**  
> Toàn bộ `14` Skills, máy trạng thái FSM (`.qa-state*.json`), Subagent (`api-investigator`), Lifecycle Hooks (`hooks.json`) và CLI toàn cục `qa-agent` được thiết kế cho kiến trúc plugin của **Google Antigravity**. Không copy `scripts/` vào repo dự án sản phẩm.

---

## 🚀 1. Bắt Đầu Nhanh Cho Người Mới (3 Phút)

**Yêu cầu:** Python `>= 3.10`, Node.js (`npm`), Git và **Google Antigravity**.

### Bước 1: Cài đặt Plugin (chỉ 1 lần / máy)
```powershell
# 1. Clone vào thư mục plugins của Google Antigravity
git clone https://github.com/Dang-nhut-tan/QA-skill.git "$env:USERPROFILE\.gemini\config\plugins\qa-agent-system"

# 2. Cài CLI `qa-agent` & hook `qa-agent-hook` ở chế độ editable (-e) để dễ cập nhật
pip install -e "$env:USERPROFILE\.gemini\config\plugins\qa-agent-system"

# (Tùy chọn) Hỗ trợ đọc spec Word/PDF/Excel (MarkItDown) hoặc chạy pytest bộ test của plugin
# pip install -e "$env:USERPROFILE\.gemini\config\plugins\qa-agent-system[docs,dev]"

# 3. Cài CodeGraph CLI và Playwright + Chromium
npm install -g @colbymchenry/codegraph playwright
npx playwright install chromium
```
*(Trên macOS/Linux thay `"$env:USERPROFILE"` bằng `~`.)*

### Bước 2: Kiểm tra cài đặt từ bất kỳ thư mục nào
```powershell
qa-agent validate --compact
# Kết quả chuẩn: [SUCCESS] 9/9 PASS, 0 WARN (exit code 0)
```
Mở **Plugins / Customizations** trong Google Antigravity để chắc chắn `qa-agent-system` đang bật.

### Bước 3: Chọn mô hình thư mục làm việc

| Cách dùng | Khi nào chọn? | Thiết lập |
| :--- | :--- | :--- |
| **Cách A — Tách riêng Repo QA & Repo Dev** *(Khuyên dùng)* | Bạn **không được** (hoặc không muốn) đẩy file test/Excel/Playwright vào repo code của Dev. | Chỉ cần nói với AI: **`init-project`**, hoặc chạy 1 lệnh:<br>`qa-agent workspace init --source ../stalent-bule --dir ../stalent-qa --write-agents-md --git-init --no-comments` |
| **Cách B — Làm trực tiếp trong 1 Repo** | Dự án cho phép lưu test & tài liệu QA chung với source code. | Mở thẳng repo dự án trong Google Antigravity và ra lệnh. |

**Cơ chế bảo vệ khi tách repo (`qa-workspace.json`):**
- **Repo Dev (`source_root`):** Được hook `PreToolUse` khóa **chỉ đọc** (chặn mọi `write_file`/`edit_file` nhắm vào `source_root`). Riêng `.codegraph/` **chỉ chạy ở repo Dev** và được tự động ẩn bằng `<source_root>/.git/info/exclude` (không đụng `.gitignore` của Dev; nếu repo Dev bị khóa read-only hoàn toàn, hệ thống tự chuyển sang AST fallback).
- **Repo QA (`qa_root`):** Lưu toàn bộ `.qa-state*.json`, `*-context.md`, `*-gaps.md`, `evidence/`, `*-testcases.xlsx` và code Playwright để bạn `git push` lên GitHub QA sạch sẽ.
- **Tùy chọn `--no-comments` (`PW-006`):** Chặn `//` và `/* ... */` trong file `.spec.*` / `.page.*` trên cả hook `PreToolUse` lẫn `qa-agent quality-gate` (không bắt nhầm `https://` trong chuỗi hoặc regex literal).

---

## ⚡ 2. Ba Chế Độ Chạy & Cách Ra Lệnh

Mở workspace dự án (hoặc `qa_root`) trong Google Antigravity và chat trực tiếp:

| Chế độ | Khi nào dùng | Câu lệnh mẫu | Đầu ra chính |
| :--- | :--- | :--- | :--- |
| **`quick`** *(≤ 60s)* | Hotfix, review PR, kiểm tra nhanh 1 luồng | `Chạy Fast-Track QA Audit (quick mode) cho module đang mở.` | Báo cáo QA Flash trên chat + ảnh chứng minh (không xuất Excel). |
| **`standard`** *(5–15p)* | Tính năng nghiệp vụ thông thường | `Hãy kiểm thử phân hệ "Đăng nhập" theo chế độ standard.` | `*-context.md` + `*-gaps.md` (kèm ảnh khoanh đỏ) + Excel tiếng Việt $\rightarrow$ **Dừng Gate 2** $\rightarrow$ Playwright POM. |
| **`critical`** | Thanh toán, tài chính, phân quyền (RBAC) | `Kiểm thử phân hệ Thanh toán theo chế độ critical trên staging.` | Full luồng + chạy song song UI & API + Production Safety Gate + concurrency ≤ 5 req/s. |
| **Tiếp tục phiên dở** | Sau khi tắt máy / mở chat mới | `Kiểm tra trạng thái .qa-state.json và tiếp tục quy trình QA.` | Khôi phục đúng bước đang làm dở qua `SessionStart` hook. |

---

## 🔄 3. Quy Trình 8 Bước (`Step 0 → Step 7`) & 2 Chốt Kiểm Soát

```mermaid
flowchart TD
    START(["🚀 Bạn giao tính năng cần kiểm thử"])
    B0["Bước 0 · Tiếp nhận yêu cầu & benchmark ngành"]
    B1["Bước 1 · Đọc code AST & vẽ sơ đồ luồng non-IT"]
    B2["Bước 2 · Soi lỗ hổng & rủi ro (tách GUARD vs GAP)"]
    C1{"🟡 CHỐT 1 (Tùy chọn)\nSpec có mâu thuẫn?"}
    H1["💬 Hỏi BA / PO chốt nghiệp vụ"]
    B3["Bước 3 · Chạy thử sống UI/API (BẮT BUỘC)\nNhúng 2–3 ảnh khoanh đỏ vào <module>-gaps.md"]
    B4["Bước 4 · Thiết kế test case ISTQB + McCabe V(G)"]
    B5["Bước 5 · Kiểm tra truy vết 100% & xuất Excel tiếng Việt"]
    C2{"🔴 CHỐT 2 (BẮT BUỘC DỪNG)\nBạn duyệt file Excel (khớp SHA-256)?"}
    DONE_M(["📋 Dừng để test thủ công"])
    B6["Bước 6 · Viết Playwright Senior POM + Quality Gate"]
    B7["Bước 7 · Chạy CLI, tự sửa tối đa 2 vòng & tổng kết"]
    DONE_A(["🎉 Hoàn tất bàn giao"])

    START --> B0 --> B1 --> B2 --> C1
    C1 -->|"Cần làm rõ"| H1 --> B3
    C1 -->|"Đã rõ"| B3
    B3 --> B4 --> B5 --> C2
    C2 -->|"Chưa — sửa lại"| B4
    C2 -->|"Duyệt để test tay"| DONE_M
    C2 -->|"Duyệt viết Automation"| B6 --> B7 --> DONE_A
```

| Bước | Hệ thống làm gì? | Đầu ra & Luật khóa cứng |
| :---: | :--- | :--- |
| **0** | Tiếp nhận yêu cầu, chạy CodeGraph preflight, tham khảo luồng chuẩn ngành. | `.qa-state*.json` (`INITIALIZED`), `industry-benchmark-flows.md` |
| **1** | Quét AST có giới hạn trần (`DISCOVERY_INCOMPLETE` nếu chạm trần), vẽ **sơ đồ Mermaid thuần tiếng Việt nghiệp vụ** cho người non-IT. | `<module>-context.md` |
| **2** | Đối chiếu code với spec, tách rạch ròi chốt bảo vệ đúng (`GUARD-xxx PASS`) và lỗ hổng nghi ngờ (`GAP-xxx`). | `<module>-gaps.md` |
| **3** | **Zero-Bypass:** Chạy thật bằng Playwright CLI/MCP (`3A`) và subagent `api-investigator` (`3B`), chụp **2–3 ảnh khoanh đỏ `evidence/*.png`** nhúng thẳng vào `<module>-gaps.md` (không sinh `tests/repro/` hay `bug-report.md` thừa), che token `***REDACTED***`. | `<module>-gaps.md` cập nhật + kiểm tra bằng `qa-agent verify-images` |
| **4** | Thiết kế test case theo ISTQB Tier S/M/L (không ép quota số lượng) và phủ hết `PATH-01..N` (`Unique > White-Box Baseline`). | Danh sách test case **tiếng Việt nghiệp vụ** |
| **5** | Kiểm tra truy vết 2 chiều 100% (`qa-agent traceability`) & đường đi (`qa-agent path-coverage`), xuất Excel 3 sheet tiếng Việt. | `<module>-testcases.xlsx` $\rightarrow$ **Dừng tại Human Gate 2** |
| **6** | Chỉ chạy sau khi bạn duyệt Excel (**khớp SHA-256 + `approved_by == "human"`**). Tái sử dụng POM qua `qa-agent discover`, viết Playwright chuẩn Senior. | `tests/**/*.spec.ts` đạt **`0 BLOCK`** ở `qa-agent quality-gate` |
| **7** | Chạy Playwright CLI, phân loại lỗi script vs lỗi app (tự sửa tối đa 2 vòng), đề xuất bài học vào `.qa-learnings.json`. | `automation-summary.md` (`COMPLETED`) |

---

## 📦 4. Thành Phần Hệ Thống (`14` Skills, Subagent, Hooks & CLI)

- **14 Skills ([`skills/`](skills/)):** `init-project` *(tách repo QA/Dev 1 lệnh)*, `module-intake`, `codegraph-context-discovery`, `requirement-gap-analysis`, `gap-reproduction`, `playwright-investigation`, `api-investigation`, `testcase-design`, `testcase-review-export`, `automation-readiness`, `automation-implementation`, `test-execution-debugging`, `continuous-learning`, `workflow-orchestrator`.
- **Subagent ([`agents/api-investigator.md`](agents/api-investigator.md)):** Chạy kiểm chứng API trực tiếp ở Step 3B và che sạch credential.
- **Antigravity Hooks ([`hooks.json`](hooks.json)) & Git Hook ([`scripts/hooks/pre-commit`](scripts/hooks/pre-commit)):**
  - `SessionStart`: Nạp thẻ khôi phục 7 dòng từ `.qa-state*.json` và báo ngữ cảnh Dual-Root.
  - `PreToolUse` (`write_file|edit_file`): Chặn ghi vào `source_root` (nếu Dual-Root) và chặn `waitForTimeout`, `networkidle`, `.only`, thiếu `await`, secret, `PW-006` (`no_comments`).
- **Tài liệu mẫu đầu ra:** Xem [`examples/order-management/`](examples/order-management/) (`module-context.md`, `order-gaps.md`, `order.pom.spec.ts`).

### Các lệnh `qa-agent` hay dùng
```powershell
qa-agent validate --compact                              # Kiểm tra 9 hạng mục sức khỏe hệ thống
qa-agent workspace init --source ../dev-repo --dir ../qa-repo --write-agents-md --git-init --no-comments
qa-agent workspace show                                  # Xem cấu hình source_root / qa_root hiệu lực
qa-agent discover "<action>" --scope src                 # Tìm hàm / Page Object có sẵn
qa-agent quality-gate tests/                             # Quét Quality Gate (PW-001..006, SEC, PY, ARCH, QA)
qa-agent quick-audit --module Order --target src/order.ts --compact
git -C "$env:USERPROFILE\.gemini\config\plugins\qa-agent-system" pull   # Cập nhật plugin
```

---

## 🧪 5. Bộ Đề Eval Chuẩn & Đo Lường Hiệu Suất (`qa-agent eval`, `qa-agent benchmark`)

1. **Mini-app Benchmark ([`evals/voucher-mini-app/`](evals/voucher-mini-app/)) & Đáp án gốc ([`evals/ground_truth.json`](evals/ground_truth.json)):**
   - Cài sẵn **3 bug thật** (`BUG-001` Client–Server Drift bỏ qua `expired`/`stock <= 0`, `BUG-002` sai `quantity` gây cộng ngược/âm điểm, `BUG-003` UI nuốt lỗi `500`) và **2 chốt bảo vệ đúng** (`GUARD-001` chặn `403`, `GUARD-002` chặn đổi trùng `409`).
   - Chấm điểm & so sánh A/B giữa 2 phiên bản Skill hoặc 2 model AI (`50%` Recall + `30%` Guard Precision + `20%` Code Grounding):
     ```powershell
     qa-agent eval --gaps run-a-gaps.md --label "Model A" --json -o run-a.json
     qa-agent eval --gaps run-b-gaps.md --label "Model B" --baseline run-a.json -o eval-report.md
     ```
2. **Hiệu suất tiết kiệm Token (`qa-agent benchmark`):**
   - Ngữ cảnh nạp sẵn mỗi phiên (`13` frontmatters + `rules/AGENTS.md`): `1,883t` $\rightarrow$ **`849t` (`-54.9%`)**.
   - Lưu 3 ảnh `evidence/` trên đĩa thay vì Base64: `9,600t` $\rightarrow$ **`54t` (`-99.4%`)**.
   - Workload `checkout` (N=2 runs): `38,450t` $\rightarrow$ **`12,525t` (`-67.43%`)**.

---

<div align="center">
  <b>QA Agent Testing System — Google Antigravity Plugin</b>
</div>
