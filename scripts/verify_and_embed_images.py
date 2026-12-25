#!/usr/bin/env python3
"""
scripts/verify_and_embed_images.py
Ensures that all visual proof images referenced in BA clarification tickets (<module>-gaps.md)
physically exist on disk, are non-empty, and are formatted with a multi-viewer failsafe pattern
(Relative Markdown path + Clickable absolute file:// URI).
"""

import sys
import os
import re
import logging
from pathlib import Path
from typing import Dict, Any, List, Tuple

logger = logging.getLogger(__name__)

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError) as exc:
        logger.debug("Unable to reconfigure stdout encoding: %s", exc)

IMAGE_REGEX = re.compile(r'!\[([^\]]*)\]\(([^)]+)\)')

def verify_and_fix_report_images(
    report_path: Path,
    project_root: Path,
    auto_fix_links: bool = True
) -> Dict[str, Any]:
    """
    Verifies that all images in report_path exist in project_root.
    Optionally updates the markdown file to include clickable absolute links
    as a fail-safe fallback for all IDEs and Markdown previewers.
    """
    if not report_path.exists():
        return {"success": False, "error": f"Report file not found: {report_path}"}

    content = report_path.read_text(encoding="utf-8")
    lines = content.splitlines()
    
    missing_images: List[Dict[str, Any]] = []
    found_images: List[Dict[str, Any]] = []
    modified = False

    new_lines = []
    i = 0
    while i < len(lines):
        line = lines[i]
        matches = list(IMAGE_REGEX.finditer(line))
        if matches:
            is_table_row = line.strip().startswith("|")
            line_modified_text = line
            fallback_links = []

            for match in matches:
                caption = match.group(1)
                raw_path = match.group(2).strip()
                clean_rel = raw_path.split("?")[0].split("#")[0].strip().replace("\\", "/")
                test_rel = clean_rel[2:] if clean_rel.startswith("./") else (clean_rel[1:] if clean_rel.startswith("/") else clean_rel)

                root_resolved = project_root.resolve()
                report_dir_resolved = report_path.parent.resolve()
                candidate_p1 = (root_resolved / test_rel).resolve()
                candidate_p2 = (report_dir_resolved / test_rel).resolve()

                p1_safe = candidate_p1.is_relative_to(root_resolved) and not Path(raw_path).is_absolute()
                p2_safe = candidate_p2.is_relative_to(report_dir_resolved) and not Path(raw_path).is_absolute()

                actual_file = None
                if p1_safe and candidate_p1.is_file() and candidate_p1.stat().st_size > 0:
                    actual_file = candidate_p1
                elif p2_safe and candidate_p2.is_file() and candidate_p2.stat().st_size > 0:
                    actual_file = candidate_p2

                if not actual_file:
                    missing_images.append({
                        "line": i + 1,
                        "caption": caption,
                        "referenced_path": raw_path,
                        "checked_paths": [str(candidate_p1), str(candidate_p2)]
                    })
                else:
                    found_images.append({
                        "line": i + 1,
                        "caption": caption,
                        "file_path": str(actual_file),
                        "size_bytes": actual_file.stat().st_size
                    })
                    file_uri = actual_file.as_uri()
                    
                    if is_table_row:
                        # Inline link inside table cell to prevent breaking markdown table layout
                        table_link = f"<br>*([Mở ảnh gốc: {test_rel}]({file_uri}))*"
                        img_tag = f"![{caption}]({raw_path})"
                        link_marker = f"[Mở ảnh gốc: {test_rel}]"
                        if img_tag in line_modified_text and link_marker not in line_modified_text:
                            line_modified_text = line_modified_text.replace(img_tag, f"{img_tag}{table_link}")
                            modified = True
                    else:
                        fallback_links.append(f"  *([Mở ảnh gốc: {test_rel}]({file_uri}))*")

            if is_table_row:
                new_lines.append(line_modified_text)
            else:
                new_lines.append(line)
                has_next_link = (i + 1 < len(lines) and "file:///" in lines[i + 1])
                if auto_fix_links and fallback_links and not has_next_link:
                    new_lines.extend(fallback_links)
                    modified = True
        else:
            new_lines.append(line)
        i += 1

    if auto_fix_links and modified:
        report_path.write_text("\n".join(new_lines), encoding="utf-8")

    return {
        "success": len(missing_images) == 0,
        "total_images": len(found_images) + len(missing_images),
        "found_images": found_images,
        "missing_images": missing_images,
        "report_modified": modified
    }

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Verify and normalize image references in BA gap reports.")
    parser.add_argument("report", help="Path to <module>-gaps.md file")
    parser.add_argument("--root", help="Project root directory (defaults to report parent)")
    parser.add_argument("--no-fix", action="store_true", help="Do not inject fallback clickable links")
    parser.add_argument("--compact", "-c", action="store_true", help="Emit single-line summary output")

    args = parser.parse_args()
    rep_p = Path(args.report).resolve()
    root_p = Path(args.root).resolve() if args.root else rep_p.parent

    res = verify_and_fix_report_images(rep_p, root_p, auto_fix_links=not args.no_fix)

    if not res["success"]:
        missing_imgs = res.get("missing_images", [])
        if args.compact:
            detail = res.get("error") or f"{len(missing_imgs)} missing in {rep_p.name}"
            print(f"[FAIL] verify-images: {detail}", file=sys.stderr)
            sys.exit(1)
        if res.get("error"):
            print(f"[FAIL] {res['error']}", file=sys.stderr)
            sys.exit(1)
        print(f"[FAIL] Missing {len(missing_imgs)} physical screenshot files in {rep_p.name}:", file=sys.stderr)
        for m in missing_imgs:
            print(f"  - Dòng {m['line']}: '{m['referenced_path']}' -> Không tìm thấy tệp trên ổ đĩa!", file=sys.stderr)
        sys.exit(1)
    else:
        if args.compact:
            print(f"[OK] verify-images: {res['total_images']} valid in {rep_p.name} (updated={res['report_modified']})")
            sys.exit(0)
        print(f"[OK] 100% Verified {res['total_images']} screenshots in {rep_p.name} exist on disk.")
        if res["report_modified"]:
            print(f"[UPDATED] Injected dual-mode clickable fallback links into {rep_p.name}")
        sys.exit(0)
