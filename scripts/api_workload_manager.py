#!/usr/bin/env python3
"""
scripts/api_workload_manager.py
Adaptive API Workload Threshold & Dispatch Controller.
Determines whether API investigation should skip, run sequentially by the primary agent,
delegate to the dedicated api-investigator subagent, or fallback sequentially on hosts without subagent support.
"""

import re
from typing import Dict, Any, List, Union, Optional

COMPLEX_TRIGGER_KEYWORDS = {
    "rbac", "multi_role", "multirole", "permission", "authorization",
    "concurrency", "idempotency", "race_condition", "race",
    "chained", "chained_endpoints", "multi_endpoint",
    "large_payload", "large_response", "context_pollution"
}


def _detect_early_triggers(gaps: List[Union[Dict[str, Any], str]]) -> List[str]:
    triggers: List[str] = []
    sorted_keywords = sorted(COMPLEX_TRIGGER_KEYWORDS)
    for g in gaps:
        if isinstance(g, dict):
            fields = [
                str(g.get("category", "")),
                str(g.get("title", "")),
                str(g.get("description", "")),
                str(g.get("issue", "")),
                " ".join(str(t) for t in g.get("tags", [])),
            ]
            raw_text = " ".join(fields)
        elif isinstance(g, str):
            raw_text = g
        else:
            continue

        lower_text = raw_text.lower()
        for kw in sorted_keywords:
            kw_pattern = r"[_\s-]+".join(re.escape(part) for part in kw.split("_"))
            if kw not in triggers and re.search(rf"(?<![a-z0-9]){kw_pattern}(?![a-z0-9])", lower_text):
                triggers.append(kw)
    return triggers


def determine_api_investigation_strategy(
    gaps: List[Union[Dict[str, Any], str]],
    host_supports_subagent: bool = True
) -> Dict[str, Any]:
    """
    Evaluates API workload and returns execution dispatch strategy:
    - 0 gaps -> SKIP
    - 1-2 independent gaps -> SEQUENTIAL_PRIMARY
    - 1-2 gaps with complex triggers (RBAC, concurrency, chained, large payload) ->
        DELEGATE_SUBAGENT if host_supports_subagent else SEQUENTIAL_FALLBACK
    - 3+ gaps ->
        DELEGATE_SUBAGENT if host_supports_subagent else SEQUENTIAL_FALLBACK
    """
    gap_count = len(gaps)

    if gap_count == 0:
        return {
            "action": "SKIP",
            "reason": "0 gaps: API investigation skipped.",
            "gap_count": 0,
            "delegated_agent": None,
            "early_triggers": []
        }

    triggers = _detect_early_triggers(gaps)

    if gap_count in (1, 2):
        if triggers:
            if host_supports_subagent:
                return {
                    "action": "DELEGATE_SUBAGENT",
                    "reason": f"Early subagent delegation triggered by complex conditions: {', '.join(triggers)}",
                    "gap_count": gap_count,
                    "delegated_agent": "api-investigator",
                    "early_triggers": triggers
                }
            else:
                return {
                    "action": "SEQUENTIAL_FALLBACK",
                    "reason": f"Complex conditions ({', '.join(triggers)}) but host lacks multi-agent; running sequential fallback.",
                    "gap_count": gap_count,
                    "delegated_agent": None,
                    "early_triggers": triggers
                }
        else:
            return {
                "action": "SEQUENTIAL_PRIMARY",
                "reason": f"{gap_count} independent API gap(s): primary agent executes sequentially with bounded summary to chat.",
                "gap_count": gap_count,
                "delegated_agent": None,
                "early_triggers": []
            }

    # 3+ gaps
    if host_supports_subagent:
        return {
            "action": "DELEGATE_SUBAGENT",
            "reason": f"{gap_count} API gaps (>= 3 threshold): delegating to api-investigator subagent.",
            "gap_count": gap_count,
            "delegated_agent": "api-investigator",
            "early_triggers": triggers
        }
    else:
        return {
            "action": "SEQUENTIAL_FALLBACK",
            "reason": f"{gap_count} API gaps but host lacks multi-agent; running sequential fallback without tool-call fabrication.",
            "gap_count": gap_count,
            "delegated_agent": None,
            "early_triggers": triggers
        }


def format_api_chat_summary(
    status_code: int,
    endpoint: str,
    latency_ms: float,
    artifact_path: str
) -> str:
    """Formats bounded API investigation output for chat (no full JSON dump)."""
    redacted_url = re.sub(
        r'([?&](?:token|key|secret|auth|session|password|access_token|refresh_token|code|api_key|apikey)=)[^&#\s]+',
        r'\1***REDACTED***',
        endpoint,
        flags=re.IGNORECASE,
    )
    redacted_url = re.sub(r'(https?://)[^:@/\s]+:[^@/\s]+@', r'\1***REDACTED***@', redacted_url, flags=re.IGNORECASE)
    redacted_url = re.sub(r'(\bBearer\s+)[A-Za-z0-9\-._~+/]+=*', r'\1***REDACTED***', redacted_url, flags=re.IGNORECASE)
    return f"Status: {status_code} | Endpoint: {redacted_url} | Latency: {latency_ms:.1f}ms | Evidence: {artifact_path}"
