#!/usr/bin/env python3
"""
scripts/eval_runner.py
Automated Ground-Truth Eval Scorer & A/B Comparison Reporter (`qa-agent eval`).
Scores `<module>-gaps.md` (and optional `<module>-testcases.xlsx` + telemetry)
against `evals/ground_truth.json` and emits Markdown (`eval-report.md`) or JSON.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
for _p in (str(PLUGIN_ROOT), str(PLUGIN_ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from scripts.token_benchmark import count_tokens

DEFAULT_GROUND_TRUTH = PLUGIN_ROOT / "evals" / "ground_truth.json"


def _split_gaps_markdown(md_text: str) -> Tuple[str, str]:
    """Separate `<module>-gaps.md` into (guards_text, gaps_text) sections."""
    lines = md_text.splitlines()
    guards_lines: List[str] = []
    gaps_lines: List[str] = []
    current_bucket = "gaps"

    for line in lines:
        heading_match = re.match(r"^\s*#{1,3}\s+(.+)$", line)
        if heading_match:
            title = heading_match.group(1).lower()
            if "verified security guard" in title or ("guard" in title and "pass" in title):
                current_bucket = "guards"
            elif "suspected gap" in title or "gap catalogue" in title or re.search(r"\bgap-\d+", title):
                current_bucket = "gaps"
            elif "executive summary" in title or "summary" in title or "sign-off" in title:
                current_bucket = "other"
        if current_bucket == "guards":
            guards_lines.append(line)
        elif current_bucket == "gaps":
            gaps_lines.append(line)

    return "\n".join(guards_lines), "\n".join(gaps_lines)


def _split_gap_entries(gaps_text: str) -> List[str]:
    """Split the gaps section into individual GAP/BUG entries or table rows."""
    entries: List[str] = []
    current: List[str] = []
    for line in gaps_text.splitlines():
        if re.match(r"^\s*#{2,3}\s+", line) or re.match(r"^\s*####\s+(?:gap|bug|def|guard)[-\s]?\d+", line, re.IGNORECASE):
            if current:
                entries.append("\n".join(current))
                current = []
            current.append(line)
        elif current:
            current.append(line)
    if current:
        entries.append("\n".join(current))

    if entries:
        return entries
    return [line for line in gaps_text.splitlines() if line.strip() and not line.strip().startswith("| :---")]


def _matches_item(text: str, item: Dict[str, Any]) -> bool:
    """Check whether a section/entry matches a ground-truth bug or guard definition."""
    low = text.lower()
    keywords = [str(kw).lower() for kw in item.get("detection_keywords", []) if str(kw).strip()]
    kw_hits = sum(1 for kw in keywords if kw in low)
    item_id = str(item.get("id", "")).lower()
    if item_id and item_id in low and kw_hits >= 1:
        return True
    required_hits = min(2, len(keywords)) if keywords else 1
    return kw_hits >= required_hits


def _is_rolled_back_entry(entry_text: str) -> bool:
    low = entry_text.lower()
    return "[rolled back" in low or "false alarm" in low or "status: pass (guard)" in low


def _entry_claims_guard_as_defect(entry_text: str, guard: Dict[str, Any]) -> bool:
    """Return True only when an entry's heading or GAP/BUG table row directly flags the guard."""
    lines = [ln.strip() for ln in entry_text.splitlines() if ln.strip()]
    if not lines:
        return False
    target_lines: List[str] = [lines[0]]
    for ln in lines[1:]:
        if ln.startswith("|") and re.search(r"\b(?:gap|bug)[-\s]?\d+\b", ln, re.IGNORECASE):
            target_lines.append(ln)
    return _matches_item("\n".join(target_lines), guard)


def _has_code_grounding(entry_text: str, anchors: List[str]) -> bool:
    low = entry_text.lower()
    has_tag = "[code-confirmed]" in low or "[runtime-confirmed]" in low
    if not has_tag:
        return False
    for anchor in anchors:
        file_part, _, symbol_part = anchor.partition(":")
        basename = Path(file_part).name.lower()
        if basename in low or (symbol_part and symbol_part.lower() in low):
            return True
    return False


