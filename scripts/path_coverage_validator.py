#!/usr/bin/env python3
"""
scripts/path_coverage_validator.py
Grey-Box Independent Path Coverage & Deduplication Validator for the QA Agent System.

Combines White-Box Control-Flow analysis (from Mermaid flowcharts in module-context.md)
with Black-Box ISTQB test design (EP, BVA, Decision Table, Negative/Error Guessing)
and enforces four non-negotiable gates:
1. White-Box Independent Path Coverage: Every feasible independent path (PATH-01..N)
   derived from the module's Mermaid flowchart is covered (or explicitly justified INFEASIBLE).
2. Zero Duplicate Test Cases: No duplicate or redundant test cases across White-Box and
   Black-Box layers (same normalized steps + test data or same name + steps).
3. Strict Grey-Box Superset Rule: Total unique test cases MUST be strictly greater than
   the White-Box-only basis path count (total_unique_testcases > white_box_baseline_count).
4. Explicit Black-Box Contribution: At least one distinct Black-Box test case (BVA, EP,
   Decision Table, State Transition, Error Guessing) exists beyond White-Box paths.
"""

import argparse
import json
import logging
import re
import sys
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

logger = logging.getLogger(__name__)

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError) as exc:
        logger.debug("Unable to reconfigure stdout encoding: %s", exc)


MERMAID_BLOCK_RE = re.compile(r"```mermaid\s*\r?\n(.*?)```", re.DOTALL | re.IGNORECASE)
EDGE_OP_RE = re.compile(
    r"\s*(?:"
    r"-->\|([^|]*)\|"
    r"|-\.->\|([^|]*)\|"
    r"|==>\|([^|]*)\|"
    r"|--\|([^|]*)\|-->"
    r"|--\s+([^-\n]+?)\s+-->"
    r"|-\.\s*([^\n]+?)\s*\.->"
    r"|==\s*([^=\n]+?)\s*==>"
    r"|-->|-\.->|==>"
    r")\s*"
)
NODE_ID_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*)")
PATH_ID_RE = re.compile(r"\bPATH-\d+\b", re.IGNORECASE)
BLACKBOX_ID_PREFIX_RE = re.compile(
    r"^TC-(?:BVA|EP|DT|ST|ERR|EXP|MNK|NEG|BB)-", re.IGNORECASE
)
BLACKBOX_TECHNIQUES: Set[str] = {
    "BVA",
    "EP",
    "DECISION_TABLE",
    "STATE_TRANSITION",
    "ERROR_GUESSING",
    "BLACK_BOX",
    "NEGATIVE",
    "BOUNDARY",
    "EQUIVALENCE_PARTITIONING",
}


def normalize_text(text: str) -> str:
    """Normalize text for deterministic duplicate comparison."""
    if not text:
        return ""
    return re.sub(r"\s+", " ", str(text).lower().strip())


def _extract_node_id(raw_token: str) -> Optional[str]:
    """Extract clean Mermaid node identifier from a node declaration like `A[Start]` or `B{Valid?}`."""
    token = raw_token.strip()
    if not token:
        return None
    # Strip trailing class shorthand `:::className`
    token = token.split(":::")[0].strip()
    match = NODE_ID_RE.match(token)
    if not match:
        return None
    return match.group(1)


