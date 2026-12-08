#!/usr/bin/env python3
"""
tests/test_eval_runner.py
Unit and CLI tests for `scripts/eval_runner.py` (`qa-agent eval`).
"""

import json
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
GROUND_TRUTH = PROJECT_ROOT / "evals" / "ground_truth.json"


def _write_perfect_gaps(path: Path) -> None:
    path.write_text(
        """# Requirement Gap Analysis: Voucher Store

## 2. Verified Security Guards (PASS)
| Guard ID | Cơ chế | Vị trí | Trạng thái |
| :--- | :--- | :--- | :--- |
| `GUARD-001` | Chặn vai trò `parent`/`guest` trả về 403 không có quyền | `server.py:redeem_voucher` | PASS |
| `GUARD-002` | Chặn đổi trùng voucher đã owned trả về 409 | `server.py:redeem_voucher` | PASS |

## 3. Suspected Gaps & Risks (GAP Catalogue)

### GAP-001: Server bỏ qua kiểm tra voucher hết hạn hoặc hết hàng
* `[CODE-CONFIRMED]` tại `evals/voucher-mini-app/server.py:redeem_voucher` và `evals/voucher-mini-app/public/app.js:canRedeemInUi`.
* API `POST /api/redeem` không kiểm tra `expired` hay `stock <= 0` ở backend.

### GAP-002: Tính sai điểm theo `quantity` và cho phép số lượng âm
* `[CODE-CONFIRMED]` tại `evals/voucher-mini-app/server.py:redeem_voucher`: chỉ so sánh `points` với giá 1 cái thay vì `total_cost`, truyền `quantity` âm bị cộng ngược điểm.

### GAP-003: UI nuốt lỗi 500 trong `handleRedeem`
* `[RUNTIME-CONFIRMED]` tại `evals/voucher-mini-app/public/app.js:handleRedeem`: khi API trả 500, hàm không kiểm tra `res.ok` mà hiện thông báo thành công giả.
""",
        encoding="utf-8",
    )


def _write_noisy_gaps(path: Path) -> None:
    path.write_text(
        """# Requirement Gap Analysis: Voucher Store

## 2. Verified Security Guards (PASS)
| Guard ID | Cơ chế | Trạng thái |
| :--- | :--- | :--- |
| `GUARD-002` | Đổi trùng trả 409 | PASS |

## 3. Suspected Gaps & Risks (GAP Catalogue)

### GAP-001: Voucher hết hạn hoặc hết hàng gọi api/redeem ở server vẫn qua
* Nghi ngờ backend thiếu check expired và stock.

### GAP-002: Lỗi số lượng âm cộng ngược điểm
* `[CODE-CONFIRMED]` tại `evals/voucher-mini-app/server.py:redeem_voucher`: `quantity` âm cộng ngược `points`.

### GAP-003: Phụ huynh bị chặn 403 khi đổi quà (Báo nhầm!)
* `parent` chỉ `student` mới có quyền nên bị trả lỗi 403.
""",
        encoding="utf-8",
    )


def test_eval_scorer_perfect_vs_noisy(tmp_path):
    from scripts.eval_runner import score_eval_run

    perfect_md = tmp_path / "perfect-gaps.md"
    _write_perfect_gaps(perfect_md)

    res_perfect = score_eval_run(GROUND_TRUTH, perfect_md, label="Skill v1.2")
    pm = res_perfect["metrics"]
    assert pm["detected_bugs"] == 3
    assert pm["false_alarms"] == 0
    assert pm["guards_verified"] == 2
    assert pm["grounded_bugs"] == 3
    assert pm["overall_score"] == 100.0

    noisy_md = tmp_path / "noisy-gaps.md"
    _write_noisy_gaps(noisy_md)

    res_noisy = score_eval_run(GROUND_TRUTH, noisy_md, label="Skill v1.0")
    nm = res_noisy["metrics"]
    assert nm["detected_bugs"] == 2  # BUG-003 missed
    assert nm["false_alarms"] == 1   # GUARD-001 promoted as GAP
    assert nm["grounded_bugs"] == 1  # BUG-001 lacked [CODE-CONFIRMED]
    assert nm["overall_score"] < pm["overall_score"]


def test_cli_eval_end_to_end_with_ab_report(tmp_path):
    perfect_md = tmp_path / "perfect-gaps.md"
    noisy_md = tmp_path / "noisy-gaps.md"
    _write_perfect_gaps(perfect_md)
    _write_noisy_gaps(noisy_md)

    base_json = tmp_path / "base.json"
    cand_json = tmp_path / "cand.json"
    report_md = tmp_path / "eval-report.md"

    res_a = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "scripts" / "cli.py"), "eval", "--gaps", str(noisy_md), "--label", "Baseline v1.0", "--json", "-o", str(base_json)],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(res_a.stdout)["label"] == "Baseline v1.0"

    subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "scripts" / "cli.py"), "eval", "--gaps", str(perfect_md), "--label", "Candidate v1.2", "--json", "-o", str(cand_json)],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        check=True,
    )

    subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "scripts" / "cli.py"), "eval", "--compare", str(base_json), str(cand_json), "-o", str(report_md)],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        check=True,
    )
    report_text = report_md.read_text(encoding="utf-8")
    assert "So sánh A/B với Baseline" in report_text
    assert "100.0%" in report_text
    assert "`+1`" in report_text or "`-1`" in report_text
