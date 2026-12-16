---
name: bug-reporting
description: Drafts sanitized GitHub Issue & tracker-ready bug reports from <module>-gaps.md, evidence, or tester notes.
---

# Skill: Viết Phiếu Báo Lỗi (Bug Reporting & GitHub Issue)

## 1. Mục đích & Phạm vi kích hoạt
* **Mục đích:** Soạn phiếu báo lỗi chuẩn ISTQB / GitHub-Flavored Markdown (GFM) sạch, đầy đủ bằng chứng kèm **nguyên nhân diễn ra lỗi và vị trí chính xác (`file:line`) trong mã nguồn**, sẵn sàng **copy-paste 1 lần** lên **GitHub Issues** (và tương thích Jira / ClickUp / Redmine), hoặc đẩy trực tiếp qua `gh issue create` khi người dùng xác nhận.
* **Kích hoạt khi:** Người dùng yêu cầu *"viết phiếu báo lỗi"*, *"tạo bug report"*, *"xuất GitHub Issue"*, *"chuyển lỗi trong gaps.md thành issue"*, *"đẩy bug lên GitHub"*.
* **Ranh giới kiến trúc (On-Demand):** Skill này chỉ chạy theo yêu cầu người dùng. **Không** thay thế Bước 3 (Bước 3 vẫn nhúng bằng chứng trực tiếp trong `<module>-gaps.md` theo đúng luật hệ thống).

## 2. Nguồn đầu vào & Chống báo lỗi giả
1. **Nguồn A — Từ QA Workflow (`reports/<module>/<module>-gaps.md`, `reports/<module>/evidence/`, Step 7 `reports/<module>/automation-summary.md`):**
   * Chỉ lập phiếu `bug` cho các mục đã xác nhận lỗi (`CONFIRMED_BUG`, `[RUNTIME-CONFIRMED]`, hoặc `[CODE-CONFIRMED]` vi phạm nghiệp vụ / test fail thật ở Step 7).
   * **Cấm lập phiếu bug** cho `CONFIRMED_GUARD` (hệ thống chặn đúng). Nếu người dùng muốn ghi nhận mục `ADVISORY` / góp ý UX, đổi nhãn thành `enhancement` / `ux-improvement` thay vì `bug`.
2. **Nguồn B — Từ mô tả rời rạc của Tester (text ngắn, ảnh, console log, stack trace, cURL/API response):**
   * **Anti-Hallucination:** Tuyệt đối không bịa bước tái hiện, môi trường, mã HTTP hay nguyên nhân gốc chưa có bằng chứng.
   * Nếu thiếu thông tin cốt lõi (môi trường, tài khoản/role, kết quả mong đợi), hỏi ngắn **1 lượt (≤ 3 câu)** hoặc đánh dấu rõ `[Cần bổ sung]` ngay trong phiếu nếu người dùng muốn ra bản nháp ngay.

## 3. Phân loại Severity / Priority & Bảo mật (Bắt buộc)
* **Severity / Priority** (đồng bộ `references/severity-guidelines.md`):
  * `Critical / Blocker` (`P0`): Crash, WSOD, HTTP 500 không phục hồi, chặn luồng lõi, rò rỉ PII / vượt quyền Auth/RBAC.
  * `Major` (`P1`): Sai kết quả nghiệp vụ/tính toán, lệch DB, redirect sai, workaround khó.
  * `Minor` (`P2`): Lỗi UI/chính tả/căn lề nhỏ, không chặn luồng và không sai dữ liệu.
* **Truy vết nguyên nhân & vị trí code (Code-Location Rule):**
  * Khi có truy cập mã nguồn (single-repo hoặc `source_root` trong dual-root `qa-workspace.json`) hoặc có dữ liệu từ `<module>-gaps.md` / `module-context.md`: **chủ động đọc đúng file mã nguồn liên quan** để ghi rõ **nguyên nhân diễn ra lỗi**, **đường dẫn file**, **số dòng (`file:line` hoặc `file:L1-L2`)**, tên hàm/component và (nếu hữu ích) trích đoạn ngắn ≤ 10 dòng.
  * **Cấm đoán mò:** Nếu chỉ kiểm thử black-box (không có mã nguồn) hoặc chưa xác minh được vị trí lỗi trong code, ghi rõ `Chưa xác định (black-box / chưa kiểm chứng mã nguồn)` — tuyệt đối không bịa đường dẫn file hay số dòng.
