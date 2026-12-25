# QA Agent Testing System — Hướng Dẫn Sử Dụng

<div align="center">

![Platform: Google Antigravity Only](https://img.shields.io/badge/Platform-Google_Antigravity_Only-4285F4?style=for-the-badge&logo=google&logoColor=white)
![Version: v1.2.0](https://img.shields.io/badge/Version-v1.2.0-0EA5E9?style=for-the-badge)
![Skills: 11 Skills](https://img.shields.io/badge/Skills-11_Skills-2563EB?style=for-the-badge)
![Test Suite: 285+ Passed](https://img.shields.io/badge/Test_Suite-285%2B_PASSED-16A34A?style=for-the-badge)
![Architecture: 9/9 Validated](https://img.shields.io/badge/Architecture-9%2F9_VALIDATED-0D9488?style=for-the-badge)

**Trợ lý AI kiểm thử phần mềm chạy trực tiếp trên Google Antigravity.**  
*Tư duy như một người QA thực thụ: **Đọc tài liệu & hiểu nghiệp vụ trước** → Đối chiếu mã nguồn → Tự chạy thử trên trình duyệt & API để chứng minh lỗi → Xuất Excel tiếng Việt để bạn duyệt → Chỉ viết code Playwright khi bạn gật đầu.*

</div>

> [!NOTE]
> **Triết lý cốt lõi — Tư duy như một QA Engineer thực thụ:**  
> Thay vì lao vào bấm thử mù quáng hay sinh test case máy móc, **QA Skill luôn bắt đầu bằng việc đọc tài liệu trước** (spec `.md`/`.docx`/`.pdf`/`.xlsx`, luồng chuẩn ngành & kiến trúc hệ thống). Sau khi nắm rõ *tính năng này dùng để làm gì, ai dùng, quy tắc nghiệp vụ ra sao*, AI mới đọc mã nguồn (CodeGraph AST), rà soát lỗ hổng bằng `qa-agent scan-bugs`, kiểm chứng thực tế trên UI/API (phân biệt rõ **chốt bảo vệ đúng** `GUARD-xxx` vs **lỗi thật** `GAP-xxx`), rồi mới thiết kế test case ISTQB.

> [!IMPORTANT]
> Plugin này được thiết kế **riêng cho Google Antigravity** (`11` Skills, Subagent `api-investigator`, Hooks `SessionStart` / `PreToolUse` / `PostToolUse` / `Stop` và CLI toàn cục `qa-agent`). Bạn chỉ cần cài **1 lần duy nhất** trên máy, **không cần copy `scripts/` vào từng dự án**.

---

## Mục Lục
1. [Cài đặt lần đầu (3 phút)](#1-cài-đặt-lần-đầu-3-phút)
2. [Thiết lập dự án trước khi test (Tách Repo QA vs Làm chung Repo)](#2-thiết-lập-dự-án-trước-khi-test)
3. [Cách sử dụng hằng ngày (Copy & dán câu lệnh mẫu)](#3-cách-sử-dụng-hằng-ngày-copy--dán-câu-lệnh-mẫu)
4. [Trải nghiệm từng bước từ lúc giao việc đến lúc nhận Playwright](#4-trải-nghiệm-từng-bước-từ-lúc-giao-việc-đến-lúc-nhận-playwright)
5. [Bạn sẽ nhận được những file gì?](#5-bạn-sẽ-nhận-được-những-file-gì)
6. [Các chốt an toàn giúp AI không làm hỏng dự án](#6-các-chốt-an-toàn-giúp-ai-không-làm-hỏng-dự-án)
7. [Bảng tra nhanh lệnh CLI `qa-agent` & cách cập nhật](#7-bảng-tra-nhanh-lệnh-cli-qa-agent--cách-cập-nhật)
8. [Câu hỏi thường gặp (FAQ)](#8-câu-hỏi-thường-gặp-faq)

---

## 1. Cài Đặt Lần Đầu (3 Phút)

**Yêu cầu trên máy:** Python `>= 3.10`, Node.js (`npm`), Git và **Google Antigravity**.

### Bước 1: Tải plugin & cài CLI `qa-agent`

**Trên Windows (PowerShell):**
```powershell
# 1. Clone plugin vào đúng thư mục plugins của Google Antigravity
git clone https://github.com/Dang-nhut-tan/QA-skill.git "$env:USERPROFILE\.gemini\config\plugins\qa-agent-system"

# 2. Cài CLI toàn cục `qa-agent` và `qa-agent-hook`
pip install -e "$env:USERPROFILE\.gemini\config\plugins\qa-agent-system"

# (Tùy chọn) Nếu bạn thường gửi file spec Word/PDF/Excel cho AI đọc:
# pip install -e "$env:USERPROFILE\.gemini\config\plugins\qa-agent-system[docs]"

# 3. Cài CodeGraph (đọc cấu trúc code) và Playwright (chạy thử trình duyệt)
npm install -g @colbymchenry/codegraph playwright
npx playwright install chromium
```

**Trên macOS / Linux (Bash/Zsh):**
```bash
git clone https://github.com/Dang-nhut-tan/QA-skill.git ~/.gemini/config/plugins/qa-agent-system
pip install -e ~/.gemini/config/plugins/qa-agent-system
npm install -g @colbymchenry/codegraph playwright
npx playwright install chromium
```

### Bước 2: Kiểm tra hệ thống đã sẵn sàng
Mở terminal ở bất kỳ thư mục nào và chạy:
```powershell
qa-agent validate --compact
```
Nếu thấy dòng cuối là **`[SUCCESS] 9/9 PASS, 0 WARN`** → Cài đặt thành công!  
Sau đó mở **Plugins Manager** trong Google Antigravity để kiểm tra plugin **`qa-agent-system`** đang ở trạng thái **Enabled**.

---

## 2. Thiết Lập Dự Án Trước Khi Test

Tùy quy định của công ty, bạn chọn **1 trong 2 cách** dưới đây:

### Cách 1 (Khuyên dùng): Tách riêng Repo QA khỏi Repo Dev
Dùng khi bạn **không muốn làm bẩn repo code của Dev** bằng file Excel, ảnh lỗi, `.qa-state.json` hay code Playwright.

**Cách nhanh nhất — nhờ AI tự tạo (Skill `init-project`):**
1. Mở Google Antigravity (ở repo Dev hoặc bất kỳ đâu) và nhắn cho AI:
   > *"init dự án cho repo Dev ở `C:\work\my-app`, tạo repo QA ở `C:\work\my-app-qa` và cấm comment trong file Playwright."*
2. AI sẽ tự chạy đúng 1 lệnh khởi tạo (hoặc bạn có thể tự chạy trong terminal):
   ```powershell
   qa-agent workspace init --source "C:\work\my-app" --dir "C:\work\my-app-qa" --write-agents-md --git-init --no-comments
   ```
   *(Bỏ `--no-comments` nếu team bạn vẫn cho phép viết comment trong file `.spec.ts`.)*
3. **Đóng thư mục Dev và mở thư mục QA (`C:\work\my-app-qa`)** trong Google Antigravity để làm việc.

> [!TIP]
> Khi làm trong thư mục QA (`qa_root`), AI vẫn **tự đọc được code của Dev** (`source_root`) nhưng bị hook khóa **chỉ đọc** (không thể sửa nhầm file của Dev). Mọi file báo cáo, Excel, ảnh chụp và Playwright đều nằm gọn trong `my-app-qa` để bạn `git push` lên GitHub QA riêng.

### Cách 2: Chạy trực tiếp trong cùng 1 Repo
Nếu dự án cho phép lưu tài liệu test và Playwright chung với mã nguồn, bạn chỉ cần mở thẳng thư mục dự án trong Google Antigravity là chạy được ngay.

### Cấu hình tài khoản test (nếu cần AI tự đăng nhập trang web)
Tạo file `.env.local` (đã được `.gitignore` tự động bỏ qua) trong thư mục làm việc của bạn:
```env
STAGING_URL=http://localhost:3000
TEST_USER=tester@example.com
TEST_PASSWORD=your_test_password
```
*(Hệ thống **tuyệt đối không** lưu mật khẩu vào `.qa-state*.json` hay file báo cáo.)*

---

## 3. Cách Sử Dụng Hằng Ngày (Copy & Dán Câu Lệnh Mẫu)

Bạn không cần nhớ tên skill hay lệnh phức tạp — chỉ cần mở chat trong Google Antigravity và nhắn tự nhiên theo các tình huống sau:

| Tình huống | Chế độ | Câu lệnh mẫu (Copy & dán vào chat) | Khi nào nên dùng? |
| :--- | :---: | :--- | :--- |
| **Test trọn vẹn 1 tính năng** | `standard` | `Hãy kiểm thử phân hệ "Đổi quà" theo chế độ standard. URL chạy thử: http://localhost:3000` | Tính năng mới, chức năng nghiệp vụ đầy đủ cần file Excel tiếng Việt & Playwright. |
| **Soát lỗi nhanh trước khi merge** | `quick` *(≤ 60s)* | `Chạy quick mode soát nhanh luồng đặt hàng trong file src/features/order.ts` | Hotfix, review PR gấp, chỉ cần báo cáo lỗi nhanh (không cần xuất Excel). |
| **Test tính năng nhạy cảm / tiền bạc** | `critical` | `Kiểm thử phân hệ "Thanh toán" theo chế độ critical trên staging, kiểm tra cả phân quyền và bấm đúp.` | Thanh toán, hóa đơn, ví điểm, phân quyền (RBAC), bảo mật dữ liệu. |
| **Làm dở, hôm sau chạy tiếp** | Resume | `Kiểm tra trạng thái .qa-state và tiếp tục quy trình QA.` | Khi bạn tắt máy, đổi phiên chat mới hoặc vừa sửa xong file Excel. |
| **Viết phiếu báo lỗi (GitHub Issue)** | On-demand (`bug-reporting`) | `Viết phiếu báo lỗi chuẩn GitHub Issue cho GAP-01 trong voucher-gaps.md` *(hoặc dán log/ảnh lỗi trực tiếp)* | Khi cần copy-paste phiếu lỗi sạch (đã che secret) hoặc đẩy lên GitHub Issues / Jira / ClickUp. |
| **Lưu kinh nghiệm lỗi hay gặp** | `/learn` | `Lưu bài học này lại bằng /learn để lần sau gặp lỗi tương tự tự tránh.` | Khi AI vừa xử lý xong một lỗi locator/timing đặc thù của dự án. |

> [!NOTE]
> Nếu bạn có file tài liệu đặc tả (`.docx`, `.pdf`, `.xlsx`, `.md`), hãy đính kèm hoặc chỉ đường dẫn ngay trong câu lệnh đầu tiên (ví dụ: *"dùng spec tại `docs/voucher-spec.docx`"*).

---

## 4. Trải Nghiệm Từng Bước Từ Lúc Giao Việc Đến Lúc Nhận Playwright

Khi bạn chạy chế độ **`standard`** hoặc **`critical`**, hệ thống tự động đi qua 8 bước và **luôn dừng lại chờ bạn quyết định** tại chốt duyệt Excel:

```mermaid
flowchart TD
    START(["🚀 Bạn nhắn tính năng cần test"])
    B0["Bước 0 · Đọc tài liệu / spec trước, hiểu nghiệp vụ, chuẩn ngành & môi trường"]
    B1["Bước 1 · Đối chiếu code AST & vẽ sơ đồ luồng tiếng Việt dễ hiểu"]
    B2["Bước 2 · Quét hotspot (scan-bugs) & phân biệt Chốt đúng (GUARD) vs Lỗi nghi ngờ (GAP)"]
    C1{"🟡 Chốt 1 (Tùy chọn)\nNghiệp vụ có mâu thuẫn?"}
    H1["💬 Bạn / BA chốt lại yêu cầu"]
    B3["Bước 3 · AI tự chạy thử trên trình duyệt & API\nChụp 2–3 ảnh khoanh đỏ nhúng vào báo cáo lỗi"]
    B4["Bước 4 · Thiết kế test case (ISTQB + phủ luồng code)"]
    B5["Bước 5 · Kiểm tra phủ 100% & xuất file Excel tiếng Việt"]
    C2{"🔴 CHỐT 2 (BẮT BUỘC DỪNG)\nBạn mở file Excel để duyệt"}
    DONE_M(["📋 Xong! Bạn dùng Excel để test tay"])
    B6["Bước 6 · Viết code Playwright POM + chạy Quality Gate 21 luật & tsc"]
    B7["Bước 7 · Chạy thử Playwright, tự sửa tối đa 2 vòng & tổng kết"]
    DONE_A(["🎉 Bàn giao bộ Automation hoàn chỉnh"])

    START --> B0 --> B1 --> B2 --> C1
    C1 -->|"Cần làm rõ"| H1 --> B3
    C1 -->|"Đã rõ"| B3
    B3 --> B4 --> B5 --> C2
    C2 -->|"Muốn sửa thêm"| B4
    C2 -->|"Chỉ cần test tay"| DONE_M
    C2 -->|"Duyệt viết Playwright"| B6 --> B7 --> DONE_A
```

### Bạn cần làm gì ở Chốt 2 (Duyệt file Excel)?
Khi AI dừng lại và gửi file `<module>-testcases.xlsx`, bạn mở file Excel bằng Microsoft Excel / Google Sheets:
1. Đọc lại các test case (viết hoàn toàn bằng **tiếng Việt nghiệp vụ** — BA, PO, Manual Tester đọc hiểu ngay).
2. Sửa lại nội dung mong đợi nếu nghiệp vụ thay đổi.
3. Chọn những test case bạn muốn tự động hóa ở cột **`Automation Ready`** (`Yes` = viết Playwright, `No` = chỉ test tay).
4. Lưu file Excel và phản hồi trong chat **1 trong 3 lựa chọn**:
   - **Nếu chỉ test tay:** *"Bộ test case ổn rồi, mình dừng ở đây để test thủ công."*
   - **Nếu muốn AI sửa thêm:** *"Bổ sung thêm case cho trường hợp nhập số âm ở dòng 8 rồi xuất lại Excel."*
   - **Nếu muốn AI viết Playwright:** *"Mình duyệt file Excel này rồi, tiến hành viết code Playwright cho các case `Automation Ready = Yes`."*

> [!IMPORTANT]
> AI **không bao giờ tự ý sửa** `Expected Result` bạn đã duyệt và **không thể lách chốt duyệt** nhờ kiểm tra mã băm SHA-256 trên file Excel thực tế.

---

## 5. Bạn Sẽ Nhận Được Những File Gì?

Sau một chu trình kiểm thử, thư mục làm việc (`qa_root`) sẽ có gọn gàng các file sau:

| File / Thư mục | Nội dung bên trong | Ai đọc? |
| :--- | :--- | :--- |
| **`module-context.md`** | Giải thích module dùng làm gì, ai dùng, kèm **sơ đồ luồng Mermaid thuần tiếng Việt không chứa code** và bản đồ hàm/API chi tiết ở phần 2. | Tester, BA, PO, Dev |
| **`<module>-gaps.md`** + **`evidence/`** | Báo cáo các điểm bảo vệ đang chạy đúng (`GUARD-xxx PASS`), các lỗi đã **chạy thử tận mắt** (`GAP-xxx`) kèm **2–3 ảnh chụp khoanh khung đỏ** và log Console/Network/API đã che mật khẩu. | Tester, BA, Dev |
| **`<module>-testcases.xlsx`** | File Excel 3 sheet (**Test Cases** 13 cột có sẵn dropdown `Pass/Fail/Pending/Skip`, **Requirement Gaps**, **Coverage Summary**) viết bằng tiếng Việt nghiệp vụ. | Manual QA, BA, PO |
| **`tests/**/*.spec.ts`** & **`pages/`** | Mã nguồn Playwright viết theo chuẩn Senior POM (`storageState`, fixture `test.extend()`, `test.step()`), tái sử dụng Page Object có sẵn và đạt `0 BLOCK` trên Quality Gate. | Automation QA, CI/CD |
| **`automation-summary.md`** | Báo cáo kết quả chạy thật của bộ Playwright (số pass/fail, thời gian chạy, lỗi đã tự sửa). | QA Lead, Dev |

*(Xem trước file đầu ra mẫu tại thư mục [`examples/order-management/`](examples/order-management/).)*

---

## 6. Các Chốt An Toàn Giúp AI Không Làm Hỏng Dự Án

1. **Bảo vệ Repo Dev tuyệt đối (Dual-Root):** Khi dùng `init-project` / `qa-workspace.json`, hook `PreToolUse` chặn mọi thao tác ghi/sửa file của AI nhắm vào `source_root`. Thư mục index `.codegraph/` được tự động ẩn bằng `<source_root>/.git/info/exclude` (không sửa `.gitignore` của Dev).
2. **Chốt an toàn Production:** AI chỉ tự động chạy request ghi/sửa/xóa (`POST`/`PUT`/`DELETE`) trên môi trường `localhost`, `127.0.0.1`, `*.test`, `dev.*`, `staging.*` và giới hạn đồng thời `≤ 5` request. Gặp domain **Production**, hệ thống tự động **DỪNG** đòi xác nhận.
3. **Không báo ảo & không bỏ qua chạy thật:**
   - Ở Bước 3 (`standard`/`critical`), AI bắt buộc phải chạy thật để xác minh lỗi, không được đoán suông.
   - Không bao giờ báo test `PASS` nếu lệnh CLI không trả về exit code `0`.
4. **Quality Gate 21 luật tự động (`qa-agent quality-gate`):** Tự động chặn trước khi bàn giao hoặc commit:
   - **Playwright (`PW-001` → `PW-007`):** Cấm `waitForTimeout()`, `networkidle`, thiếu `await`, `test.only()`, thiếu mã `TC-xxx`, tùy chọn cấm comment `PW-006` (`--no-comments`), và cấm locator theo vị trí `.first()`/`.last()`/`.nth()` (`PW-007`).
   - **Bảo mật (`SEC-001` → `SEC-003` + `pre-read-guard`):** Cấm hardcode mật khẩu/API key, cấm in token chưa che (`***REDACTED***`), chặn commit file `.env*`/`playwright/.auth/`, và chặn AI đọc `.env*` sau khi `init` — **không thể tắt**.
   - **Python, TypeScript & Kiến trúc (`PY-001..003`, `ARCH-001..002`, `QA-001..006`, `tsc --noEmit`):** Chặn `except: pass`, `eval/exec`, sửa trạng thái hoàn thành giả, hoặc vượt chốt duyệt Excel.

---

## 7. Bảng Tra Nhanh Lệnh CLI `qa-agent` & Cách Cập Nhật

Trong đa số trường hợp AI sẽ tự gọi các lệnh này giúp bạn, nhưng bạn hoàn toàn có thể tự chạy trong terminal bất cứ lúc nào:

```powershell
# Kiểm tra sức khỏe toàn hệ thống (chuẩn: 9/9 PASS, 0 WARN)
qa-agent validate --compact

# Khởi tạo repo QA tách rời repo Dev (kèm git init, AGENTS.md, cấm comment Playwright)
qa-agent workspace init --source ../dev-repo --dir ../qa-repo --write-agents-md --git-init --no-comments

# Xem workspace hiện tại đang trỏ repo Dev / repo QA ở đâu
qa-agent workspace show

# Kiểm tra trạng thái quy trình đang làm dở (in thẻ khôi phục 7 dòng)
qa-agent state validate

# Preflight + khởi tạo module + check cache benchmark trong 1 lệnh
qa-agent preflight . --init-module Order --mode standard --compact

# Quét tĩnh các mẫu lỗi phổ biến (BUG-PAT-01..10, 0 LLM token)
qa-agent scan-bugs src/order/ --compact

# Chạy soát lỗi nhanh 1 file/module (quick mode)
qa-agent quick-audit --module Order --target src/order.ts --compact

# Kiểm tra chất lượng code test (21 luật)
qa-agent quality-gate --compact tests/

# Kiểm tra 100% ảnh nhúng trong báo cáo lỗi tồn tại trên đĩa
qa-agent verify-images order-gaps.md --compact

# Xem danh sách bài học đã lưu của hệ thống & dự án
qa-agent learn list
```

### Cập nhật plugin lên bản mới nhất
Vì cài bằng `pip install -e`, bạn chỉ cần `git pull`:
```powershell
git -C "$env:USERPROFILE\.gemini\config\plugins\qa-agent-system" pull
qa-agent validate --compact
```

### (Dành cho người phát triển plugin) Chấm điểm Eval Benchmark
Plugin đi kèm mini-app mẫu [`evals/voucher-mini-app/`](evals/voucher-mini-app/) (gồm 3 bug thật và 2 chốt bảo vệ đúng) để so sánh chất lượng giữa các model AI hoặc phiên bản skill:
```powershell
qa-agent eval --gaps run-a-gaps.md --label "Model A" --json -o run-a.json
qa-agent eval --gaps run-b-gaps.md --label "Model B" --baseline run-a.json -o eval-report.md
```

---

## 8. Câu Hỏi Thường Gặp (FAQ)

- **Repo code của Dev có bị thêm file rác khi tôi dùng plugin không?**  
  Không, nếu bạn chọn **Cách 1 (`init-project`)**. Toàn bộ file test nằm ở repo QA riêng; thư mục `.codegraph/` duy nhất ở repo Dev được tự ẩn qua `.git/info/exclude` nên `git status` của Dev hoàn toàn sạch.
- **Tôi chỉ muốn xuất file Excel để test thủ công, không viết Playwright có được không?**  
  Được! Hệ thống luôn dừng ở **Chốt 2** sau khi xuất `<module>-testcases.xlsx`. Bạn chỉ cần báo dừng tại đó để mang Excel đi test tay.
- **File Excel xuất ra bằng tiếng Anh hay tiếng Việt?**  
  Toàn bộ nội dung cho người đọc (`Tên test case`, `Điều kiện tiên quyết`, `Các bước thực hiện`, `Kết quả mong đợi`, `Ghi chú`, `Requirement Gaps`) đều được viết bằng **tiếng Việt nghiệp vụ dễ hiểu**. Chỉ giữ nguyên tên cột tiêu đề và mã định danh (`TC-xxx`, `Yes`/`No`, `Pass`/`Fail`/`Pending`/`Skip`) để phần mềm đọc lại chính xác.
- **Đang làm giữa chừng mà tắt Antigravity / mất phiên chat thì sao?**  
  Mọi tiến độ đều được lưu trong `.qa-state*.json`. Khi mở lại phiên chat mới, hook `SessionStart` sẽ tự động đọc lại bước đang làm dở — bạn chỉ cần nhắn *"tiếp tục"*.
- **Gặp lỗi `qa-agent is not recognized` sau khi cài?**  
  Kiểm tra lại thư mục `Scripts` của Python đã nằm trong biến môi trường `PATH` chưa, sau đó mở lại cửa sổ terminal mới và chạy lại `qa-agent validate --compact`.
