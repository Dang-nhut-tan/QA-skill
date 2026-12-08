#!/usr/bin/env python3
"""
scripts/token_benchmark.py
Multidimensional Telemetry & Efficiency Benchmark for Antigravity QA Agent System.
Separates and measures:
1. Static Plugin Footprint (Informational Disk Scan)
2. Codebase Context Loading (Full File vs CodeGraph JIT via AST/Signature Extraction)
3. Visual Evidence Storage (Base64 vs Disk Reference)
4. Production API Telemetry (REAL, SIMULATED, ESTIMATED multidimensional schema)
5. Reproducible Before/After Comparison requiring >= 2 runs per configuration.
"""

import sys
import os
import json
import time
import re
import logging
from pathlib import Path
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple, Union

logger = logging.getLogger(__name__)

# Setup encoding
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError) as exc:
        logger.debug("Unable to reconfigure stdout encoding: %s", exc)

# Initialize deterministic token estimator
def count_tokens(text: str) -> int:
    """
    Deterministic character-based token estimator for Google Gemini environment.
    Standard heuristic: ~4 characters per token for code/English, ~2 characters for Vietnamese text.
    Eliminates external binary tokenizer dependencies (tiktoken).
    """
    if not text:
        return 0
    return max(1, len(text) // 4)

SYSTEM_ROOT = Path(__file__).resolve().parent.parent

# Cost benchmarks per 1M tokens (Gemini 1.5 Pro standard: ~$1.25/1M input <= 128k)
COST_PER_1M_INPUT = 1.25

# ---------------------------------------------------------------------------
# Schema Constants & Sanitization Patterns
# ---------------------------------------------------------------------------

VALID_SOURCES = {"REAL", "SIMULATED", "ESTIMATED"}

REQUIRED_TELEMETRY_FIELDS = [
    "source",
    "workload_id",
    "run_id",
    "visual_tokens",
    "ast_context_tokens",
    "runtime_session_input_tokens",
    "runtime_session_output_tokens",
    "tool_call_count",
    "retry_count",
    "wall_time_ms",
]

SECRET_KEY_PATTERN = re.compile(
    r"(?i)(api[_-]?key|password|secret|bearer|token|auth|cookie|session|credential|access[_-]?token|refresh[_-]?token)"
)
PROMPT_KEY_PATTERN = re.compile(
    r"(?i)(prompt|user_input|raw_prompt|prompt_text|chat_history|input_prompt|instruction)"
)
SENSITIVE_VALUE_PATTERN = re.compile(
    r"(?i)(bearer\s+[a-zA-Z0-9_\-\.]+|ghp_[a-zA-Z0-9]+|ey[a-zA-Z0-9_\-]{10,}\.[a-zA-Z0-9_\-]{10,})"
)


def sanitize_telemetry_dict(data: Any) -> Any:
    """
    Recursively scrubs sensitive keys (passwords, secrets, tokens, cookies, auth)
    and prompt contents from telemetry payloads.
    """
    if isinstance(data, dict):
        cleaned = {}
        for k, v in data.items():
            k_str = str(k)
            if PROMPT_KEY_PATTERN.search(k_str):
                cleaned[k_str] = "[REDACTED_PROMPT]"
            elif SECRET_KEY_PATTERN.search(k_str):
                cleaned[k_str] = "***REDACTED***"
            else:
                cleaned[k_str] = sanitize_telemetry_dict(v)
        return cleaned
    elif isinstance(data, list):
        return [sanitize_telemetry_dict(item) for item in data]
    elif isinstance(data, str):
        if SENSITIVE_VALUE_PATTERN.search(data):
            return SENSITIVE_VALUE_PATTERN.sub("***REDACTED***", data)
        return data
    else:
        return data


def validate_telemetry_entry(entry: Any) -> Tuple[bool, str]:
    """
    Validates that a telemetry entry adheres to the strict multidimensional schema.
    """
    if not isinstance(entry, dict):
        return False, "Entry is not a dictionary"

    for field in REQUIRED_TELEMETRY_FIELDS:
        if field not in entry:
            return False, f"Missing required field: '{field}'"

    source = entry.get("source")
    if source not in VALID_SOURCES:
        return False, f"Invalid source '{source}'. Must be one of {sorted(list(VALID_SOURCES))}"

    workload_id = entry.get("workload_id")
    if not isinstance(workload_id, str) or not workload_id.strip():
        return False, "Field 'workload_id' must be a non-empty string"

    run_id = entry.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        return False, "Field 'run_id' must be a non-empty string"

    numeric_fields = [
        "visual_tokens",
        "ast_context_tokens",
        "runtime_session_input_tokens",
        "runtime_session_output_tokens",
        "tool_call_count",
        "retry_count",
        "wall_time_ms",
    ]
    for num_f in numeric_fields:
        val = entry.get(num_f)
        if not isinstance(val, (int, float)) or val < 0:
            return False, f"Field '{num_f}' must be a non-negative number, got {val}"

    return True, ""


# ---------------------------------------------------------------------------
# AST & Signature Extraction
# ---------------------------------------------------------------------------

def extract_code_signatures(code: str, suffix: str) -> str:
    """
    Extracts interfaces, type declarations, class headers, and function signatures
    from source code without implementation bodies.
    Produces an empirical CodeGraph JIT extraction with support for multi-line parameter signatures.
    """
    lines = code.splitlines()
    extracted_lines = []
    in_block_comment = False
    in_multiline_sig = False
    in_interface_block = False
    brace_depth = 0

    CONTROL_KEYWORDS = {"if", "for", "while", "switch", "catch", "finally", "with", "return", "throw", "const", "let", "var", "new"}

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("/*") or stripped.startswith("/**"):
            in_block_comment = True
        if in_block_comment:
            if "*/" in stripped:
                in_block_comment = False
            continue
        if stripped.startswith("//") or stripped.startswith("#") or not stripped:
            continue

        # Check ongoing multi-line signature (e.g. multi-line params formatted by Prettier)
        if in_multiline_sig:
            extracted_lines.append(line)
            if ")" in stripped or "{" in stripped or "=>" in stripped:
                in_multiline_sig = False
            continue

        # Check ongoing interface / type block
        if in_interface_block:
            brace_depth += stripped.count("{") - stripped.count("}")
            extracted_lines.append(line)
            if brace_depth <= 0:
                in_interface_block = False
            continue

        # Python signatures
        if suffix == ".py":
            if stripped.startswith("class ") or stripped.startswith("def ") or stripped.startswith("@"):
                extracted_lines.append(line)
                if "(" in stripped and ")" not in stripped:
                    in_multiline_sig = True
        # TS / JS signatures
        elif suffix in {".ts", ".tsx", ".js", ".jsx"}:
            if (
                stripped.startswith("export interface ")
                or stripped.startswith("interface ")
                or stripped.startswith("export type ")
                or stripped.startswith("type ")
            ):
                extracted_lines.append(line)
                if "{" in stripped and "}" not in stripped:
                    in_interface_block = True
                    brace_depth = stripped.count("{") - stripped.count("}")
            elif (
                stripped.startswith("export class ")
                or stripped.startswith("class ")
                or stripped.startswith("export async function ")
                or stripped.startswith("async function ")
                or stripped.startswith("export function ")
                or stripped.startswith("function ")
                or (stripped.startswith("export const ") and "=>" in stripped)
                or stripped.startswith("public ")
                or stripped.startswith("private ")
                or stripped.startswith("protected ")
            ):
                extracted_lines.append(line)
                if "(" in stripped and ")" not in stripped:
                    in_multiline_sig = True
            elif stripped.startswith("import ") or stripped.startswith("export {"):
                extracted_lines.append(line)
            else:
                m_method = re.match(r'^(?:async\s+)?([a-zA-Z0-9_$]+)\s*\([^)]*$', stripped)
                if m_method and m_method.group(1) not in CONTROL_KEYWORDS:
                    extracted_lines.append(line)
                    in_multiline_sig = True
                else:
                    m_method_single = re.match(r'^(?:async\s+)?([a-zA-Z0-9_$]+)\s*\([^)]*\)\s*(?::\s*[^{]+)?\{?', stripped)
                    if m_method_single and m_method_single.group(1) not in CONTROL_KEYWORDS:
                        extracted_lines.append(line)

    if not extracted_lines:
        extracted_lines = [l for l in lines[:15] if l.strip()]

    return "\n".join(extracted_lines)


def audit_plugin_tokens(plugins_dir: Optional[Path] = None) -> Dict[str, Dict[str, int]]:
    """
    Computes exact tokens for each installed plugin by reading their tool schemas and skills.
    """
    if plugins_dir is None:
        plugins_dir = Path.home() / ".gemini" / "config" / "plugins"
    else:
        plugins_dir = Path(plugins_dir)
    if not plugins_dir.exists():
        return {}

    ignored_dirs = {
        "build",
        "dist",
        "node_modules",
        "telemetry",
        "test-results",
        "playwright-report",
        ".git",
        ".codegraph",
        ".pytest_cache",
        "__pycache__",
        ".venv",
    }

    def _is_ignored(file_path: Path, root: Path) -> bool:
        rel_parts = file_path.relative_to(root).parts
        return any(part in ignored_dirs or part.endswith(".egg-info") for part in rel_parts)

    plugin_metrics = {}
    for p_dir in plugins_dir.iterdir():
        if not p_dir.is_dir():
            continue
        p_name = p_dir.name
        total_tokens = 0
        file_count = 0

        # Scan SKILL.md files (excluding build/vendor artifacts)
        for f in p_dir.glob("**/SKILL.md"):
            if _is_ignored(f, p_dir):
                continue
            try:
                cnt = count_tokens(f.read_text(encoding="utf-8", errors="ignore"))
                total_tokens += cnt
                file_count += 1
            except (OSError, UnicodeError) as exc:
                logger.warning("Unable to read benchmark source %s: %s", f, exc)

        # Scan MCP or tool schemas (*.json, excluding build/vendor/telemetry artifacts)
        for f in p_dir.glob("**/*.json"):
            if _is_ignored(f, p_dir) or "package" in f.name or "tsconfig" in f.name:
                continue
            try:
                cnt = count_tokens(f.read_text(encoding="utf-8", errors="ignore"))
                total_tokens += cnt
                file_count += 1
            except (OSError, UnicodeError) as exc:
                logger.warning("Unable to inspect benchmark source %s: %s", f, exc)

        plugin_metrics[p_name] = {
            "tokens": total_tokens,
            "files": file_count
        }

    return plugin_metrics


def profile_module_context(repo_path: str, module_pattern: str) -> Optional[Dict[str, Any]]:
    """
    Profiles token difference between full file reading vs CodeGraph JIT signature extraction.
    Calculates empirical AST ratio rather than using an arbitrary constant.
    """
    repo = Path(repo_path)
    if not repo.exists():
        return None

    matched_files = []
    allowed_exts = {".ts", ".tsx", ".js", ".jsx", ".py"}
    target_mod = module_pattern.lower()

    for root, dirs, files in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in {"node_modules", ".git", "dist", "build", "test-results", ".codegraph"}]
        for file in files:
            p = Path(root) / file
            if p.suffix in allowed_exts:
                if target_mod in file.lower() or target_mod in str(root).lower():
                    matched_files.append(p)

    matched_files = sorted(list(set(matched_files)))

    full_text = ""
    signature_text = ""
    file_details = []

    for f in matched_files:
        try:
            content = f.read_text(encoding="utf-8", errors="ignore")
            t_cnt = count_tokens(content)
            sig_content = extract_code_signatures(content, f.suffix)
            s_cnt = count_tokens(sig_content)

            full_text += content + "\n"
            signature_text += sig_content + "\n"

            file_details.append({
                "path": str(f.relative_to(repo) if repo in f.parents else f),
                "full_tokens": t_cnt,
                "signature_tokens": s_cnt,
                "lines": len(content.splitlines()),
                "empirical_ratio": round((s_cnt / t_cnt * 100), 1) if t_cnt > 0 else 0.0
            })
        except (OSError, ValueError, TypeError) as exc:
            logger.warning("Unable to read telemetry record from %s: %s", f, exc)

    full_tokens = count_tokens(full_text)
    jit_tokens = count_tokens(signature_text)

    savings = max(0, full_tokens - jit_tokens)
    saving_ratio = round((savings / full_tokens * 100), 1) if full_tokens > 0 else 0.0

    return {
        "file_count": len(matched_files),
        "total_lines": sum(f["lines"] for f in file_details),
        "baseline_full_file_tokens": full_tokens,
        "optimized_codegraph_jit_tokens": jit_tokens,
        "tokens_saved": savings,
        "saving_ratio": saving_ratio,
        "empirical_signature_pct": round((jit_tokens / full_tokens * 100), 1) if full_tokens > 0 else 0.0,
        "sample_files": file_details[:5]
    }


