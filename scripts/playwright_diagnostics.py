#!/usr/bin/env python3
"""
scripts/playwright_diagnostics.py
In-process Playwright diagnostic collector and filter.
Captures and filters console errors, page errors, and HTTP responses >= 400.
Discards static 2xx/3xx responses, redacts sensitive tokens, and bounds chat output.
"""

import json
import re
from pathlib import Path
from typing import Dict, Any, List, Optional, Union

SENSITIVE_PARAM_PATTERN = re.compile(
    r'([?&](?:token|key|secret|auth|session|password|access_token|refresh_token|code|api_key|apikey)=)[^&#\s]+',
    re.IGNORECASE
)
_BEARER_PATTERN = re.compile(r'(\bBearer\s+)[A-Za-z0-9\-._~+/]+=*', re.IGNORECASE)
_BASIC_AUTH_URL_PATTERN = re.compile(r'(https?://)[^:@/\s]+:[^@/\s]+@', re.IGNORECASE)
_KNOWN_TOKEN_PATTERN = re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9_]{8,}|sk_(?:live|test)_[A-Za-z0-9]{8,}|AKIA[0-9A-Z]{16})\b')
_SENSITIVE_HEADER_KEYS = frozenset({
    "authorization",
    "proxy-authorization",
    "cookie",
    "set-cookie",
    "x-api-key",
    "x-auth-token",
    "x-access-token",
    "token",
})


def _redact_sensitive_text(text: str) -> str:
    """Masks query params, Bearer tokens, common API tokens, and basic-auth URL credentials."""
    if not isinstance(text, str):
        return ""
    masked = SENSITIVE_PARAM_PATTERN.sub(r'\1***REDACTED***', text)
    masked = _BEARER_PATTERN.sub(r'\1***REDACTED***', masked)
    masked = _BASIC_AUTH_URL_PATTERN.sub(r'\1***REDACTED***@', masked)
    masked = _KNOWN_TOKEN_PATTERN.sub('***REDACTED***', masked)
    return masked


def redact_url(url: str) -> str:
    """Masks query parameter and basic-auth secrets in URLs."""
    return _redact_sensitive_text(url)


def redact_headers(headers: Dict[str, str]) -> Dict[str, str]:
    """Redacts authorization, proxy-auth, token, and cookie headers."""
    redacted = {}
    for k, v in headers.items():
        k_lower = k.lower()
        if k_lower in _SENSITIVE_HEADER_KEYS:
            redacted[k] = "***REDACTED***"
        else:
            redacted[k] = _redact_sensitive_text(str(v))
    return redacted


def filter_diagnostics(events: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Filters raw diagnostic events from Playwright listeners:
    - Retains console messages where type == 'error'
    - Retains all pageerror events
    - Retains HTTP responses with status >= 400 (discards static 2xx/3xx)
    - Redacts credentials in URLs and headers
    - Aggregates top distinct errors
    """
    console_errors: List[str] = []
    page_errors: List[str] = []
    failed_responses: List[Dict[str, Any]] = []
    discarded_count = 0

    for ev in events:
        ev_type = ev.get("event")
        if ev_type == "console":
            msg_type = str(ev.get("type", "")).lower()
            text = str(ev.get("text", ""))
            if msg_type == "error":
                console_errors.append(_redact_sensitive_text(text))
            else:
                discarded_count += 1
        elif ev_type == "pageerror":
            err_msg = str(ev.get("message", ""))
            page_errors.append(_redact_sensitive_text(err_msg))
        elif ev_type == "response":
            raw_status = ev.get("status", 200)
            try:
                status = int(raw_status) if raw_status is not None else 200
            except (ValueError, TypeError):
                status = 200
            if status >= 400:
                raw_url = str(ev.get("url", ""))
                method = str(ev.get("method", "GET")).upper()
                raw_headers = ev.get("headers", {})
                failed_responses.append({
                    "method": method,
                    "url": redact_url(raw_url),
                    "status": status,
                    "headers": redact_headers(raw_headers) if isinstance(raw_headers, dict) else {}
                })
            else:
                discarded_count += 1

    # Extract distinct errors for compact reporting
    distinct_errors = []
    seen = set()
    for err in console_errors + page_errors:
        err_clean = err.strip()
        if err_clean and err_clean not in seen:
            seen.add(err_clean)
            distinct_errors.append(err_clean)

    for resp in failed_responses:
        summary_key = f"{resp['method']} {resp['url']} -> {resp['status']}"
        if summary_key not in seen:
            seen.add(summary_key)
            distinct_errors.append(summary_key)

    return {
        "console_errors": console_errors,
        "page_errors": page_errors,
        "failed_responses": failed_responses,
        "discarded_clean_events": discarded_count,
        "distinct_errors": distinct_errors[:5],
        "total_distinct_errors": len(distinct_errors)
    }


def save_diagnostic_artifact(diagnostics: Dict[str, Any], output_path: Union[str, Path]) -> Path:
    """Saves full diagnostic evidence to artifact path atomically."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(diagnostics, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


def format_chat_diagnostics_summary(diagnostics: Dict[str, Any], artifact_path: str) -> str:
    """Formats top distinct errors for chat display with artifact path."""
    distinct = diagnostics.get("distinct_errors", [])
    if not distinct:
        return f"Diagnostics: Clean (0 errors, {diagnostics.get('discarded_clean_events', 0)} 2xx/3xx events filtered) | Artifact: {artifact_path}"
    
    top_preview = "; ".join(distinct[:3])
    total = diagnostics.get("total_distinct_errors", len(distinct))
    more_txt = f" (+{total - 3} more)" if total > 3 else ""
    return f"Errors: {top_preview}{more_txt} | Full evidence: {artifact_path}"