def _parse_single_flowchart_block(raw_lines: List[str]) -> Dict[str, Any]:
    """Parse a single Mermaid flowchart/graph block into its own graph metrics."""
    nodes: List[str] = []
    node_set: Set[str] = set()
    edges: List[Dict[str, str]] = []
    edge_keys: Set[Tuple[str, str, str]] = set()

    def register_node(node_id: str) -> None:
        if node_id not in node_set:
            node_set.add(node_id)
            nodes.append(node_id)

    for line in raw_lines[1:]:
        if "%%" in line:
            line = line.split("%%", 1)[0].strip()
        if not line:
            continue

        lower_line = line.lower()
        if (
            lower_line.startswith("subgraph ")
            or lower_line == "end"
            or lower_line.startswith("classdef ")
            or lower_line.startswith("style ")
            or lower_line.startswith("class ")
            or lower_line.startswith("click ")
            or lower_line.startswith("direction ")
            or lower_line.startswith("linkstyle ")
        ):
            continue

        matches = list(EDGE_OP_RE.finditer(line))
        if not matches:
            continue

        segments: List[str] = []
        labels: List[str] = []
        last_end = 0
        for m in matches:
            segments.append(line[last_end:m.start()].strip())
            label = next((g.strip() for g in m.groups() if g is not None), "")
            labels.append(label)
            last_end = m.end()
        segments.append(line[last_end:].strip())

        for idx, label in enumerate(labels):
            src_parts = [p.strip() for p in segments[idx].split("&") if p.strip()]
            dst_parts = [p.strip() for p in segments[idx + 1].split("&") if p.strip()]
            for sp in src_parts:
                src_id = _extract_node_id(sp)
                if not src_id:
                    continue
                register_node(src_id)
                for dp in dst_parts:
                    dst_id = _extract_node_id(dp)
                    if not dst_id:
                        continue
                    register_node(dst_id)
                    ek = (src_id, dst_id, label)
                    if ek not in edge_keys:
                        edge_keys.add(ek)
                        edges.append({"source": src_id, "target": dst_id, "label": label})

    adj_undirected: Dict[str, Set[str]] = defaultdict(set)
    for e in edges:
        adj_undirected[e["source"]].add(e["target"])
        adj_undirected[e["target"]].add(e["source"])

    visited: Set[str] = set()
    components = 0
    for n in nodes:
        if n not in visited:
            components += 1
            queue: deque[str] = deque([n])
            visited.add(n)
            while queue:
                curr = queue.popleft()
                for nxt in adj_undirected[curr]:
                    if nxt not in visited:
                        visited.add(nxt)
                        queue.append(nxt)

    num_nodes = len(nodes)
    num_edges = len(edges)
    p_comp = max(1, components) if num_nodes > 0 else 0

    out_degree: Dict[str, int] = defaultdict(int)
    in_degree: Dict[str, int] = defaultdict(int)
    for e in edges:
        out_degree[e["source"]] += 1
        in_degree[e["target"]] += 1

    decision_nodes = [n for n in nodes if out_degree[n] >= 2]
    entry_nodes = [n for n in nodes if in_degree[n] == 0] or (nodes[:1] if nodes else [])
    exit_nodes = [n for n in nodes if out_degree[n] == 0]

    # Per-block multi-exit McCabe Cyclomatic Complexity: avoids global extra_exits inflation across diagrams.
    extra_exits = max(0, len(exit_nodes) - 1)
    vg = max(1, num_edges - num_nodes + 2 * p_comp + extra_exits) if num_nodes > 0 else 0

    return {
        "nodes": nodes,
        "edges": edges,
        "node_count": num_nodes,
        "edge_count": num_edges,
        "connected_components": p_comp,
        "cyclomatic_complexity": vg,
        "decision_nodes": decision_nodes,
        "entry_nodes": entry_nodes,
        "exit_nodes": exit_nodes,
    }


def parse_mermaid_flowchart(markdown_text: str) -> Dict[str, Any]:
    """
    Parse all Mermaid `flowchart` / `graph` blocks in a Markdown document.
    Computes McCabe Cyclomatic Complexity V(G) per block (summed) to avoid inflating V(G)
    when multiple independent diagrams exist in module-context.md.
    """
    blocks: List[Dict[str, Any]] = []
    for block_match in MERMAID_BLOCK_RE.finditer(markdown_text):
        block = block_match.group(1)
        raw_lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not raw_lines:
            continue
        header = raw_lines[0].lower()
        if not (header.startswith("flowchart") or header.startswith("graph")):
            continue
        parsed = _parse_single_flowchart_block(raw_lines)
        if parsed["node_count"] > 0:
            blocks.append(parsed)

    all_nodes: List[str] = []
    all_edges: List[Dict[str, str]] = []
    all_decisions: List[str] = []
    all_entries: List[str] = []
    all_exits: List[str] = []
    total_components = 0
    total_vg = 0

    for b in blocks:
        all_nodes.extend(b["nodes"])
        all_edges.extend(b["edges"])
        all_decisions.extend(b["decision_nodes"])
        all_entries.extend(b["entry_nodes"])
        all_exits.extend(b["exit_nodes"])
        total_components += b["connected_components"]
        total_vg += b["cyclomatic_complexity"]

    return {
        "flowchart_blocks_found": len(blocks),
        "blocks": blocks,
        "nodes": all_nodes,
        "edges": all_edges,
        "node_count": len(all_nodes),
        "edge_count": len(all_edges),
        "connected_components": total_components,
        "cyclomatic_complexity": total_vg,
        "decision_nodes": all_decisions,
        "entry_nodes": all_entries,
        "exit_nodes": all_exits,
    }


