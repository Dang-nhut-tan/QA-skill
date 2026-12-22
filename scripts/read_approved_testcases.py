#!/usr/bin/env python3
"""
scripts/read_approved_testcases.py
Reads an approved Excel test case file, validates its schema,
and selects strictly rows where `Automation Ready = Yes`.
"""

import sys
import json
import logging
import zipfile
from pathlib import Path
from typing import Dict, Any, List

logger = logging.getLogger(__name__)

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError) as exc:
        logger.debug("Unable to reconfigure stdout encoding: %s", exc)

import unicodedata
import openpyxl

REQUIRED_COLUMNS = [
    "Test Case ID", "Module", "Test Case Name", "Preconditions",
    "Test Data", "Test Steps", "Expected Result", "Severity", "Automation Ready"
]

FORMULA_ESCAPE_PREFIXES = ("=", "+", "-", "@")


def desanitize_cell_value(val: Any) -> str:
    """Reverse the formula escape prefix added by export_testcases.py (OWASP CWE-1236)."""
    if val is None:
        return ""
    raw = str(val)
    if raw.startswith("'") and raw[1:].lstrip().startswith(FORMULA_ESCAPE_PREFIXES):
        return raw[1:].strip()
    return raw.strip()


def parse_automation_ready_val(val: Any, row_idx: int) -> bool:
    if val is None:
        return False
    raw = unicodedata.normalize('NFC', str(val)).strip().lower()
    if not raw:
        return False
    truthy = {"yes", "y", "true", "1", "có", "co"}
    falsy = {"no", "n", "false", "0", "không", "khong"}
    if raw in truthy:
        return True
    if raw in falsy:
        return False
    raise ValueError(f"Invalid 'Automation Ready' value '{val}' at row {row_idx}. Expected Yes/No, Có/Không, True/False, 1/0.")

def parse_approved_workbook(excel_path: Path) -> Dict[str, Any]:
    if not excel_path.exists():
        return {"success": False, "error": f"File not found: {excel_path}"}

    try:
        wb = openpyxl.load_workbook(excel_path, data_only=True)
    except (OSError, zipfile.BadZipFile, openpyxl.utils.exceptions.InvalidFileException) as e:
        logger.error("Failed to open approved-testcase workbook %s: %s", excel_path, e)
        return {"success": False, "error": f"Failed to open workbook: {str(e)}"}

    if "Test Cases" not in wb.sheetnames:
        return {
            "success": False,
            "error": f"Missing required sheet 'Test Cases'. Available sheets: {wb.sheetnames}"
        }

    ws = wb["Test Cases"]
    header_row = [cell.value for cell in ws[1]]
    col_map = {}
    for idx, name in enumerate(header_row):
        if name:
            col_map[str(name).strip()] = idx + 1

    missing = [c for c in REQUIRED_COLUMNS if c not in col_map]
    if missing:
        return {
            "success": False,
            "error": f"Missing required columns in 'Test Cases' sheet: {missing}"
        }

    all_cases = []
    automation_ready_cases = []
    skipped_cases = []
    seen_ids = set()

    for row_idx in range(2, ws.max_row + 1):
        tc_id_raw = ws.cell(row=row_idx, column=col_map["Test Case ID"]).value
        tc_id_str = desanitize_cell_value(tc_id_raw)
        if not tc_id_str:
            continue

        tc_id_lower = tc_id_str.lower()
        if tc_id_lower in seen_ids:
            return {
                "success": False,
                "error": f"Duplicate Test Case ID '{tc_id_str}' detected at row {row_idx}. Test Case IDs must be unique across the workbook."
            }
        seen_ids.add(tc_id_lower)

        auto_ready_val = ws.cell(row=row_idx, column=col_map["Automation Ready"]).value
        try:
            is_ready = parse_automation_ready_val(auto_ready_val, row_idx)
        except ValueError as err:
            return {
                "success": False,
                "error": str(err)
            }

        tc_item = {
            "row_number": row_idx,
            "id": tc_id_str,
            "module": desanitize_cell_value(ws.cell(row=row_idx, column=col_map["Module"]).value),
            "name": desanitize_cell_value(ws.cell(row=row_idx, column=col_map["Test Case Name"]).value),
            "preconditions": desanitize_cell_value(ws.cell(row=row_idx, column=col_map["Preconditions"]).value),
            "test_data": desanitize_cell_value(ws.cell(row=row_idx, column=col_map["Test Data"]).value),
            "steps": desanitize_cell_value(ws.cell(row=row_idx, column=col_map["Test Steps"]).value),
            "expected_result": desanitize_cell_value(ws.cell(row=row_idx, column=col_map["Expected Result"]).value),
            "severity": desanitize_cell_value(ws.cell(row=row_idx, column=col_map["Severity"]).value),
            "automation_ready": "Yes" if is_ready else "No",
            "automation_blocker": desanitize_cell_value(ws.cell(row=row_idx, column=col_map.get("Automation Blocker", 10)).value) if "Automation Blocker" in col_map else "",
            "requirement_ref": desanitize_cell_value(ws.cell(row=row_idx, column=col_map.get("Requirement Reference", 11)).value) if "Requirement Reference" in col_map else "",
            "notes": desanitize_cell_value(ws.cell(row=row_idx, column=col_map.get("Notes", 12)).value) if "Notes" in col_map else "",
            "status": desanitize_cell_value(ws.cell(row=row_idx, column=col_map.get("Status", 13)).value) or "Pending" if "Status" in col_map else "Pending"
        }

        all_cases.append(tc_item)
        if is_ready:
            automation_ready_cases.append(tc_item)
        else:
            skipped_cases.append(tc_item)

    return {
        "success": True,
        "excel_path": str(excel_path.resolve()),
        "total_cases": len(all_cases),
        "automation_ready_count": len(automation_ready_cases),
        "skipped_count": len(skipped_cases),
        "ready_testcases": automation_ready_cases,
        "skipped_testcases": skipped_cases
    }

