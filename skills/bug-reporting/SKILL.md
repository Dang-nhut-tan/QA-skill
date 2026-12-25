---
name: bug-reporting
description: Drafts sanitized GitHub Issue & tracker-ready bug reports from <module>-gaps.md, evidence, or tester notes.
---

# Bug Reporting & GitHub Issue

Soạn phiếu báo lỗi GFM sạch, sẵn sàng copy-paste 1 lần lên GitHub Issues (hoặc đẩy qua `gh issue create` khi được yêu cầu). Chỉ chạy on-demand; **không** thay thế Bước 3.

## 1. Nguồn & Quy tắc Chống Báo Giả
* **Từ QA Workflow (`<module>-gaps.md`, `evidence/`, `automation-summary.md`):** Chỉ lập `bug` cho lỗi đã xác nhận (`CONFIRMED_BUG`, `[RUNTIME-CONFIRMED]`, `[CODE-CONFIRMED]` vi phạm nghiệp vụ/test fail thật). **Cấm lập `bug` cho `CONFIRMED_GUARD`** (mục `ADVISORY` dùng nhãn `enhancement`/`ux-improvement`).
* **Từ ghi chú rời của Tester:** Không bịa bước tái hiện, mã HTTP hay nguyên nhân; thiếu info cốt lõi -> hỏi ngắn 1 lượt (<= 3 câu) hoặc đánh dấu `[Cần bổ sung]`.
* **Severity / Priority** (`references/severity-guidelines.md`): `Critical/Blocker (P0)` | `Major (P1)` | `Minor (P2)`.
* **Truy vết code (`File:Line`):** Khi có mã nguồn/`source_root`, đọc đúng file để ghi nguyên nhân gốc và vị trí `file:line` (trích <= 10 dòng); nếu black-box ghi `Chưa xác định (black-box)`.
* **Sanitization:** Che mọi token, password, `Authorization`, `Cookie`, JWT, email/SĐT thật thành `<REDACTED>`.

## 2. Format Đầu Ra Copy-Paste
In 2 dòng ngoài khung copy:
* **Issue Title:** `[<Module>] <Triệu chứng> khi <Hành động/Điều kiện>` (<= 80 ký tự)
* **Suggested Labels:** `bug`, `severity:<critical|major|minor>`, `priority:<P0|P1|P2>`, `module:<slug>`, `layer:<ui|api|data>`

Bọc trọn thân phiếu trong 1 khối ````markdown ... ````:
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
- <Điều kiện dữ liệu / trạng thái>

## Steps to Reproduce
1. <Bước 1 — dữ liệu cụ thể>
2. <Bước 2>
3. <Bước 3>

## Actual Result
- <Kết quả thực tế + mã lỗi / thông báo>

## Expected Result
- <Kết quả mong đợi theo spec/nghiệp vụ>

## Evidence
- Ảnh cục bộ (nếu có): `evidence/<filename>.png`

<details>
<summary>Console / Network / API Proof (Redacted)</summary>

```text
<Log / HTTP Request-Response đã che thành <REDACTED>>
```
</details>

## Root Cause & Code Location
- **Nguyên nhân lỗi (Root Cause):** <Cơ chế gây lỗi>
- **File & Dòng lỗi (`File:Line`):** `<path/to/file>:<line>` *(Hàm/Component: `<symbol>`)*
- **Xác thực:** `[CODE-CONFIRMED]` / `[RUNTIME-CONFIRMED]` *(hoặc `Chưa xác định (black-box)`)*

<details>
<summary>Code Snippet liên quan (<= 10 dòng)</summary>

```text
// Trích đoạn thật kèm số dòng
```
</details>
````

## 3. Lưu file & GitHub CLI (Tùy chọn)
Mặc định trả thẳng trên chat (không tạo file rác); nhiều bug xếp `P0 -> P1 -> P2`. Chỉ chạy `gh issue create --repo "<owner/repo>" --title "<title>" --label "<labels>" --body-file "<tmp.md>"` sau khi user xem trước và xác nhận repo đích (xóa `<tmp.md>` sau khi xong).