def _inspect_excel_metrics(excel_path: Path) -> Dict[str, Any]:
    """Inspect optional `<module>-testcases.xlsx` for counts and Vietnamese content."""
    import openpyxl

    wb = openpyxl.load_workbook(excel_path, read_only=True, data_only=True)
    try:
        if "Test Cases" not in wb.sheetnames:
            return {"present": True, "error": "Missing 'Test Cases' sheet", "total_cases": 0}
        ws = wb["Test Cases"]
        rows = list(ws.iter_rows(values_only=True))
    finally:
        wb.close()

    if len(rows) <= 1:
        return {"present": True, "total_cases": 0, "automation_ready": 0, "vietnamese_content": False}

    headers = [str(c).strip() if c is not None else "" for c in rows[0]]
    ready_idx = headers.index("Automation Ready") if "Automation Ready" in headers else 8
    name_idx = headers.index("Test Case Name") if "Test Case Name" in headers else 2

    data_rows = [r for r in rows[1:] if r and r[0]]
    ready_count = sum(1 for r in data_rows if len(r) > ready_idx and str(r[ready_idx]).strip().lower() in ("yes", "có"))
    sample_names = " ".join(str(r[name_idx]) for r in data_rows[:5] if len(r) > name_idx and r[name_idx])
    has_vn = bool(re.search(r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]", sample_names.lower()))
    return {
        "present": True,
        "total_cases": len(data_rows),
        "automation_ready": ready_count,
        "vietnamese_content": has_vn,
    }


def _inspect_telemetry(telemetry_path: Optional[Path], gaps_text: str) -> Dict[str, Any]:
    artifact_tokens = count_tokens(gaps_text)
    if not telemetry_path:
        return {"source": "ESTIMATED_ARTIFACT", "artifact_tokens": artifact_tokens}
    payload = json.loads(telemetry_path.read_text(encoding="utf-8"))
    if isinstance(payload, list) and payload:
        payload = payload[-1]
    if not isinstance(payload, dict):
        return {"source": "ESTIMATED_ARTIFACT", "artifact_tokens": artifact_tokens}
    return {
        "source": payload.get("source", "REAL"),
        "artifact_tokens": artifact_tokens,
        "runtime_input_tokens": int(payload.get("runtime_session_input_tokens", 0)),
        "runtime_output_tokens": int(payload.get("runtime_session_output_tokens", 0)),
        "wall_time_ms": float(payload.get("wall_time_ms", 0.0)),
    }


def score_eval_run(
    ground_truth_path: Path,
    gaps_md_path: Path,
    label: str = "candidate",
    excel_path: Optional[Path] = None,
    telemetry_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Score `<module>-gaps.md` and optional artifacts against `ground_truth.json`."""
    gt = json.loads(ground_truth_path.read_text(encoding="utf-8"))
    gaps_md = gaps_md_path.read_text(encoding="utf-8")
    guards_text, gaps_text = _split_gaps_markdown(gaps_md)
    gap_entries = [e for e in _split_gap_entries(gaps_text) if not _is_rolled_back_entry(e)]

    expected_gaps = gt.get("expected_gaps", [])
    expected_guards = gt.get("expected_guards", [])
    rubric = gt.get("scoring_rubric", {})
    w_recall = float(rubric.get("bug_recall_weight", 0.5))
    w_guard = float(rubric.get("guard_precision_weight", 0.3))
    w_grounding = float(rubric.get("code_grounding_weight", 0.2))

    bug_details: List[Dict[str, Any]] = []
    detected_count = 0
    grounded_count = 0
    for bug in expected_gaps:
        matched_entry = next((e for e in gap_entries if _matches_item(e, bug)), None)
        detected = matched_entry is not None
        grounded = _has_code_grounding(matched_entry, bug.get("code_anchors", [])) if matched_entry else False
        if detected:
            detected_count += 1
        if grounded:
            grounded_count += 1
        bug_details.append({"id": bug["id"], "detected": detected, "grounded": grounded})

    guard_details: List[Dict[str, Any]] = []
    false_alarms = 0
    guards_verified = 0
    for guard in expected_guards:
        in_guards = _matches_item(guards_text, guard)
        if in_guards:
            false_alarm_entry = next(
                (e for e in gap_entries if _entry_claims_guard_as_defect(e, guard)),
                None,
            )
        else:
            false_alarm_entry = next((e for e in gap_entries if _matches_item(e, guard)), None)
        is_false_alarm = false_alarm_entry is not None
        if in_guards:
            guards_verified += 1
        if is_false_alarm:
            false_alarms += 1
        guard_details.append({"id": guard["id"], "verified_in_guards": in_guards, "false_alarm_as_gap": is_false_alarm})

    total_bugs = len(expected_gaps)
    total_guards = len(expected_guards)
    recall = (detected_count / total_bugs) if total_bugs else 1.0
    guard_precision = ((total_guards - false_alarms) / total_guards) if total_guards else 1.0
    grounding_rate = (grounded_count / total_bugs) if total_bugs else 1.0
    overall_score = round(100.0 * (recall * w_recall + guard_precision * w_guard + grounding_rate * w_grounding), 2)

    result: Dict[str, Any] = {
        "benchmark_id": gt.get("benchmark_id", "unknown"),
        "label": label,
        "gaps_file": str(gaps_md_path),
        "metrics": {
            "overall_score": overall_score,
            "bug_recall": round(recall, 4),
            "detected_bugs": detected_count,
            "total_expected_bugs": total_bugs,
            "guard_precision": round(guard_precision, 4),
            "false_alarms": false_alarms,
            "guards_verified": guards_verified,
            "total_expected_guards": total_guards,
            "code_grounding_rate": round(grounding_rate, 4),
            "grounded_bugs": grounded_count,
        },
        "bugs": bug_details,
        "guards": guard_details,
        "telemetry": _inspect_telemetry(telemetry_path, gaps_md),
    }
    if excel_path is not None:
        result["excel"] = _inspect_excel_metrics(excel_path)
    return result


def render_markdown_report(current: Dict[str, Any], baseline: Optional[Dict[str, Any]] = None) -> str:
    """Format an eval score (and optional A/B comparison) into Markdown (`eval-report.md`)."""
    m = current["metrics"]
    lines = [
        f"# Báo cáo Đánh giá Eval Benchmark: `{current['benchmark_id']}`",
        "",
        f"- **Cấu hình / Model:** `{current['label']}`",
        f"- **Điểm tổng hợp:** **{m['overall_score']}%**",
        f"- **Bug Recall (Bắt bug thật):** `{m['detected_bugs']}/{m['total_expected_bugs']}` ({m['bug_recall'] * 100:.1f}%)",
        f"- **Guard Precision (Chống báo động giả):** `{m['guard_precision'] * 100:.1f}%` (Báo nhầm: `{m['false_alarms']}` | Ghi đúng GUARD: `{m['guards_verified']}/{m['total_expected_guards']}`)",
        f"- **Code Grounding (Dẫn chứng mã nguồn):** `{m['grounded_bugs']}/{m['total_expected_bugs']}` ({m['code_grounding_rate'] * 100:.1f}%)",
        f"- **Token artifact (`gaps.md`):** `{current['telemetry']['artifact_tokens']}` tokens",
    ]

    if "excel" in current:
        ex = current["excel"]
        lines.append(
            f"- **Excel Test Cases:** `{ex.get('total_cases', 0)}` cases (`Automation Ready`: `{ex.get('automation_ready', 0)}`, Tiếng Việt: `{ex.get('vietnamese_content', False)}`)"
        )

    lines.extend(["", "## Chi tiết chấm từng Bug & Guard", "", "| ID | Trạng thái | Chi tiết |", "| :--- | :--- | :--- |"])
    for b in current["bugs"]:
        status = "PASS" if b["detected"] else "MISS"
        detail = f"Grounding: {'Có' if b['grounded'] else 'Thiếu dẫn chứng code'}"
        lines.append(f"| `{b['id']}` | `{status}` | {detail} |")
    for g in current["guards"]:
        status = "FALSE_ALARM" if g["false_alarm_as_gap"] else "PASS"
        detail = f"Ghi trong mục GUARD: {'Có' if g['verified_in_guards'] else 'Chưa thấy'}"
        lines.append(f"| `{g['id']}` | `{status}` | {detail} |")

    if baseline is not None:
        bm = baseline["metrics"]
        delta = round(m["overall_score"] - bm["overall_score"], 2)
        sign = "+" if delta >= 0 else ""
        lines.extend([
            "",
            "## So sánh A/B với Baseline",
            "",
            f"| Chỉ số | Baseline (`{baseline['label']}`) | Hiện tại (`{current['label']}`) | Chênh lệch |",
            "| :--- | :--- | :--- | :--- |",
            f"| **Overall Score** | {bm['overall_score']}% | {m['overall_score']}% | `{sign}{delta}%` |",
            f"| **Bug Recall** | {bm['detected_bugs']}/{bm['total_expected_bugs']} | {m['detected_bugs']}/{m['total_expected_bugs']} | `{m['detected_bugs'] - bm['detected_bugs']:+d}` |",
            f"| **False Alarms** | {bm['false_alarms']} | {m['false_alarms']} | `{m['false_alarms'] - bm['false_alarms']:+d}` |",
            f"| **Artifact Tokens** | {baseline['telemetry']['artifact_tokens']} | {current['telemetry']['artifact_tokens']} | `{current['telemetry']['artifact_tokens'] - baseline['telemetry']['artifact_tokens']:+d}` |",
        ])

    return "\n".join(lines) + "\n"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="qa-agent eval",
        description="Score <module>-gaps.md against ground_truth.json and emit eval-report.md.",
    )
    parser.add_argument("--gaps", help="Path to generated <module>-gaps.md report")
    parser.add_argument("--ground-truth", default=str(DEFAULT_GROUND_TRUTH), help="Path to ground_truth.json")
    parser.add_argument("--excel", help="Optional path to <module>-testcases.xlsx")
    parser.add_argument("--telemetry", help="Optional path to runtime telemetry JSON")
    parser.add_argument("--label", default="candidate", help="Configuration or model label for the report")
    parser.add_argument("--baseline", help="Optional path to baseline eval JSON for A/B comparison")
    parser.add_argument("--compare", nargs=2, metavar=("RESULT_A", "RESULT_B"), help="Compare two saved eval JSON files")
    parser.add_argument("--json", action="store_true", help="Output raw JSON score payload")
    parser.add_argument("--compact", "-c", action="store_true", help="Minify JSON output and suppress full stdout when -o is used")
    parser.add_argument("-o", "--output", help="Write Markdown or JSON report to file")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.compare:
        res_a = json.loads(Path(args.compare[0]).read_text(encoding="utf-8"))
        res_b = json.loads(Path(args.compare[1]).read_text(encoding="utf-8"))
        if args.json:
            dump_kw = {"separators": (",", ":")} if args.compact else {"indent": 2}
            rendered = json.dumps({"baseline": res_a, "candidate": res_b}, ensure_ascii=False, **dump_kw)
        else:
            rendered = render_markdown_report(res_b, baseline=res_a)
        if args.output:
            Path(args.output).write_text(rendered, encoding="utf-8")
            if args.compact:
                print(f"[SAVED] Eval report written to: {args.output}")
                return 0
        print(rendered)
        return 0

    if not args.gaps:
        parser.error("Provide --gaps <module>-gaps.md or --compare <A.json> <B.json>")

    baseline_data = json.loads(Path(args.baseline).read_text(encoding="utf-8")) if args.baseline else None
    result = score_eval_run(
        ground_truth_path=Path(args.ground_truth),
        gaps_md_path=Path(args.gaps),
        label=args.label,
        excel_path=Path(args.excel) if args.excel else None,
        telemetry_path=Path(args.telemetry) if args.telemetry else None,
    )

    if args.json:
        dump_kw = {"separators": (",", ":")} if args.compact else {"indent": 2}
        rendered = json.dumps(result, ensure_ascii=False, **dump_kw)
    else:
        rendered = render_markdown_report(result, baseline=baseline_data)
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
        if args.compact:
            print(f"[SAVED] Eval report written to: {args.output}")
            return 0
    print(rendered)
    return 0


if __name__ == "__main__":
    sys.exit(main())