def _compact_case(tc: Dict[str, Any]) -> Dict[str, Any]:
    """Return a compact copy omitting row_number and empty string fields."""
    return {k: v for k, v in tc.items() if k != "row_number" and v != ""}


def print_summary(res: Dict[str, Any]):
    print(f"[OK] Ingested: {Path(res['excel_path']).name}")
    print(f"Total: {res['total_cases']} | Ready: {res['automation_ready_count']} | Skipped: {res['skipped_count']}")
    if res["ready_testcases"]:
        print("\nAutomation Ready Test Cases:")
        for tc in res["ready_testcases"]:
            print(f"  - [{tc['id']}] {tc['name']} ({tc['severity']})")
    if res["skipped_testcases"]:
        print("\nSkipped Test Cases (Manual/Blocked):")
        for tc in res["skipped_testcases"]:
            blocker = f" - Reason: {tc['automation_blocker']}" if tc.get("automation_blocker") else ""
            print(f"  - [{tc['id']}] {tc['name']}{blocker}")

def print_ready_summary(res: Dict[str, Any], max_items: int = 5) -> None:
    """Print a bounded executive summary of ready test cases (<= 10 lines) to avoid context flooding."""
    excel_name = Path(res.get("excel_path", "workbook.xlsx")).name
    total = res.get("total_cases", len(res.get("ready_testcases", [])))
    ready_count = res.get("automation_ready_count", len(res.get("ready_testcases", [])))
    skipped = res.get("skipped_count", total - ready_count)
    print(f"[OK] Ingested: {excel_name}")
    print(f"Total: {total} | Ready: {ready_count} | Skipped: {skipped}")
    ready_cases = res.get("ready_testcases", [])
    if ready_cases:
        print("Ready for Automation:")
        for tc in ready_cases[:max_items]:
            print(f"  - [{tc['id']}] {tc['name']} ({tc['severity']})")
        if len(ready_cases) > max_items:
            print(f"  ... and {len(ready_cases) - max_items} more ready test cases")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Read and validate approved Excel test case workbook.")
    parser.add_argument("workbook", help="Path to approved Excel workbook (.xlsx)")
    parser.add_argument("-o", "--output", help="Write full JSON to file instead of stdout (saves LLM tokens)")
    parser.add_argument("--summary", action="store_true", help="Print only executive summary table")
    parser.add_argument("--ready-only", action="store_true", help="Output only automation-ready test cases")
    parser.add_argument("--id", dest="tc_id", help="Extract a single test case by ID")
    parser.add_argument("--json", action="store_true", help="Output raw JSON to stdout")
    parser.add_argument("--compact", "-c", action="store_true", help="Minify JSON and omit empty/row fields")
    parser.add_argument(
        "--approve-and-transition",
        action="store_true",
        help="Atomically bind SHA-256 human approval and transition to AUTOMATION_IMPLEMENTATION",
    )
    parser.add_argument("--module", default=None, help="Optional module name for state transition")
    parser.add_argument("--approval-token", default=None, help="Explicit human approval token required with --approve-and-transition")

    args = parser.parse_args()

    file_p = Path(args.workbook)
    res = parse_approved_workbook(file_p)

    if not res.get("success"):
        print(f"[ERROR] {res.get('error')}", file=sys.stderr)
        sys.exit(1)

    if args.approve_and_transition:
        if not args.approval_token or not args.approval_token.strip():
            print(
                "[ERROR] --approve-and-transition requires explicit --approval-token from human reviewer",
                file=sys.stderr,
            )
            sys.exit(1)
        if res.get("automation_ready_count", 0) <= 0:
            print(
                "[ERROR] 0 test cases marked Automation Ready = Yes; halting transition.",
                file=sys.stderr,
            )
            sys.exit(1)
        try:
            from scripts.state_manager import WorkflowStateManager
        except ImportError:
            from state_manager import WorkflowStateManager
        try:
            mgr = WorkflowStateManager(module_name=args.module)
            mgr.record_human_approval(
                approved=True,
                approved_by="human",
                workbook_path=str(file_p.resolve()),
            )
            mgr.transition(
                "AUTOMATION_IMPLEMENTATION",
                note="Approved Excel loaded",
                approval_token=args.approval_token.strip(),
            )
        except (OSError, ValueError, RuntimeError, PermissionError) as exc:
            print(f"[ERROR] Gate 2 approval/transition failed: {exc}", file=sys.stderr)
            sys.exit(1)
        gate2_stream = sys.stdout if (args.output or args.summary) else sys.stderr
        print("[GATE-2 OK] Approved SHA-256 & transitioned -> AUTOMATION_IMPLEMENTATION", file=gate2_stream)

    # 1. If ready-only combined with output file requested: write clean ready payload to disk
    if args.ready_only and args.output:
        out_p = Path(args.output)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        ready_list = [_compact_case(tc) for tc in res["ready_testcases"]] if args.compact else res["ready_testcases"]
        payload = {
            "success": True,
            "excel_path": str(file_p.resolve()),
            "total_cases": res.get("total_cases", len(res["ready_testcases"])),
            "total_ready": len(ready_list),
            "ready_testcases": ready_list,
        }
        with open(out_p, "w", encoding="utf-8") as f:
            if args.compact:
                json.dump(payload, f, separators=(",", ":"), ensure_ascii=False)
            else:
                json.dump(payload, f, indent=2, ensure_ascii=False)
        print(f"[SAVED] Automation-ready test cases saved to: {out_p}")
        print_ready_summary(res, max_items=5)
        sys.exit(0)

    # 2. If output file requested (full workbook JSON)
    if args.output:
        out_p = Path(args.output)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_payload = dict(res)
        if args.compact:
            out_payload["ready_testcases"] = [_compact_case(tc) for tc in res["ready_testcases"]]
            out_payload["skipped_testcases"] = [_compact_case(tc) for tc in res["skipped_testcases"]]
        with open(out_p, "w", encoding="utf-8") as f:
            if args.compact:
                json.dump(out_payload, f, separators=(",", ":"), ensure_ascii=False)
            else:
                json.dump(out_payload, f, indent=2, ensure_ascii=False)
        print(f"[SAVED] Full test cases saved to: {out_p}")
        print_ready_summary(res, max_items=5)
        sys.exit(0)

    # 3. If single ID requested
    if args.tc_id:
        target = next((tc for tc in res["ready_testcases"] + res["skipped_testcases"] if tc["id"].lower() == args.tc_id.lower()), None)
        if target:
            out_tc = _compact_case(target) if args.compact else target
            if args.compact:
                print(json.dumps(out_tc, separators=(",", ":"), ensure_ascii=False))
            else:
                print(json.dumps(out_tc, indent=2, ensure_ascii=False))
        else:
            print(f"[ERROR] Test case '{args.tc_id}' not found.", file=sys.stderr)
            sys.exit(1)
        sys.exit(0)

    # 4. If ready-only requested to stdout
    if args.ready_only:
        cases = [_compact_case(tc) for tc in res["ready_testcases"]] if args.compact else res["ready_testcases"]
        payload = {
            "success": True,
            "total_ready": len(res["ready_testcases"]),
            "ready_testcases": cases,
        }
        if args.compact:
            print(json.dumps(payload, separators=(",", ":"), ensure_ascii=False))
        else:
            print(json.dumps(payload, indent=2 if args.json else None, ensure_ascii=False))
        sys.exit(0)

    # 5. If raw JSON requested
    if args.json:
        if args.compact:
            compact_res = {
                **res,
                "ready_testcases": [_compact_case(tc) for tc in res["ready_testcases"]],
                "skipped_testcases": [_compact_case(tc) for tc in res["skipped_testcases"]],
            }
            print(json.dumps(compact_res, separators=(",", ":"), ensure_ascii=False))
        else:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        sys.exit(0)

    # 6. Default / --summary: Print bounded executive summary (<= 10 lines)
    print_ready_summary(res, max_items=5)