def _enumerate_block_paths(
    block: Dict[str, Any],
    start_index: int,
    max_paths: int,
) -> List[Dict[str, Any]]:
    """Enumerate basis independent paths for a single Mermaid flowchart block, keying edges by (src, dst, label)."""
    nodes: List[str] = block.get("nodes", [])
    edges: List[Dict[str, str]] = block.get("edges", [])
    if not nodes or not edges:
        return []

    adj: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    for e in edges:
        adj[e["source"]].append(e)

    entry_nodes: List[str] = block.get("entry_nodes", nodes[:1])
    raw_paths: List[Tuple[List[str], List[Tuple[str, str, str]]]] = []
    truncated = False

    def dfs(
        curr: str,
        node_path: List[str],
        edge_seq: List[Tuple[str, str, str]],
        visited_edges: Set[Tuple[str, str, str]],
    ) -> None:
        nonlocal truncated
        if len(raw_paths) >= max_paths * 6:
            truncated = True
            return
        outgoing = adj.get(curr, [])
        if not outgoing:
            raw_paths.append((list(node_path), list(edge_seq)))
            return

        progressed = False
        for e in outgoing:
            ek = (e["source"], e["target"], e["label"])
            if ek in visited_edges:
                continue
            progressed = True
            visited_edges.add(ek)
            node_path.append(e["target"])
            edge_seq.append(ek)
            if e["target"] in node_path[:-1]:
                raw_paths.append((list(node_path), list(edge_seq)))
            else:
                dfs(e["target"], node_path, edge_seq, visited_edges)
            node_path.pop()
            edge_seq.pop()
            visited_edges.remove(ek)

        if not progressed:
            raw_paths.append((list(node_path), list(edge_seq)))

    for start in entry_nodes:
        dfs(start, [start], [], set())

    # Key covered_edges by (src, dst, label) so parallel labeled edges are never skipped
    covered_edges: Set[Tuple[str, str, str]] = set()
    basis_paths: List[Dict[str, Any]] = []

    for raw_idx, (node_seq, edge_seq) in enumerate(raw_paths):
        new_edges = [ek for ek in edge_seq if ek not in covered_edges]
        if new_edges or not basis_paths:
            covered_edges.update(edge_seq)
            path_id = f"PATH-{start_index + len(basis_paths):02d}"
            basis_paths.append({
                "path_id": path_id,
                "nodes": node_seq,
                "edge_labels": [ek[2] for ek in edge_seq if ek[2]],
                "summary": " -> ".join(node_seq),
            })
            if len(basis_paths) >= max_paths:
                if raw_idx + 1 < len(raw_paths):
                    truncated = True
                break

    block["paths_truncated"] = truncated
    return basis_paths


def enumerate_independent_paths(graph: Dict[str, Any], max_paths: int = 50) -> List[Dict[str, Any]]:
    """
    Enumerate cycle-safe basis independent paths (PATH-01..PATH-N) per flowchart block.
    Each path introduces at least one newly traversed labeled edge (src, dst, label).
    """
    blocks: List[Dict[str, Any]] = graph.get("blocks") or [graph]
    all_paths: List[Dict[str, Any]] = []
    graph_truncated = False
    for block in blocks:
        remaining = max_paths - len(all_paths)
        if remaining <= 0:
            graph_truncated = True
            break
        block_paths = _enumerate_block_paths(block, start_index=len(all_paths) + 1, max_paths=remaining)
        if block.get("paths_truncated"):
            graph_truncated = True
        all_paths.extend(block_paths)
    graph["paths_truncated"] = graph_truncated
    return all_paths


