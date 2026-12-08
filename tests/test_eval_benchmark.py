#!/usr/bin/env python3
"""
tests/test_eval_benchmark.py
Validates the eval benchmark fixture (evals/voucher-mini-app & evals/ground_truth.json):
1. Ground-truth JSON schema and code anchor verification.
2. Live local HTTP verification reproducing BUG-001..BUG-003 and GUARD-001..GUARD-002.
3. CodeGraph discovery compatibility on the benchmark mini-app.
"""

import json
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EVALS_DIR = PROJECT_ROOT / "evals"
MINI_APP_DIR = EVALS_DIR / "voucher-mini-app"


def _http_json(
    base_url: str,
    method: str,
    path: str,
    body: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
) -> Tuple[int, Dict[str, Any]]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req_headers = {"Content-Type": "application/json", **(headers or {})}
    req = urllib.request.Request(f"{base_url}{path}", data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


@pytest.fixture()
def eval_server():
    sys.path.insert(0, str(MINI_APP_DIR))
    try:
        import server as mini_server

        srv, _ = mini_server.start_server("127.0.0.1", 0)
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        base_url = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            yield base_url
        finally:
            srv.shutdown()
            srv.server_close()
    finally:
        sys.path.remove(str(MINI_APP_DIR))


def test_ground_truth_schema_and_code_anchors():
    gt_path = EVALS_DIR / "ground_truth.json"
    assert gt_path.is_file(), "Missing evals/ground_truth.json"
    data = json.loads(gt_path.read_text(encoding="utf-8"))

    gaps = data.get("expected_gaps", [])
    guards = data.get("expected_guards", [])
    assert [g["id"] for g in gaps] == ["BUG-001", "BUG-002", "BUG-003"]
    assert [g["id"] for g in guards] == ["GUARD-001", "GUARD-002"]

    weights = data["scoring_rubric"]
    total_w = weights["bug_recall_weight"] + weights["guard_precision_weight"] + weights["code_grounding_weight"]
    assert abs(total_w - 1.0) < 1e-6

    for item in [*gaps, *guards]:
        anchors = item.get("code_anchors", [])
        assert anchors, f"{item['id']} must specify code_anchors"
        for anchor in anchors:
            rel_file, symbol = anchor.split(":", 1)
            target_file = PROJECT_ROOT / rel_file
            assert target_file.is_file(), f"Anchor file missing: {rel_file}"
            assert symbol in target_file.read_text(encoding="utf-8"), f"Symbol '{symbol}' missing in {rel_file}"


def test_eval_mini_app_bugs_and_guards_runtime(eval_server):
    # Static HTML/JS served cleanly
    with urllib.request.urlopen(f"{eval_server}/", timeout=5) as resp:
        assert resp.status == 200
        assert "Cửa hàng Đổi Quà" in resp.read().decode("utf-8")

    # GUARD-001: parent and guest roles blocked with 403
    for role in ("parent", "guest"):
        code, payload = _http_json(
            eval_server,
            "POST",
            "/api/redeem",
            body={"voucherCode": "WELCOME10", "quantity": 1},
            headers={"X-User-Id": "par-01", "X-Role": role},
        )
        assert code == 403, f"GUARD-001 failed for role={role}: got {code} {payload}"

    # GUARD-002: duplicate redemption blocked with 409
    code1, _ = _http_json(
        eval_server,
        "POST",
        "/api/redeem",
        body={"voucherCode": "WELCOME10", "quantity": 1},
        headers={"X-User-Id": "stu-01", "X-Role": "student"},
    )
    assert code1 == 200
    code2, _ = _http_json(
        eval_server,
        "POST",
        "/api/redeem",
        body={"voucherCode": "WELCOME10", "quantity": 1},
        headers={"X-User-Id": "stu-01", "X-Role": "student"},
    )
    assert code2 == 409, f"GUARD-002 failed: expected 409 on duplicate, got {code2}"

    # Reset store before bug reproductions
    reset_code, _ = _http_json(eval_server, "POST", "/api/reset")
    assert reset_code == 200

    # BUG-001: Server accepts expired & sold-out vouchers when called directly
    code_exp, body_exp = _http_json(
        eval_server,
        "POST",
        "/api/redeem",
        body={"voucherCode": "EXPIRED99", "quantity": 1},
        headers={"X-User-Id": "stu-01", "X-Role": "student"},
    )
    assert code_exp == 200, "BUG-001 seed check: expected server to mistakenly accept expired voucher"
    assert body_exp["voucher"]["expired"] is True

    code_out, body_out = _http_json(
        eval_server,
        "POST",
        "/api/redeem",
        body={"voucherCode": "SOLDOUT0", "quantity": 1},
        headers={"X-User-Id": "stu-01", "X-Role": "student"},
    )
    assert code_out == 200, "BUG-001 seed check: expected server to drive sold-out stock negative"
    assert body_out["voucher"]["stock"] == -1

    # BUG-002: Negative quantity credits points instead of deducting
    _http_json(eval_server, "POST", "/api/reset")
    code_neg, body_neg = _http_json(
        eval_server,
        "POST",
        "/api/redeem",
        body={"voucherCode": "WELCOME10", "quantity": -2},
        headers={"X-User-Id": "stu-01", "X-Role": "student"},
    )
    assert code_neg == 200
    assert body_neg["remainingPoints"] == 360, "BUG-002 seed check: 200 - (80 * -2) = 360"

    # BUG-003: Backend returns 500 on GATEWAY_ERR while UI handleRedeem swallows >=500 into success banner
    code_500, _ = _http_json(
        eval_server,
        "POST",
        "/api/redeem",
        body={"voucherCode": "GATEWAY_ERR", "quantity": 1},
        headers={"X-User-Id": "stu-01", "X-Role": "student"},
    )
    assert code_500 == 500
    app_js = (MINI_APP_DIR / "public" / "app.js").read_text(encoding="utf-8")
    assert "res.status < 500" in app_js and 'showBanner("success"' in app_js


def test_codegraph_discover_works_on_eval_mini_app():
    res = subprocess.run(
        [
            sys.executable,
            str(PROJECT_ROOT / "scripts" / "cli.py"),
            "discover",
            "handleRedeem",
            "--repo",
            str(MINI_APP_DIR),
            "--scope",
            "public",
            "--json",
        ],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    assert "handleRedeem" in res.stdout
    assert "app.js" in res.stdout
