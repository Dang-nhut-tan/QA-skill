---
name: init-project
description: Bootstraps a separated dual-root QA repo (--source, --dir, git init, AGENTS.md, PW-006) via qa-agent workspace init.
---

# Skill: Init Dự Án (Khởi Tạo Repo QA Tách Rời Repo Dev)

## 1. Mục đích & Điều kiện kích hoạt
* **Mục đích:** Tự động tạo một thư mục/repo QA độc lập (`qa_root`) tách hoàn toàn khỏi mã nguồn của Dev (`source_root`), sẵn sàng `git init`, `.gitignore`, `AGENTS.md` và `qa-workspace.json` chỉ bằng **một lệnh duy nhất**.
* **Kích hoạt khi:** Người dùng nói *"init dự án"*, *"tạo repo QA riêng"*, *"tách repo test khỏi repo dev"*, hoặc yêu cầu thiết lập dual-root workspace.

## 2. Thu thập tham số từ người dùng
Trước khi chạy lệnh, xác định 3 thông tin (suy ra từ ngữ cảnh nếu người dùng đã nêu rõ, chỉ hỏi phần còn thiếu):
1. **Đường dẫn code Dev (`--source`):** Mặc định lấy workspace đang mở nếu đó là repo Dev; nếu đang ở workspace trống hoặc người dùng nêu tên dự án khác, hỏi/lấy đường dẫn tuyệt đối hoặc tương đối của repo Dev.
2. **Đường dẫn repo QA mới (`--dir`):** Nếu người dùng chưa đặt tên, đề xuất/mặc định `../<ten-repo-dev>-qa`.
3. **Chính sách comment Playwright (`--no-comments`):** Bật `--no-comments` (`PW-006`) nếu người dùng yêu cầu cấm comment trong file `.spec.*`/`.page.*`.

## 3. Thực thi 1 lệnh duy nhất
Chạy qua terminal bằng CLI toàn cục `qa-agent`:

```powershell
qa-agent workspace init --source "<dev_repo>" --dir "<qa_repo>" --write-agents-md --git-init --no-comments
```
*(Bỏ cờ `--no-comments` nếu dự án vẫn cho phép comment trong Playwright. Dùng `--force` chỉ khi người dùng đồng ý ghi đè `qa-workspace.json` đã có.)*

## 4. Ràng buộc an toàn & Bàn giao
* **Tuyệt đối không** tạo file `.qa-state*.json`, `*-gaps.md`, `*-testcases.xlsx` hay `tests/` bên trong `<dev_repo>`.
* `.codegraph/` **chỉ được phép** tạo tại `<dev_repo>` và được tự động ẩn qua `<dev_repo>/.git/info/exclude` (không chạm `.gitignore` của Dev).
* Sau khi lệnh in ra bảng tóm tắt `Dual-Root Active: True`, hướng dẫn người dùng:
  1. Mở thư mục `<qa_repo>` trong Google Antigravity để bắt đầu kiểm thử (`standard` / `quick` / `critical`).
  2. Thêm remote GitHub QA (nếu cần): `git remote add origin <qa-github-url>` bên trong `<qa_repo>`.