def _extract_path_refs(tc: Dict[str, Any]) -> Set[str]:
    """Extract all PATH-xx tokens from path_ref, requirement_ref, id, or notes."""
    refs: Set[str] = set()
    for field in ("path_ref", "requirement_ref", "notes", "name"):
        val = tc.get(field, "")
        if isinstance(val, list):
            val = " ".join(str(x) for x in val)
        if val:
            for m in PATH_ID_RE.findall(str(val)):
                refs.add(m.upper())
    return refs


def _is_blackbox_testcase(tc: Dict[str, Any], path_refs: Set[str]) -> bool:
    """Determine whether a test case provides Black-Box (EP/BVA/Decision Table/Negative) coverage."""
    layer = str(tc.get("layer", "")).strip().lower()
    if layer in ("black-box", "black_box", "blackbox", "grey-box", "grey_box", "greybox"):
        return True

    technique = str(tc.get("technique", "")).strip().upper().replace("-", "_").replace(" ", "_")
    if technique in BLACKBOX_TECHNIQUES:
        return True

    tc_id = str(tc.get("id", "")).strip()
    if BLACKBOX_ID_PREFIX_RE.match(tc_id):
        return True

    # If a testcase does not merely map to a single PATH-xx (i.e., additive non-path case)
    if not path_refs and layer != "white-box":
        return True

    return False


