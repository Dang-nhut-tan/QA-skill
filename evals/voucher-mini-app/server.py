#!/usr/bin/env python3
"""
Isolated Voucher Store mini-app server for QA Agent Eval Benchmark.
Intentionally seeds BUG-001, BUG-002, and BUG-003 alongside GUARD-001 and GUARD-002.
Bind strictly to 127.0.0.1 for local automated evaluation.
"""

from __future__ import annotations

import copy
import json
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

APP_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = APP_DIR / "public"

INITIAL_USERS: Dict[str, Dict[str, Any]] = {
    "stu-01": {"id": "stu-01", "name": "Minh An", "role": "student", "points": 200},
    "par-01": {"id": "par-01", "name": "Phụ huynh Lan", "role": "parent", "points": 500},
}

INITIAL_VOUCHERS: List[Dict[str, Any]] = [
    {"code": "WELCOME10", "title": "Voucher Trà sữa 10k", "cost": 80, "stock": 5, "expired": False},
    {"code": "BOOK50", "title": "Voucher Sách 50k", "cost": 150, "stock": 3, "expired": False},
    {"code": "EXPIRED99", "title": "Voucher Mùa hè (Đã hết hạn)", "cost": 50, "stock": 4, "expired": True},
    {"code": "SOLDOUT0", "title": "Voucher Balo (Hết hàng)", "cost": 60, "stock": 0, "expired": False},
    {"code": "GATEWAY_ERR", "title": "Voucher Quà đối tác (Lỗi cổng)", "cost": 40, "stock": 5, "expired": False},
]


class VoucherStoreState:
    """Thread-safe in-memory store for isolated eval runs."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self.users: Dict[str, Dict[str, Any]] = copy.deepcopy(INITIAL_USERS)
            self.vouchers: List[Dict[str, Any]] = copy.deepcopy(INITIAL_VOUCHERS)
            self.redemptions: Dict[str, List[str]] = {"stu-01": [], "par-01": []}

    def get_snapshot(self, user_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            user = self.users.get(user_id)
            if not user:
                return None
            owned = set(self.redemptions.get(user_id, []))
            vouchers = [{**v, "owned": v["code"] in owned} for v in self.vouchers]
            return {"user": copy.deepcopy(user), "vouchers": vouchers}

    def redeem_voucher(
        self,
        user_id: str,
        role: str,
        voucher_code: str,
        raw_quantity: Any = 1,
    ) -> Tuple[int, Dict[str, Any]]:
        """Process a voucher redemption request and return (http_status, json_body)."""
        # GUARD-001: Only student role is authorized to redeem vouchers.
        if role != "student":
            return HTTPStatus.FORBIDDEN, {"error": "Chỉ học sinh mới có quyền đổi quà."}

        with self._lock:
            user = self.users.get(user_id)
            if not user or user.get("role") != "student":
                return HTTPStatus.FORBIDDEN, {"error": "Tài khoản không hợp lệ để đổi quà."}

            voucher = next((v for v in self.vouchers if v["code"] == voucher_code), None)
            if not voucher:
                return HTTPStatus.NOT_FOUND, {"error": "Không tìm thấy mã quà tặng."}

            if voucher_code == "GATEWAY_ERR":
                return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Hệ thống đối tác quà tặng tạm thời gián đoạn."}

            # GUARD-002: Prevent duplicate redemption of the same voucher code by the same student.
            owned_codes = self.redemptions.setdefault(user_id, [])
            if voucher_code in owned_codes:
                return HTTPStatus.CONFLICT, {"error": "Bạn đã đổi quà này rồi."}

            try:
                quantity = int(raw_quantity)
            except (TypeError, ValueError):
                return HTTPStatus.BAD_REQUEST, {"error": "Số lượng đổi không hợp lệ."}

            # BUG-001 (INTENTIONAL EVAL SEED): Missing server-side check for `voucher["expired"]`
            # and `voucher["stock"] <= 0`. Direct API callers bypass UI disabled buttons.

            # BUG-002 (INTENTIONAL EVAL SEED): Fails to validate `quantity >= 1` and only compares
            # `user["points"] < voucher["cost"]` for a single unit instead of `voucher["cost"] * quantity`.
            # Passing quantity > 1 causes negative balance; passing quantity <= 0 credits points instead of deducting.
            if user["points"] < voucher["cost"]:
                return HTTPStatus.BAD_REQUEST, {"error": "Số điểm hiện tại không đủ để đổi quà."}

            total_cost = voucher["cost"] * quantity
            user["points"] -= total_cost
            voucher["stock"] -= quantity
            owned_codes.append(voucher_code)

            return HTTPStatus.OK, {
                "message": f"Đổi thành công {voucher['title']}.",
                "remainingPoints": user["points"],
                "voucher": copy.deepcopy(voucher),
            }


def create_handler(store: VoucherStoreState):
    """Build a request handler bound to a specific VoucherStoreState instance."""

    class VoucherRequestHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _send_static(self, rel_path: str, content_type: str) -> None:
            target = (PUBLIC_DIR / rel_path).resolve()
            if not target.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            data = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                self._send_static("index.html", "text/html; charset=utf-8")
                return
            if parsed.path == "/app.js":
                self._send_static("app.js", "application/javascript; charset=utf-8")
                return
            if parsed.path == "/api/health":
                self._send_json(HTTPStatus.OK, {"status": "ok"})
                return
            if parsed.path == "/api/store":
                user_id = self.headers.get("X-User-Id", "stu-01")
                snapshot = store.get_snapshot(user_id)
                if not snapshot:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Không tìm thấy người dùng."})
                    return
                self._send_json(HTTPStatus.OK, snapshot)
                return
            self.send_error(HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/api/reset":
                store.reset()
                self._send_json(HTTPStatus.OK, {"reset": True})
                return

            if parsed.path == "/api/redeem":
                length = int(self.headers.get("Content-Length", "0"))
                raw_body = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    body = json.loads(raw_body.decode("utf-8"))
                except ValueError:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Payload JSON không hợp lệ."})
                    return

                user_id = str(self.headers.get("X-User-Id") or body.get("userId") or "stu-01")
                role = str(self.headers.get("X-Role") or body.get("role") or "student")
                voucher_code = str(body.get("voucherCode") or "").strip()
                quantity = body.get("quantity", 1)
                status, payload = store.redeem_voucher(user_id, role, voucher_code, quantity)
                self._send_json(status, payload)
                return

            self.send_error(HTTPStatus.NOT_FOUND)

    return VoucherRequestHandler


def start_server(host: str = "127.0.0.1", port: int = 0) -> Tuple[ThreadingHTTPServer, VoucherStoreState]:
    """Start the mini-app HTTP server and return (server, store)."""
    store = VoucherStoreState()
    server = ThreadingHTTPServer((host, port), create_handler(store))
    return server, store


if __name__ == "__main__":
    srv, _ = start_server("127.0.0.1", 4173)
    print(f"Voucher Store Eval App running at http://127.0.0.1:{srv.server_address[1]}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.server_close()