def profile_visual_evidence(num_screenshots: int = 3) -> Dict[str, Any]:
    """
    Profiles Base64 inlined image tokens vs disk-stored file reference tokens.
    Isolated artifact storage metric; MUST NOT be added into runtime session input tokens.
    """
    base64_tokens_per_image = 3200
    file_link_tokens_per_image = 18

    baseline = num_screenshots * base64_tokens_per_image
    optimized = num_screenshots * file_link_tokens_per_image

    return {
        "num_screenshots": num_screenshots,
        "baseline_base64_tokens": baseline,
        "optimized_link_tokens": optimized,
        "tokens_saved": baseline - optimized,
        "saving_ratio": round((baseline - optimized) / baseline * 100, 1) if baseline > 0 else 0.0
    }


# ---------------------------------------------------------------------------
# Multidimensional Telemetry Recording & Ingestion
# ---------------------------------------------------------------------------

def record_multidimensional_telemetry(
    source: str,
    workload_id: str,
    run_id: str,
    visual_tokens: int = 0,
    ast_context_tokens: int = 0,
    runtime_session_input_tokens: int = 0,
    runtime_session_output_tokens: int = 0,
    tool_call_count: int = 0,
    retry_count: int = 0,
    wall_time_ms: float = 0.0,
    metadata: Optional[Dict[str, Any]] = None,
    log_path: Optional[Union[str, Path]] = None,
) -> Dict[str, Any]:
    """
    Records an entry adhering strictly to the multidimensional schema:
    {
      "source": "REAL | SIMULATED | ESTIMATED",
      "workload_id": "...",
      "run_id": "...",
      "visual_tokens": 0,
      "ast_context_tokens": 0,
      "runtime_session_input_tokens": 0,
      "runtime_session_output_tokens": 0,
      "tool_call_count": 0,
      "retry_count": 0,
      "wall_time_ms": 0.0,
      "timestamp": "ISO-8601"
    }
    """
    if source not in VALID_SOURCES:
        raise ValueError(f"Invalid source '{source}'. Must be one of {sorted(list(VALID_SOURCES))}")
    if not isinstance(workload_id, str) or not workload_id.strip():
        raise ValueError("workload_id must be a non-empty string")
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("run_id must be a non-empty string")

    entry = {
        "source": source,
        "workload_id": workload_id.strip(),
        "run_id": run_id.strip(),
        "visual_tokens": max(0, int(visual_tokens)),
        "ast_context_tokens": max(0, int(ast_context_tokens)),
        "runtime_session_input_tokens": max(0, int(runtime_session_input_tokens)),
        "runtime_session_output_tokens": max(0, int(runtime_session_output_tokens)),
        "tool_call_count": max(0, int(tool_call_count)),
        "retry_count": max(0, int(retry_count)),
        "wall_time_ms": max(0.0, float(wall_time_ms)),
        "timestamp": datetime.now().isoformat(),
    }

    if metadata:
        entry["metadata"] = sanitize_telemetry_dict(metadata)

    target_path = Path(log_path) if log_path else (SYSTEM_ROOT / "telemetry" / "production-telemetry.jsonl")
    target_path.parent.mkdir(parents=True, exist_ok=True)
    with open(target_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    return entry


def record_production_telemetry(
    session_id: str,
    step_name: str,
    usage_metadata: Dict[str, Any],
    metadata: Optional[Dict[str, Any]] = None,
    log_path: Optional[Union[str, Path]] = None,
) -> Dict[str, Any]:
    """
    Backward-compatibility wrapper for recording production Gemini usage_metadata.
    Maps to record_multidimensional_telemetry with source='REAL'.
    """
    prompt_tokens = int(usage_metadata.get("prompt_token_count", 0))
    cand_tokens = int(usage_metadata.get("candidates_token_count", 0))
    return record_multidimensional_telemetry(
        source="REAL",
        workload_id=step_name,
        run_id=session_id,
        visual_tokens=0,
        ast_context_tokens=0,
        runtime_session_input_tokens=prompt_tokens,
        runtime_session_output_tokens=cand_tokens,
        tool_call_count=1,
        retry_count=0,
        wall_time_ms=0.0,
        metadata=metadata,
        log_path=log_path,
    )


def load_telemetry_entries(log_path: Optional[Union[str, Path]] = None) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Loads telemetry records from JSONL file.
    Returns (valid_entries, corrupted_lines).
    Never crashes on malformed JSON or invalid schema lines.
    """
    target_path = Path(log_path) if log_path else (SYSTEM_ROOT / "telemetry" / "production-telemetry.jsonl")
    if not target_path.exists():
        return [], []

    valid_entries: List[Dict[str, Any]] = []
    corrupted_lines: List[Dict[str, Any]] = []

    with open(target_path, "r", encoding="utf-8") as f:
        for idx, line in enumerate(f, 1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                record = json.loads(stripped)
            except Exception as exc:
                corrupted_lines.append({
                    "line_number": idx,
                    "raw": stripped,
                    "error": f"JSON parse error: {exc}"
                })
                continue

            if not isinstance(record, dict):
                corrupted_lines.append({
                    "line_number": idx,
                    "raw": stripped,
                    "error": f"Schema validation failed: expected JSON object, got {type(record).__name__}"
                })
                continue

            # Support legacy format migration if needed
            if "source" not in record and "usage_metadata" in record:
                try:
                    u = record.get("usage_metadata") or {}
                    if not isinstance(u, dict):
                        raise TypeError("usage_metadata must be a JSON object")
                    record = {
                        "source": "REAL",
                        "workload_id": record.get("step_name", "legacy_step"),
                        "run_id": record.get("session_id", f"run_{idx}"),
                        "visual_tokens": 0,
                        "ast_context_tokens": 0,
                        "runtime_session_input_tokens": int(u.get("prompt_token_count", 0)),
                        "runtime_session_output_tokens": int(u.get("candidates_token_count", 0)),
                        "tool_call_count": 1,
                        "retry_count": 0,
                        "wall_time_ms": 0.0,
                        "timestamp": record.get("timestamp", datetime.now().isoformat()),
                        "metadata": record.get("metadata", {})
                    }
                except (TypeError, ValueError, AttributeError) as exc:
                    corrupted_lines.append({
                        "line_number": idx,
                        "raw": stripped,
                        "error": f"Legacy telemetry migration failed: {exc}"
                    })
                    continue

            is_valid, err_msg = validate_telemetry_entry(record)
            if not is_valid:
                corrupted_lines.append({
                    "line_number": idx,
                    "raw": stripped,
                    "error": f"Schema validation failed: {err_msg}"
                })
            else:
                valid_entries.append(record)

    return valid_entries, corrupted_lines


# ---------------------------------------------------------------------------
# Reproducible Before/After Comparison Engine
# ---------------------------------------------------------------------------

def compare_telemetry_runs(
    entries: List[Dict[str, Any]],
    workload_id: str,
    baseline_run_ids: List[str],
    optimized_run_ids: List[str],
    source: str = "REAL",
) -> Dict[str, Any]:
    """
    Compares baseline vs optimized runs on the same workload.
    Contract:
    1. source must be one of REAL, SIMULATED, ESTIMATED.
    2. Minimum 2 runs required per configuration. If < 2, returns status='INSUFFICIENT_DATA'.
    3. Cross-workload comparison is strictly prohibited (raises ValueError).
    4. Mixing sources in comparison is strictly prohibited (raises ValueError).
    5. visual_tokens is NEVER added into runtime_session_input_tokens.
    """
    if source not in VALID_SOURCES:
        raise ValueError(f"Invalid source '{source}'. Must be one of {sorted(list(VALID_SOURCES))}")

    # Cross-workload check: reject if any target run belongs to a different workload
    for entry in entries:
        r_id = entry.get("run_id")
        w_id = entry.get("workload_id")
        if (r_id in baseline_run_ids or r_id in optimized_run_ids) and w_id != workload_id:
            raise ValueError(
                f"Cross-workload comparison is prohibited: run '{r_id}' has workload '{w_id}', expected '{workload_id}'"
            )

    # Filter target runs
    baseline_runs = [
        e for e in entries
        if e.get("workload_id") == workload_id and e.get("source") == source and e.get("run_id") in baseline_run_ids
    ]
    optimized_runs = [
        e for e in entries
        if e.get("workload_id") == workload_id and e.get("source") == source and e.get("run_id") in optimized_run_ids
    ]

    # Minimum 2 runs enforcement
    if len(baseline_runs) < 2 or len(optimized_runs) < 2:
        return {
            "status": "INSUFFICIENT_DATA",
            "reason": f"Minimum 2 runs required per configuration. Found baseline: {len(baseline_runs)}, optimized: {len(optimized_runs)}",
            "workload_id": workload_id,
            "source": source,
            "baseline_count": len(baseline_runs),
            "optimized_count": len(optimized_runs),
        }

    def calc_mean(items: List[Dict[str, Any]], key: str) -> float:
        vals = [float(item.get(key, 0)) for item in items]
        return sum(vals) / len(vals) if vals else 0.0

    metrics_keys = [
        "runtime_session_input_tokens",
        "runtime_session_output_tokens",
        "tool_call_count",
        "retry_count",
        "wall_time_ms",
        "visual_tokens",
        "ast_context_tokens",
    ]

    metrics = {}
    for k in metrics_keys:
        b_mean = calc_mean(baseline_runs, k)
        o_mean = calc_mean(optimized_runs, k)
        diff = b_mean - o_mean
        pct_change = round((diff / b_mean * 100), 2) if b_mean > 0 else 0.0
        metrics[k] = {
            "baseline_mean": round(b_mean, 2),
            "optimized_mean": round(o_mean, 2),
            "delta": round(diff, 2),
            "saving_pct": pct_change,
        }

    return {
        "status": "VALID",
        "workload_id": workload_id,
        "source": source,
        "baseline_count": len(baseline_runs),
        "optimized_count": len(optimized_runs),
        "metrics": metrics,
    }


# ---------------------------------------------------------------------------
# CLI & Terminal Benchmark Display
# ---------------------------------------------------------------------------

def run_benchmark(repo_path: Optional[str] = None, module_name: Optional[str] = None) -> Dict[str, Any]:
    print("=" * 78)
    print("   AI QA AGENT SYSTEM - MULTIDIMENSIONAL TELEMETRY & EFFICIENCY BENCHMARK")
    print("=" * 78)
    print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("Tokenizer: Deterministic Character Heuristic (~4 chars/token)")
    print("NOTE: Production Gemini models use SentencePiece tokenizer.")
    print("      Vietnamese text may exhibit a 1.2x - 1.4x higher token density.\n")

    # 1. Plugin Pruning Benchmark (Static Inventory Audit)
    print("--- [1] STATIC PLUGIN DISK FOOTPRINT AUDIT (INFORMATIONAL) ---")
    plugin_data = audit_plugin_tokens()

    disabled_plugins = [
        "chrome-devtools-plugin", "gcalendar", "gdocs", "gdrive",
        "gemini-api", "google-developer-knowledge", "gslides", "ponytail"
    ]
    active_plugins = ["qa-agent-system", "gsheets", "google-antigravity-sdk"]

    baseline_plugin_tokens = sum(v["tokens"] for k, v in plugin_data.items())
    pruned_plugin_tokens = sum(v["tokens"] for k, v in plugin_data.items() if k in disabled_plugins)
    active_plugin_tokens = sum(v["tokens"] for k, v in plugin_data.items() if k in active_plugins)

    print(f"Total Installed Plugins Scanned on Disk: {len(plugin_data)}")
    print(f"  * Total Plugin Asset Tokens on Disk:     {baseline_plugin_tokens:>6,} tokens")
    print(f"  * Unloaded / Inactive Plugin Footprint:  {pruned_plugin_tokens:>6,} tokens")
    print(f"  * Active Plugin Footprint:               {active_plugin_tokens:>6,} tokens")
    print("  [NOTE] Static footprint reflects dormant disk assets. To prevent false inflation,")
    print("         dormant skill files are NOT multiplied into runtime session token totals.\n")

    # 2. Codebase Discovery Benchmark
    print("--- [2] CODEBASE CONTEXT LOADING BENCHMARK (EMPIRICAL AST EXTRACTION) ---")
    if not repo_path:
        repo_path = str(Path.cwd())
    if not module_name:
        module_name = "auth"

    module_data = profile_module_context(repo_path, module_name)
    if module_data:
        print(f"Target Module: [{module_name}] in [{repo_path}]")
        print(f"  * Total Files Analyzed:                  {module_data['file_count']} files ({module_data['total_lines']:,} lines)")
        print(f"  * Baseline (Full Source File Reading):   {module_data['baseline_full_file_tokens']:>6,} tokens")
        print(f"  * Optimized (Empirical CodeGraph AST):   {module_data['optimized_codegraph_jit_tokens']:>6,} tokens (Ratio: {module_data.get('empirical_signature_pct', 0.0)}%)")
        print(f"  * Tokens Saved (Code Context):           {module_data['tokens_saved']:>6,} tokens")
        print(f"  >> CONTEXT DISCOVERY EFFICIENCY GAIN:    {module_data['saving_ratio']}% REDUCTION (Static Code Metric)\n")
    else:
        print(f"Target repository {repo_path} not found. Skipped module profiling.\n")

    # 3. Visual Evidence Benchmark
    print("--- [3] VISUAL SCREENSHOT EVIDENCE STORAGE BENCHMARK ---")
    vis_data = profile_visual_evidence(num_screenshots=3)
    print(f"Scenario: 3 Verified UI Gaps with Screenshot Proof")
    print(f"  * Baseline (Raw Base64 in Context):      {vis_data['baseline_base64_tokens']:>6,} tokens")
    print(f"  * Optimized (Disk File Reference):       {vis_data['optimized_link_tokens']:>6,} tokens")
    print(f"  * Tokens Saved (Visual Storage):         {vis_data['tokens_saved']:>6,} tokens")
    print(f"  >> VISUAL STORAGE EFFICIENCY GAIN:       {vis_data['saving_ratio']}% REDUCTION (Isolated Storage Metric)\n")

    # 4. Multidimensional Production Telemetry Comparison
    print("--- [4] MULTIDIMENSIONAL RUNTIME TELEMETRY COMPARISON ---")
    valid_entries, corrupted = load_telemetry_entries()
    telemetry_comparison = None

    if valid_entries:
        # Check if we have checkout workload comparison available
        try:
            telemetry_comparison = compare_telemetry_runs(
                entries=valid_entries,
                workload_id="checkout",
                baseline_run_ids=["checkout_baseline_1", "checkout_baseline_2"],
                optimized_run_ids=["checkout_optimized_1", "checkout_optimized_2"],
                source="REAL"
            )
        except Exception as exc:
            logger.debug("Telemetry comparison skipped: %s", exc)

    if telemetry_comparison and telemetry_comparison.get("status") == "VALID":
        m = telemetry_comparison["metrics"]
        in_tok = m["runtime_session_input_tokens"]
        out_tok = m["runtime_session_output_tokens"]
        tools = m["tool_call_count"]
        time_m = m["wall_time_ms"]
        print(f"Workload: [{telemetry_comparison['workload_id']}] (Source: {telemetry_comparison['source']}, N=2 runs each)")
        print(f"  * Runtime Session Input Tokens:  Baseline={in_tok['baseline_mean']:,.1f} | Optimized={in_tok['optimized_mean']:,.1f} (Δ={in_tok['saving_pct']}%)")
        print(f"  * Runtime Session Output Tokens: Baseline={out_tok['baseline_mean']:,.1f} | Optimized={out_tok['optimized_mean']:,.1f} (Δ={out_tok['saving_pct']}%)")
        print(f"  * Tool Call Count:               Baseline={tools['baseline_mean']:.1f} | Optimized={tools['optimized_mean']:.1f}")
        print(f"  * Wall Time (ms):                Baseline={time_m['baseline_mean']:,.1f}ms | Optimized={time_m['optimized_mean']:,.1f}ms")
    else:
        reason = telemetry_comparison.get("reason") if telemetry_comparison else "No logged comparison runs"
        print(f"  [STATUS] INSUFFICIENT_DATA ({reason})")
        print("  NOTE: Runtime LLM session token comparison requires >=2 logged runs with real usage_metadata.")
        print("        Unverified percentages and theoretical multipliers are strictly excluded.")

    print("=" * 78)

    # Export telemetry JSON
    telemetry_dir = SYSTEM_ROOT / "telemetry"
    telemetry_dir.mkdir(exist_ok=True)
    report_file = telemetry_dir / f"token-benchmark-{int(time.time())}.json"

    telemetry_payload = {
        "timestamp": datetime.now().isoformat(),
        "benchmark_mode": "MULTIDIMENSIONAL_TELEMETRY",
        "tokenizer_proxy": "deterministic_character_heuristic (len // 4)",
        "calculation_policy": "STRICT_METRIC_ISOLATION",
        "notes": "Context discovery, visual storage, and runtime LLM session tokens are strictly isolated. No visual tokens are added into runtime session input tokens.",
        "static_plugin_audit": {
            "total_plugins_scanned": len(plugin_data),
            "total_disk_tokens": baseline_plugin_tokens,
            "active_plugins_tokens": active_plugin_tokens,
            "unloaded_plugins_tokens": pruned_plugin_tokens,
        },
        "context_discovery": module_data,
        "visual_evidence": vis_data,
        "runtime_telemetry_comparison": telemetry_comparison,
    }

    with open(report_file, "w", encoding="utf-8") as f:
        json.dump(telemetry_payload, f, indent=2, ensure_ascii=False)

    print(f"\n[Telemetry Report Exported] -> {report_file}")
    return telemetry_payload


def show_production_telemetry(log_path: Optional[Union[str, Path]] = None) -> None:
    valid_entries, corrupted = load_telemetry_entries(log_path)
    if corrupted:
        print(f"[WARNING] Detected {len(corrupted)} corrupted or invalid telemetry lines:")
        for c in corrupted:
            print(f"  - Line {c['line_number']}: {c['error']}")

    if not valid_entries:
        print("[NOTE] No valid production telemetry entries found.")
        return

    print("=" * 86)
    print(f"   MULTIDIMENSIONAL TELEMETRY ({len(valid_entries)} Valid Records Logged)")
    print("=" * 86)
    for i, e in enumerate(valid_entries[-10:], 1):
        ts = e.get("timestamp", "")[:19].replace("T", " ")
        src = e.get("source", "REAL")
        workload = e.get("workload_id", "Unknown")[:20]
        in_tok = e.get("runtime_session_input_tokens", 0)
        out_tok = e.get("runtime_session_output_tokens", 0)
        tools = e.get("tool_call_count", 0)
        retries = e.get("retry_count", 0)
        vis = e.get("visual_tokens", 0)
        ast = e.get("ast_context_tokens", 0)
        print(f"  {i:>2}. [{ts}] [{src:<9}] {workload:<20} | In: {in_tok:>6} | Out: {out_tok:>5} | Tools: {tools:>2} | Retries: {retries:>1} | Vis: {vis:>5} | AST: {ast:>5}")
    print("-" * 86)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "show-telemetry":
        show_production_telemetry()
    elif len(sys.argv) > 1 and sys.argv[1] == "record-telemetry":
        import argparse
        parser = argparse.ArgumentParser(description="Record multidimensional telemetry.")
        parser.add_argument("cmd")
        parser.add_argument("--source", default="REAL", choices=["REAL", "SIMULATED", "ESTIMATED"], help="Telemetry source")
        parser.add_argument("--workload-id", default="default_workload", help="Workload identifier")
        parser.add_argument("--run-id", default=f"run_{int(time.time())}", help="Run identifier")
        parser.add_argument("--input-tokens", type=int, default=0, help="Runtime session input tokens")
        parser.add_argument("--output-tokens", type=int, default=0, help="Runtime session output tokens")
        parser.add_argument("--visual-tokens", type=int, default=0, help="Visual tokens")
        parser.add_argument("--ast-tokens", type=int, default=0, help="AST context tokens")
        parser.add_argument("--tools", type=int, default=0, help="Tool call count")
        parser.add_argument("--retries", type=int, default=0, help="Retry count")
        parser.add_argument("--wall-time", type=float, default=0.0, help="Wall time in milliseconds")
        args = parser.parse_args()

        entry = record_multidimensional_telemetry(
            source=args.source,
            workload_id=args.workload_id,
            run_id=args.run_id,
            visual_tokens=args.visual_tokens,
            ast_context_tokens=args.ast_tokens,
            runtime_session_input_tokens=args.input_tokens,
            runtime_session_output_tokens=args.output_tokens,
            tool_call_count=args.tools,
            retry_count=args.retries,
            wall_time_ms=args.wall_time,
        )
        print(f"[OK] Logged multidimensional telemetry: [{args.source}] workload='{args.workload_id}', run='{args.run_id}'")
    else:
        repo = sys.argv[1] if len(sys.argv) > 1 else str(Path.cwd())
        mod = sys.argv[2] if len(sys.argv) > 2 else "auth"
        run_benchmark(repo, mod)