def validate_greybox_path_coverage(
    module_context_md: str,
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Validate Grey-Box (White-Box Independent Path + Black-Box ISTQB) coverage,
    deduplication, and strict superset invariant (total_unique > white_box_baseline).
    """
    graph = parse_mermaid_flowchart(module_context_md)
    enumerated_paths = enumerate_independent_paths(graph)
    testcases: List[Dict[str, Any]] = payload.get("testcases", [])
    infeasible_raw: List[Dict[str, Any]] = payload.get("infeasible_paths", [])

    # Normalize justified infeasible paths
    justified_infeasible: Dict[str, str] = {}
    invalid_infeasible: List[str] = []
    for item in infeasible_raw:
        pid = str(item.get("path_id", "")).strip().upper()
        reason = str(item.get("reason", "")).strip()
        if pid and reason:
            justified_infeasible[pid] = reason
        elif pid:
            invalid_infeasible.append(pid)

    violations: List[Dict[str, Any]] = []

    if graph["flowchart_blocks_found"] == 0 or graph["node_count"] == 0:
        violations.append({
            "gate": "GATE_1_MERMAID_FLOWCHART",
            "severity": "BLOCK",
            "message": "No valid Mermaid flowchart/graph found in module-context.md.",
        })

    if invalid_infeasible:
        violations.append({
            "gate": "GATE_1_INFEASIBLE_JUSTIFICATION",
            "severity": "BLOCK",
            "message": f"Infeasible paths declared without reason: {invalid_infeasible}",
        })

    # ------------------------------------------------------------------
    # Gate 1: White-Box Independent Path Coverage
    # ------------------------------------------------------------------
    feasible_paths = [p for p in enumerated_paths if p["path_id"] not in justified_infeasible]
    feasible_path_ids = [p["path_id"] for p in feasible_paths]

    covered_path_ids: Set[str] = set()
    blackbox_tc_ids: List[str] = []
    whitebox_tc_ids: List[str] = []

    for idx, tc in enumerate(testcases):
        tc_id = str(tc.get("id", f"ROW-{idx + 1}"))
        p_refs = _extract_path_refs(tc)
        covered_path_ids.update(p_refs)
        if p_refs:
            whitebox_tc_ids.append(tc_id)
        if _is_blackbox_testcase(tc, p_refs):
            blackbox_tc_ids.append(tc_id)

    orphan_paths = [pid for pid in feasible_path_ids if pid not in covered_path_ids]
    if orphan_paths:
        violations.append({
            "gate": "GATE_1_WHITEBOX_PATH_COVERAGE",
            "severity": "BLOCK",
            "message": (
                f"Uncovered White-Box independent paths ({len(orphan_paths)}): {orphan_paths}. "
                "Every feasible PATH-xx must be covered by >= 1 test case or justified in infeasible_paths."
            ),
        })

    # White-Box baseline count = feasible independent paths (bounded by V(G) minus justified infeasible)
    vg = graph["cyclomatic_complexity"]
    vg_feasible = max(1, vg - len(justified_infeasible)) if vg > 0 else 0
    white_box_baseline_count = max(len(feasible_paths), vg_feasible)

    # ------------------------------------------------------------------
    # Gate 2: Zero Duplicate Test Cases (Across White-Box & Black-Box)
    # ------------------------------------------------------------------
    sig_steps_data: Dict[Tuple[str, str, str, str], List[Tuple[int, str]]] = defaultdict(list)
    sig_name_steps: Dict[Tuple[str, str], List[Tuple[int, str]]] = defaultdict(list)

    for idx, tc in enumerate(testcases):
        tc_id = str(tc.get("id", f"ROW-{idx + 1}"))
        norm_name = normalize_text(tc.get("name", ""))
        norm_pre = normalize_text(tc.get("preconditions", ""))
        norm_steps = normalize_text(tc.get("steps", ""))
        norm_data = normalize_text(tc.get("test_data", ""))
        norm_exp = normalize_text(tc.get("expected_result", ""))

        # Include norm_pre and norm_exp so distinct RBAC/expected-outcome cases are NOT falsely flagged
        if norm_steps:
            sig_steps_data[(norm_pre, norm_steps, norm_data, norm_exp)].append((idx, tc_id))
        if norm_name and norm_steps:
            sig_name_steps[(norm_name, norm_steps)].append((idx, tc_id))

    duplicate_groups: List[Dict[str, Any]] = []
    seen_group_sets: Set[Tuple[str, ...]] = set()
    redundant_indices: Set[int] = set()

    for (p_val, s_val, d_val, _exp_val), pairs in sig_steps_data.items():
        if len(pairs) > 1:
            ids = [tc_id for _, tc_id in pairs]
            key = tuple(sorted(ids))
            redundant_indices.update(row_idx for row_idx, _ in pairs[1:])
            if key not in seen_group_sets:
                seen_group_sets.add(key)
                duplicate_groups.append({
                    "reason": "Identical normalized preconditions, steps, and test_data (White-Box / Black-Box overlap)",
                    "duplicate_ids": ids,
                    "preconditions_preview": p_val[:60],
                    "steps_preview": s_val[:80],
                    "test_data_preview": d_val[:60],
                })

    for (n_val, _s_val), pairs in sig_name_steps.items():
        if len(pairs) > 1:
            ids = [tc_id for _, tc_id in pairs]
            key = tuple(sorted(ids))
            redundant_indices.update(row_idx for row_idx, _ in pairs[1:])
            if key not in seen_group_sets:
                seen_group_sets.add(key)
                duplicate_groups.append({
                    "reason": "Identical normalized name and steps",
                    "duplicate_ids": ids,
                    "name_preview": n_val[:80],
                })

    duplicate_excess_count = len(redundant_indices)

    if duplicate_groups:
        violations.append({
            "gate": "GATE_2_ZERO_DUPLICATES",
            "severity": "BLOCK",
            "message": (
                f"Found {len(duplicate_groups)} duplicate test case group(s). "
                "Merge overlapping White-Box path cases and Black-Box cases into a single test case."
            ),
        })

    # ------------------------------------------------------------------
    # Gate 3: Strict Grey-Box Superset Rule (Total Unique > White-Box Count)
    # ------------------------------------------------------------------
    total_unique_testcases = max(0, len(testcases) - duplicate_excess_count)
    if white_box_baseline_count > 0 and total_unique_testcases <= white_box_baseline_count:
        violations.append({
            "gate": "GATE_3_GREYBOX_SUPERSET",
            "severity": "BLOCK",
            "message": (
                f"Grey-Box superset rule violated: total_unique_testcases ({total_unique_testcases}) "
                f"must be strictly greater than white_box_baseline_count ({white_box_baseline_count}). "
                "Add distinct Black-Box test cases (BVA, EP, Decision Table, Negative) and set "
                '"layer": "black-box" or "technique": "BVA"|"EP"|"DECISION_TABLE"|"STATE_TRANSITION"|"ERROR_GUESSING" on Black-Box testcases.'
            ),
        })

    # ------------------------------------------------------------------
    # Gate 4: Explicit Black-Box Contribution
    # ------------------------------------------------------------------
    if not blackbox_tc_ids:
        violations.append({
            "gate": "GATE_4_BLACKBOX_CONTRIBUTION",
            "severity": "BLOCK",
            "message": (
                "No Black-Box test cases detected (EP, BVA, Decision Table, State Transition, Negative). "
                "Grey-Box testing requires both White-Box independent paths and Black-Box techniques. "
                'Set "layer": "black-box" or "technique": "BVA"|"EP"|"DECISION_TABLE"|"STATE_TRANSITION"|"ERROR_GUESSING" on Black-Box testcases.'
            ),
        })

    is_valid = len(violations) == 0

    return {
        "is_valid": is_valid,
        "graph_metrics": {
            "flowchart_blocks_found": graph["flowchart_blocks_found"],
            "node_count": graph["node_count"],
            "edge_count": graph["edge_count"],
            "connected_components": graph["connected_components"],
            "cyclomatic_complexity": vg,
            "decision_nodes": graph["decision_nodes"],
            "paths_truncated": bool(graph.get("paths_truncated", False)),
        },
        "path_coverage": {
            "total_enumerated_paths": len(enumerated_paths),
            "justified_infeasible_count": len(justified_infeasible),
            "feasible_path_count": len(feasible_paths),
            "white_box_baseline_count": white_box_baseline_count,
            "covered_path_ids": sorted(covered_path_ids),
            "orphan_paths": orphan_paths,
            "enumerated_paths": enumerated_paths,
        },
        "greybox_metrics": {
            "total_testcases": len(testcases),
            "duplicate_groups_count": len(duplicate_groups),
            "duplicate_excess_count": duplicate_excess_count,
            "total_unique_testcases": total_unique_testcases,
            "white_box_baseline_count": white_box_baseline_count,
            "superset_satisfied": total_unique_testcases > white_box_baseline_count,
            "whitebox_linked_count": len(whitebox_tc_ids),
            "blackbox_count": len(blackbox_tc_ids),
            "duplicate_groups": duplicate_groups,
        },
        "violations": violations,
    }


def _build_cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Grey-Box Independent Path Coverage & Deduplication Validator. "
            "Computes McCabe V(G) and independent paths from module-context.md Mermaid flowcharts, "
            "then verifies zero duplicates and total_unique_testcases > white_box_baseline_count."
        )
    )
    parser.add_argument(
        "--analyze",
        metavar="MODULE_CONTEXT_MD",
        help="Analyze Mermaid flowchart in module-context.md and print V(G) + enumerated PATH-01..N.",
    )
    parser.add_argument(
        "module_context",
        nargs="?",
        help="Path to module-context.md containing Mermaid flowchart.",
    )
    parser.add_argument(
        "payload_json",
        nargs="?",
        help="Path to testcases JSON payload.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output machine-readable JSON.",
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Emit compact token-lean output (minified summary, top 5 violations).",
    )
    return parser


def main() -> None:
    parser = _build_cli_parser()
    args = parser.parse_args()

    if args.analyze:
        ctx_path = Path(args.analyze)
        if not ctx_path.is_file():
            print(f"[ERROR] File not found: {ctx_path}", file=sys.stderr)
            sys.exit(1)
        md_text = ctx_path.read_text(encoding="utf-8")
        graph = parse_mermaid_flowchart(md_text)
        paths = enumerate_independent_paths(graph)
        compact_graph = {k: v for k, v in graph.items() if k != "blocks"}
        result = {"graph_metrics": compact_graph, "independent_paths": paths}
        if args.json:
            if args.compact:
                print(json.dumps(result, separators=(",", ":"), ensure_ascii=False))
            else:
                print(json.dumps(result, indent=2, ensure_ascii=False))
        else:
            print(f"[ANALYZE] {ctx_path.name}")
            print(
                f"  Blocks: {graph['flowchart_blocks_found']} | Nodes (N): {graph['node_count']} "
                f"| Edges (E): {graph['edge_count']} | V(G): {graph['cyclomatic_complexity']}"
            )
            limit = 10 if args.compact else len(paths)
            print(f"  Enumerated Independent Paths ({len(paths)}):")
            for p in paths[:limit]:
                lbl_str = f" [{', '.join(p['edge_labels'])}]" if p["edge_labels"] else ""
                print(f"    - {p['path_id']}: {p['summary']}{lbl_str}")
            if len(paths) > limit:
                print(f"    ... (+{len(paths) - limit} more paths)")
        sys.exit(0 if graph["flowchart_blocks_found"] > 0 else 1)

    if not args.module_context or not args.payload_json:
        parser.print_help()
        sys.exit(1)

    ctx_path = Path(args.module_context)
    pay_path = Path(args.payload_json)
    if not ctx_path.is_file():
        print(f"[ERROR] module-context file not found: {ctx_path}", file=sys.stderr)
        sys.exit(1)
    if not pay_path.is_file():
        print(f"[ERROR] payload JSON file not found: {pay_path}", file=sys.stderr)
        sys.exit(1)

    md_text = ctx_path.read_text(encoding="utf-8")
    payload = json.loads(pay_path.read_text(encoding="utf-8"))
    report = validate_greybox_path_coverage(md_text, payload)

    if args.json:
        if args.compact:
            compact_rep = {
                "is_valid": report["is_valid"],
                "vg": report["graph_metrics"]["cyclomatic_complexity"],
                "white_box_baseline": report["path_coverage"]["white_box_baseline_count"],
                "unique_testcases": report["greybox_metrics"]["total_unique_testcases"],
                "duplicates": report["greybox_metrics"]["duplicate_groups_count"],
                "orphan_paths": report["path_coverage"]["orphan_paths"],
                "violations": report["violations"][:5],
            }
            print(json.dumps(compact_rep, separators=(",", ":"), ensure_ascii=False))
        else:
            print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        gm = report["graph_metrics"]
        gb = report["greybox_metrics"]
        pc = report["path_coverage"]
        status = "PASS" if report["is_valid"] else "FAIL"
        print(f"[{status}] Grey-Box Independent Path Coverage Audit")
        print(
            f"  Mermaid Graph: Blocks={gm['flowchart_blocks_found']}, N={gm['node_count']}, "
            f"E={gm['edge_count']}, V(G)={gm['cyclomatic_complexity']} | White-Box Baseline: {pc['white_box_baseline_count']}"
        )
        print(
            f"  Test Suite: Total={gb['total_testcases']} | Unique={gb['total_unique_testcases']} "
            f"| Duplicates={gb['duplicate_groups_count']} | Black-Box={gb['blackbox_count']}"
        )
        print(
            f"  Superset Check (Unique {gb['total_unique_testcases']} > White-Box {gb['white_box_baseline_count']}): "
            f"{'OK' if gb['superset_satisfied'] else 'VIOLATION'}"
        )
        if report["violations"]:
            max_v = 5 if args.compact else len(report["violations"])
            print("  Violations:")
            for v in report["violations"][:max_v]:
                print(f"    - [{v['gate']}] {v['message']}")
            if len(report["violations"]) > max_v:
                print(f"    ... (+{len(report['violations']) - max_v} more violations)")

    sys.exit(0 if report["is_valid"] else 1)


if __name__ == "__main__":
    main()