* **Sanitization Gate (Bắt buộc trước khi copy/đẩy GitHub):**
  * Che toàn bộ `Authorization`, `Bearer`, `Cookie`, `Set-Cookie`, API key, mật khẩu, JWT, email/SĐT/CCCD thật thành `<REDACTED>`.
  * Không để lộ URL nội bộ kèm secret query string hoặc thông tin môi trường nhạy cảm.

## 4. Quy chuẩn đầu ra cho Copy-Paste & GitHub Issues
1. **Đầu phiếu (ngoài khung copy):** In sẵn 2 dòng riêng để người dùng dán vào ô **Title** và chọn **Labels** trên GitHub:
   * **Issue Title:** `[<Module>] <Triệu chứng ngắn gọn> khi <Hành động/Điều kiện>` *(≤ 80 ký tự, dễ quét nhanh).*
   * **Suggested Labels:** `bug`, `severity:<critical|major|minor>`, `priority:<P0|P1|P2>`, `module:<slug>`, `layer:<ui|api|data>`.
2. **Thân phiếu (Body):** Bọc trọn trong **1 khối code fence** ````markdown ... ```` để người dùng bấm Copy 1 lần và dán thẳng vào ô Description của GitHub Issue mà không vỡ định dạng:

````markdown
## Summary
<1–2 câu tiếng Việt mô tả lỗi và tác động nghiệp vụ.>

| Field | Value |
| :--- | :--- |
| **Module** | `<Module>` |
| **Severity / Priority** | `<Critical / Major / Minor>` (`<P0 / P1 / P2>`) |
| **Environment** | `<URL / Branch / Browser / OS hoặc [Cần bổ sung]>` |
| **Account / Role** | `<Role test hoặc [Cần bổ sung]>` |
| **Traceability** | `<GAP-xx / TC-xxx hoặc Ad-hoc>` |

## Preconditions
- <Điều kiện dữ liệu / trạng thái trước khi thao tác>

## Steps to Reproduce
1. <Bước 1 — ghi rõ dữ liệu đầu vào cụ thể>
2. <Bước 2>
3. <Bước 3>

## Actual Result
- <Kết quả thực tế quan sát được + mã lỗi / thông báo hiển thị>

## Expected Result
- <Kết quả mong đợi theo spec hoặc hành vi nghiệp vụ đúng>

## Evidence
<!-- Kéo thả ảnh chụp (vd: evidence/<file>.png) vào đây khi dán lên GitHub Issue -->
- Ảnh cục bộ (nếu có): `evidence/<filename>.png`

<details>
<summary>Console / Network / API Proof (Redacted)</summary>

```text
<Log / HTTP Request-Response đã che mọi secret thành <REDACTED>>
```
</details>

## Root Cause & Code Location
- **Nguyên nhân lỗi (Root Cause):** <Giải thích rõ cơ chế gây lỗi trong logic/code — vd: thiếu kiểm tra trạng thái/biên, sai điều kiện rẽ nhánh, thiếu chặn gửi trùng, thiếu kiểm tra quyền...>
- **File & Dòng lỗi (`File:Line`):** `<path/to/file>:<line_or_range>` *(Hàm/Component: `<symbol_name>`)*
- **Mức độ xác thực:** `[CODE-CONFIRMED]` / `[RUNTIME-CONFIRMED]` *(hoặc `Chưa xác định (black-box)` nếu không có mã nguồn)*

<details>
<summary>Code Snippet liên quan (chỉ điền khi đã xác minh từ file thật, ≤ 10 dòng)</summary>

```text
// Trích đúng đoạn code gây lỗi kèm số dòng (nếu có)
```
</details>
````

## 5. Lưu file & Đẩy trực tiếp lên GitHub (Tùy chọn)
* **Mặc định:** Trả thẳng trên chat để copy nhanh, **không tự tạo file rác** trong workspace.
* **Xuất nhiều lỗi:** Nếu người dùng yêu cầu xuất nhiều bug cùng lúc, gom rõ từng phiếu theo thứ tự `P0 → P1 → P2` (chỉ ghi ra file như `reports/<module>-issues.md` khi người dùng yêu cầu lưu file).
* **Đẩy thẳng bằng GitHub CLI (`gh`):** Chỉ chạy khi người dùng **chủ động yêu cầu** tạo Issue trên GitHub. **Bắt buộc** cho người dùng xem trước toàn bộ Title, Labels, Body (đã che secret) và xác nhận đúng repo đích (`owner/repo`) trước khi chạy `gh issue create --repo "<owner/repo>" --title "<title>" --label "<labels>" --body-file "<temp_body.md>"` (xóa file tạm sau khi tạo xong và trả lại URL Issue).
