#!/usr/bin/env python3
"""
scripts/state_manager.py
State management utility for the QA Agent System.
Provides deterministic workflow state transitions, checkpoint persistence,
and resumability without storing secrets or credentials.
"""

import sys
import os
import re
import json
import time
import hashlib
import shutil
import logging
import ipaddress
from urllib.parse import urlparse
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, Optional, List, Tuple, Union, Set

try:
    from scripts.workspace_config import resolve_qa_root
except ImportError:
    from workspace_config import resolve_qa_root

logger = logging.getLogger(__name__)

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError) as exc:
        logger.debug("Unable to reconfigure stdout encoding: %s", exc)

VALID_STATES = [
    "INITIALIZED",
    "CONTEXT_DISCOVERY",
    "DISCOVERY_INCOMPLETE",
    "GAP_ANALYSIS",
    "WAITING_FOR_REQUIREMENT_CLARIFICATION",
    "RUNTIME_INVESTIGATION",
    "API_INVESTIGATION",
    "TESTCASE_GENERATION",
    "TESTCASE_REVIEW",
    "WAITING_FOR_APPROVED_TESTCASES",
    "AUTOMATION_IMPLEMENTATION",
    "AUTOMATION_EXECUTION",
    "COMPLETED",
    "BLOCKED"
]

HUMAN_CHECKPOINT_STATES = {
    "WAITING_FOR_REQUIREMENT_CLARIFICATION",
    "WAITING_FOR_APPROVED_TESTCASES"
}

ALLOWED_TRANSITIONS = {
    "INITIALIZED": ["CONTEXT_DISCOVERY", "DISCOVERY_INCOMPLETE", "GAP_ANALYSIS", "WAITING_FOR_REQUIREMENT_CLARIFICATION", "RUNTIME_INVESTIGATION", "API_INVESTIGATION", "BLOCKED"],
    "CONTEXT_DISCOVERY": ["GAP_ANALYSIS", "DISCOVERY_INCOMPLETE", "BLOCKED"],
    "DISCOVERY_INCOMPLETE": ["CONTEXT_DISCOVERY", "GAP_ANALYSIS", "BLOCKED"],
    "GAP_ANALYSIS": ["WAITING_FOR_REQUIREMENT_CLARIFICATION", "RUNTIME_INVESTIGATION", "API_INVESTIGATION", "BLOCKED"],
    "WAITING_FOR_REQUIREMENT_CLARIFICATION": ["CONTEXT_DISCOVERY", "GAP_ANALYSIS", "RUNTIME_INVESTIGATION", "API_INVESTIGATION", "TESTCASE_GENERATION", "TESTCASE_REVIEW", "BLOCKED"],
    "RUNTIME_INVESTIGATION": ["TESTCASE_GENERATION", "API_INVESTIGATION", "GAP_ANALYSIS", "WAITING_FOR_REQUIREMENT_CLARIFICATION", "COMPLETED", "BLOCKED"],
    "API_INVESTIGATION": ["TESTCASE_GENERATION", "RUNTIME_INVESTIGATION", "GAP_ANALYSIS", "WAITING_FOR_REQUIREMENT_CLARIFICATION", "COMPLETED", "BLOCKED"],
    "TESTCASE_GENERATION": ["TESTCASE_REVIEW", "WAITING_FOR_APPROVED_TESTCASES", "GAP_ANALYSIS", "BLOCKED"],
    "TESTCASE_REVIEW": ["WAITING_FOR_APPROVED_TESTCASES", "TESTCASE_GENERATION", "BLOCKED"],
    "WAITING_FOR_APPROVED_TESTCASES": ["AUTOMATION_IMPLEMENTATION", "TESTCASE_GENERATION", "TESTCASE_REVIEW", "COMPLETED", "BLOCKED"],
    "AUTOMATION_IMPLEMENTATION": ["AUTOMATION_EXECUTION", "COMPLETED", "BLOCKED"],
    "AUTOMATION_EXECUTION": ["COMPLETED", "AUTOMATION_IMPLEMENTATION", "GAP_ANALYSIS", "TESTCASE_GENERATION", "BLOCKED"],
    "COMPLETED": ["INITIALIZED", "CONTEXT_DISCOVERY", "AUTOMATION_EXECUTION", "BLOCKED"],
    "BLOCKED": VALID_STATES
}

STATE_TO_SKILL_MAP: Dict[str, Dict[str, str]] = {
    "INITIALIZED": {
        "skill": "codegraph-context-discovery",
        "action": "discover codebase context and call tree",
    },
    "CONTEXT_DISCOVERY": {
        "skill": "codegraph-context-discovery",
        "action": "complete context discovery and generate module-context.md",
    },
    "DISCOVERY_INCOMPLETE": {
        "skill": "codegraph-context-discovery",
        "action": "resolve traversal ceilings and retry discovery",
    },
    "GAP_ANALYSIS": {
        "skill": "requirement-gap-analysis",
        "action": "analyze requirement gaps and compile catalogue",
    },
    "WAITING_FOR_REQUIREMENT_CLARIFICATION": {
        "skill": "requirement-gap-analysis",
        "action": "resolve ambiguous requirements with user",
    },
    "RUNTIME_INVESTIGATION": {
        "skill": "playwright-investigation",
        "action": "verify pending runtime gaps",
    },
    "API_INVESTIGATION": {
        "skill": "api-investigation",
        "action": "verify direct API contracts",
    },
    "TESTCASE_GENERATION": {
        "skill": "testcase-design",
        "action": "design risk-based test cases",
    },
    "TESTCASE_REVIEW": {
        "skill": "testcase-design",
        "action": "audit test cases and export Excel workbook",
    },
    "WAITING_FOR_APPROVED_TESTCASES": {
        "skill": "automation-implementation",
        "action": "await human approval on testcase workbook",
    },
    "AUTOMATION_IMPLEMENTATION": {
        "skill": "automation-implementation",
        "action": "implement Page Object Model test scripts",
    },
    "AUTOMATION_EXECUTION": {
        "skill": "test-execution-debugging",
        "action": "execute automated test suite and debug",
    },
    "COMPLETED": {
        "skill": "workflow-orchestrator",
        "action": "review execution and extract lessons learned",
    },
    "BLOCKED": {
        "skill": "workflow-orchestrator",
        "action": "resolve blocker or reset workflow",
    },
}

LOCAL_HOSTNAMES = {"localhost", "127.0.0.1", "0.0.0.0", "::1"}
TEST_EXACT_LABELS = {"test", "dev", "sandbox", "sit", "qa"}
STAGING_EXACT_LABELS = {"staging", "stg", "uat"}

def _is_loopback(hostname: str) -> bool:
    h = hostname.strip().lower()
    if h in LOCAL_HOSTNAMES or h.endswith(".localhost"):
        return True
    try:
        ip = ipaddress.ip_address(h.strip("[]"))
        return ip.is_loopback or ip.is_unspecified
    except ValueError:
        return False

SENSITIVE_PROD_LABELS = {
    "dev-vault", "dev-sec", "dev-ops", "dev-db", "dev-auth", 
    "dev-prod", "dev-admin", "test-bank", "test-payment", "test-live"
}

def classify_environment(base_url: Optional[str], allowlist: Optional[Union[List[str], Set[str]]] = None) -> Dict[str, Any]:
    """Classifies target URL into local, test, staging, or production tiers based strictly on parsed hostname."""
    if not base_url or not isinstance(base_url, str):
        return {"tier": "unknown", "base_url": "", "allowlist_verified": False}
    
    raw = base_url.strip()
    if not raw:
        return {"tier": "unknown", "base_url": "", "allowlist_verified": False}
    
    try:
        parsed = urlparse(raw)
    except Exception:
        return {"tier": "unknown", "base_url": base_url, "allowlist_verified": False}
    
    # Scheme validation: Only http and https URLs are accepted for web test environments
    if parsed.scheme.lower() not in ("http", "https"):
        return {"tier": "unknown", "base_url": base_url, "allowlist_verified": False}
    
    hostname = parsed.hostname
    if not hostname:
        return {"tier": "unknown", "base_url": base_url, "allowlist_verified": False}
    
    host_lower = hostname.lower()
    
    # Check explicit allowlist first if supplied
    normalized_allowlist = {h.lower().strip() for h in allowlist} if allowlist else set()
    is_explicitly_allowlisted = host_lower in normalized_allowlist
    
    # 1. Local Tier (strict loopback or .local / .localhost)
    if _is_loopback(host_lower) or host_lower.endswith(".local") or host_lower.endswith(".localhost"):
        return {"tier": "local", "base_url": base_url, "allowlist_verified": True}
    
    labels = [lbl for lbl in host_lower.split(".") if lbl]

    # Sensitive infrastructure label guard: Never automatically mark as verified test tier without explicit allowlist
    if any(lbl in SENSITIVE_PROD_LABELS for lbl in labels) and not is_explicitly_allowlisted:
        return {"tier": "production", "base_url": base_url, "allowlist_verified": False}
    
    # 2. Test Tier (exact hostname labels or .test domain)
    if (
        is_explicitly_allowlisted
        or host_lower.endswith(".test")
        or any(lbl in TEST_EXACT_LABELS for lbl in labels)
    ):
        return {"tier": "test", "base_url": base_url, "allowlist_verified": True}
    
    # 3. Staging Tier (exact hostname labels)
    if (
        any(lbl in STAGING_EXACT_LABELS for lbl in labels)
        or any(lbl.startswith("staging-") or lbl.endswith("-staging") for lbl in labels)
    ):
        return {"tier": "staging", "base_url": base_url, "allowlist_verified": True}
    
    # 4. Otherwise treat as production or unverified target (Fail-Safe)
    return {"tier": "production", "base_url": base_url, "allowlist_verified": False}

PROTECTED_CONTROL_FIELDS = {
    "current_state",
    "approval",
    "approval_token",
    "quality_gates",
    "environment",
    "environment.tier",
    "environment.allowlist_verified",
    "history",
    "completed_steps",
    "test_runs",
    "gaps",
    "guards",
    "pending_approval",
    "execution_mode",
}

FORBIDDEN_SECRET_KEYS = {
    "password", "passwd", "secret", "token", "credentials", "auth_key", 
    "api_key", "access_key", "private_key", "jwt", "bearer", "passphrase",
    "otp", "totp", "pin", "authorization", "session_id", "conn_str"
}

SENSITIVE_KEY_SUBSTRINGS = (
    "password", "passwd", "secret", "token", "credentials", "auth_key",
    "api_key", "access_key", "private_key", "jwt", "bearer", "passphrase",
    "otp", "totp", "pin", "authorization", "session_id", "conn_str",
    "cookie", "session"
)

# Short tokens that must match whole underscore-delimited segments (prevents 'shipping'/'mapping' false positives)
_WHOLE_TOKEN_SECRET_KEYS = {"pin", "otp", "totp", "jwt"}


def _matches_sensitive_key(k_norm: str, candidates: Any) -> bool:
    tokens = set(re.split(r"[^a-z0-9]+", k_norm))
    for item in candidates:
        if item in _WHOLE_TOKEN_SECRET_KEYS:
            if item in tokens:
                return True
        elif item in k_norm:
            return True
    return False

URI_CREDENTIAL_PATTERN = re.compile(r'([a-zA-Z0-9+.-]+://[^:\s@]+:)([^@\s]+)(@)')
SENSITIVE_QUERY_PARAMS = re.compile(
    r'([?&](?:token|code|key|api_key|secret|password|auth|access_token|session)=)[^&#\s]+',
    re.IGNORECASE
)
BEARER_TOKEN_PATTERN = re.compile(r'(?i)\bBearer\s+[A-Za-z0-9_\-\.=]+')
GENERIC_SECRET_PATTERNS = [
    re.compile(r'ghp_[A-Za-z0-9_]{16,}'),
    re.compile(r'AKIA[0-9A-Z]{16}'),
    re.compile(r'xox[baprs]-[A-Za-z0-9_-]{10,}'),
]

def redact_string(val: str) -> str:
    if not isinstance(val, str):
        return val
    if "://" in val and "@" in val:
        val = URI_CREDENTIAL_PATTERN.sub(r'\1***REDACTED***\3', val)
    val = SENSITIVE_QUERY_PARAMS.sub(r'\1***REDACTED***', val)
    val = BEARER_TOKEN_PATTERN.sub('Bearer ***REDACTED***', val)
    for pat in GENERIC_SECRET_PATTERNS:
        val = pat.sub('***REDACTED***', val)
    return val

def redact_sensitive_data(data: Any, key_name: Optional[str] = None) -> Any:
    """
    Recursively scans and redacts sensitive credentials, tokens, passwords,
    and secret keys from arbitrary data structures (dict, list, str, etc.).
    Preserves structural integrity so load state will never crash.
    """
    if isinstance(data, dict):
        redacted_dict = {}
        for k, v in data.items():
            k_norm = str(k).lower().replace("-", "_")
            if _matches_sensitive_key(k_norm, SENSITIVE_KEY_SUBSTRINGS):
                if "hash" in k_norm:
                    redacted_dict[k] = v
                elif isinstance(v, str) and ("bearer" in v.lower() or "://" in v):
                    redacted_dict[k] = redact_string(v)
                else:
                    redacted_dict[k] = "***REDACTED***"
            else:
                redacted_dict[k] = redact_sensitive_data(v, key_name=str(k))
        return redacted_dict
    elif isinstance(data, list):
        return [redact_sensitive_data(x, key_name=key_name) for x in data]
    elif isinstance(data, str):
        return redact_string(data)
    return data

def redact_credentials_in_string(val: str) -> str:
    """
    Scans a string value for URI credentials (e.g. postgres://user:password@host)
    and redacts the password portion to prevent secret leakage into state.
    """
    return redact_string(val)

def sanitize_metadata(data: Any, raise_on_secret: bool = True) -> Any:
    """
    Recursively inspects metadata dictionaries, lists, and strings.
    - Normalizes hyphens to underscores to catch keys like 'x-api-key', 'auth-token'.
    - Raises ValueError if sensitive credential keys are found and raise_on_secret is True.
    - Redacts embedded credentials inside URI string values.
    """
    if isinstance(data, dict):
        sanitized = {}
        for k, v in data.items():
            k_norm = str(k).lower().replace("-", "_")
            if _matches_sensitive_key(k_norm, FORBIDDEN_SECRET_KEYS):
                if raise_on_secret:
                    raise ValueError(f"Security Alert: Attempted to persist sensitive credential key '{k}' into state.")
                else:
                    sanitized[k] = "***REDACTED***"
                    continue
            sanitized[k] = sanitize_metadata(v, raise_on_secret=raise_on_secret)
        return sanitized
    elif isinstance(data, list):
        return [sanitize_metadata(x, raise_on_secret=raise_on_secret) for x in data]
    elif isinstance(data, str):
        return redact_string(data)
    return data

def validate_human_approval(state: Dict[str, Any], workspace_root: Path) -> Tuple[bool, str]:
    """
    Unified Human Approval Gate 2 validator.
    Validates that:
    1. Approved Excel workbook exists on disk and is a valid .xlsx file.
    2. State contains an 'approval' dictionary.
    3. approval.approved is strictly True.
    4. approval.approved_by is strictly 'human' (agents cannot self-approve).
    5. approval.artifact_hash matches the real SHA-256 hash of the workbook on disk.
    """
    if not isinstance(state, dict):
        return (False, "Human Gate 2 Violation: Invalid state object.")
    
    artifacts = state.get("artifacts", {})
    wb_val = artifacts.get("approved_excel") or artifacts.get("excel_testcases")
    if not wb_val:
        return (False, "Human Gate 2 Violation: No approved Excel workbook path registered in state artifacts.")
    
    wb_path = Path(wb_val)
    if not wb_path.is_absolute():
        wb_path = workspace_root / wb_path
        
    if not wb_path.exists() or not wb_path.is_file():
        return (False, f"Human Gate 2 Violation: Approved workbook file not found on disk: {wb_path}")
        
    if wb_path.suffix.lower() != ".xlsx":
        return (False, f"Human Gate 2 Violation: Approved workbook must be a .xlsx file: {wb_path}")
        
    hasher = hashlib.sha256()
    try:
        with open(wb_path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                hasher.update(chunk)
        actual_hash = hasher.hexdigest()
    except OSError as exc:
        return (False, f"Human Gate 2 Violation: Unable to read workbook file {wb_path}: {exc}")

    approval = state.get("approval")
    if not isinstance(approval, dict):
        return (False, "Human Gate 2 Violation: Missing or invalid 'approval' object in state.")
        
    if approval.get("approved") is not True:
        return (False, "Human Gate 2 Violation: Approval status is not True (approval rejected or pending).")
        
    approved_by = str(approval.get("approved_by", "")).strip().lower()
    if approved_by != "human":
        return (False, f"Human Gate 2 Violation: Approval must be granted by 'human', got '{approved_by}'. Agents cannot self-approve Gate 2.")
        
    recorded_hash = str(approval.get("artifact_hash", "")).strip().lower()
    if not recorded_hash:
        return (False, "Human Gate 2 Violation: Approval missing required 'artifact_hash'.")
        
    if recorded_hash != actual_hash:
        return (False, f"Human Gate 2 Violation: Workbook hash mismatch! Approved hash '{recorded_hash}' != disk hash '{actual_hash}'. File was modified or tampered after approval.")
        
    return (True, "Human Gate 2 Validated successfully.")

STATE_FILE_NAME = ".qa-state.json"

class ConcurrentStateUpdateError(RuntimeError):
    """Raised when a caller tries to overwrite a newer state revision."""


class StateFileLock:
    """
    Cross-platform inter-process lock based on exclusive lock-file creation
    with automatic stale lock detection and deadlock recovery (TTL + PID validation).
    """

    def __init__(self, lock_path: Path, timeout: float = 10.0, poll_interval: float = 0.05, stale_ttl: float = 60.0):
        self.lock_path = Path(lock_path)
        self.timeout = timeout
        self.poll_interval = poll_interval
        self.stale_ttl = stale_ttl
        self._fd = None

    @staticmethod
    def _is_pid_running(pid: int) -> bool:
        if pid <= 0:
            return False
        try:
            if sys.platform == "win32":
                import ctypes
                PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
                handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
                if handle:
                    ctypes.windll.kernel32.CloseHandle(handle)
                    return True
                err = ctypes.windll.kernel32.GetLastError()
                return err == 5  # ERROR_ACCESS_DENIED means process exists
            else:
                os.kill(pid, 0)
                return True
        except Exception:
            return False

    def _is_stale(self) -> bool:
        try:
            if not self.lock_path.exists():
                return False
            # Check TTL
            mtime = self.lock_path.stat().st_mtime
            if (time.time() - mtime) > self.stale_ttl:
                return True
            # Check dead PID
            content = self.lock_path.read_text(encoding="ascii", errors="ignore").strip()
            if content.isdigit():
                pid = int(content)
                if not self._is_pid_running(pid):
                    return True
        except (FileNotFoundError, PermissionError, OSError) as exc:
            logger.debug("StateLock check stale lock error: %s", exc)
        return False

    def __enter__(self):
        deadline = time.monotonic() + self.timeout
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        while True:
            try:
                self._fd = os.open(str(self.lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(self._fd, f"{os.getpid()}\n".encode("ascii"))
                return self
            except FileExistsError:
                if self._is_stale():
                    try:
                        self.lock_path.unlink()
                        continue
                    except (FileNotFoundError, PermissionError, OSError) as exc:
                        logger.debug("StateLock unlink stale lock error: %s", exc)
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"Timed out waiting for state lock: {self.lock_path}")
                getattr(time, "sleep")(self.poll_interval)

    def __exit__(self, exc_type, exc_value, traceback):
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError as exc:
                logger.debug("StateLock close fd error: %s", exc)
            self._fd = None
        try:
            self.lock_path.unlink()
        except FileNotFoundError as exc:
            logger.debug("StateLock exit unlink error: %s", exc)

def _resolve_state_file(workspace_root: Path, module_name: Optional[str] = None) -> Path:
    if module_name:
        slug = re.sub(r'[^a-zA-Z0-9_-]', '_', module_name.strip().lower())
        return workspace_root / f".qa-state-{slug}.json"
    
    # Smart auto-detection: if default .qa-state.json does not exist,
    # but there is exactly 1 .qa-state-*.json file, auto-select it.
    default_file = workspace_root / STATE_FILE_NAME
    if not default_file.exists():
        custom_files = [p for p in workspace_root.glob(".qa-state-*.json") if not p.name.endswith(".bak") and not p.name.endswith(".tmp")]
        if len(custom_files) == 1:
            return custom_files[0]
            
    return default_file

def _detect_env_base_url(workspace_root: Path) -> Optional[str]:
    """Read non-secret STAGING_URL or BASE_URL from .env.local / .env without touching credentials."""
    for env_name in (".env.local", ".env"):
        env_path = workspace_root / env_name
        if not env_path.is_file():
            continue
        try:
            lines = env_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError as exc:
            logger.debug("Unable to read %s for base URL auto-detection: %s", env_path, exc)
            continue
        found: Dict[str, str] = {}
        for raw in lines:
            stripped = raw.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, _, val = stripped.partition("=")
            key_clean = key.strip().upper()
            if key_clean not in ("STAGING_URL", "BASE_URL"):
                continue
            val_clean = val.strip().strip('"').strip("'")
            if val_clean and not val_clean.startswith("<"):
                found[key_clean] = val_clean
        if found.get("STAGING_URL"):
            return found["STAGING_URL"]
        if found.get("BASE_URL"):
            return found["BASE_URL"]
    return None


def _dedup_list(items: List[Any]) -> List[Any]:
    """
    Deduplicates a list while preserving original input order.
    Uses canonical JSON serialization with sort_keys=True as comparison key,
    safely handling primitives, lists, and unhashable dictionaries.
    """
    seen = set()
    result = []
    for item in items:
        try:
            key = json.dumps(item, sort_keys=True, ensure_ascii=False)
        except (TypeError, ValueError):
            key = str(item)
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result

class WorkflowStateManager:
    def __init__(self, workspace_root: Optional[str] = None, module_name: Optional[str] = None):
        if workspace_root is not None:
            self.workspace_root = Path(workspace_root).resolve()
        else:
            self.workspace_root = resolve_qa_root(None, Path.cwd())
        self.module_name = module_name
        self.state_file = _resolve_state_file(self.workspace_root, module_name)

    @property
    def lock_file(self) -> Path:
        return self.state_file.with_name(f"{self.state_file.name}.lock")

    def _now(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    def _compute_hash(self, file_path: Path) -> Optional[str]:
        if not file_path.exists() or not file_path.is_file():
            return None
        hasher = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                hasher.update(chunk)
        return hasher.hexdigest()

    def exists(self) -> bool:
        return self.state_file.exists()

    def load(self) -> Dict[str, Any]:
        if not self.exists():
            return {}
        try:
            with open(self.state_file, "r", encoding="utf-8") as f:
                content = f.read().strip()
                if not content:
                    return {}
                return json.loads(content)
        except (json.JSONDecodeError, UnicodeDecodeError, OSError) as ex:
            # Self-healing: attempt to restore from atomic backup snapshot if present
            bak_file = self.state_file.with_name(f"{self.state_file.name}.bak")
            if bak_file.exists():
                try:
                    with open(bak_file, "r", encoding="utf-8") as bf:
                        return json.load(bf)
                except (OSError, json.JSONDecodeError) as backup_exc:
                    logger.error("State and backup are both unreadable (%s): %s", bak_file, backup_exc)
            return {"current_state": "BLOCKED", "error": f"Corrupted state file: {str(ex)}"}

    def save(self, data: Dict[str, Any]) -> None:
        with StateFileLock(self.lock_file):
            disk_version = 0
            if self.state_file.exists():
                try:
                    with open(self.state_file, "r", encoding="utf-8") as current_file:
                        disk_version = int(json.load(current_file).get("_version", 0))
                except (OSError, ValueError, TypeError, json.JSONDecodeError):
                    disk_version = 0
            expected_version = int(data.get("_version", 0))
            if self.state_file.exists() and expected_version != disk_version:
                raise ConcurrentStateUpdateError(
                    f"State changed on disk (expected version {expected_version}, found {disk_version}); reload and retry."
                )
            data["_version"] = disk_version + 1
            data["updated_at"] = self._now()
            clean_data = redact_sensitive_data(data)
            # Atomic file write with true previous-state backup snapshot
            tmp_file = self.state_file.with_name(f"{self.state_file.name}.{os.getpid()}.tmp")
            bak_file = self.state_file.with_name(f"{self.state_file.name}.bak")
            try:
                with open(tmp_file, "w", encoding="utf-8") as f:
                    json.dump(clean_data, f, indent=2, ensure_ascii=False)
                if self.state_file.exists():
                    try:
                        shutil.copy2(self.state_file, bak_file)
                    except OSError as exc:
                        logger.warning("Unable to create state backup %s: %s", bak_file, exc)
                for attempt in range(5):
                    try:
                        os.replace(tmp_file, self.state_file)
                        break
                    except PermissionError:
                        if attempt == 4:
                            raise
                        getattr(time, "sleep")(0.02)
            except Exception:
                tmp_file.unlink(missing_ok=True)
                raise

    def init_state(
        self, 
        module_name: str, 
        repo_info: Dict[str, Any], 
        docs: Optional[List[str]] = None,
        execution_mode: str = "standard",
        base_url: Optional[str] = None,
        allowlist: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        if module_name:
            self.module_name = module_name
            self.state_file = _resolve_state_file(self.workspace_root, module_name)
        doc_hashes = {}
        if docs:
            for d in docs:
                p = Path(d)
                if not p.is_absolute():
                    p = self.workspace_root / p
                h = self._compute_hash(p)
                if h:
                    doc_hashes[str(p)] = h

        detected_url = _detect_env_base_url(self.workspace_root)
        target_url = base_url or repo_info.get("base_url") or repo_info.get("staging_url") or detected_url
        if target_url and not repo_info.get("base_url"):
            repo_info = {**repo_info, "base_url": target_url}
        env_info = classify_environment(target_url, allowlist=allowlist)

        state = {
            "version": "1.0.0",
            "module_name": module_name,
            "execution_mode": execution_mode if execution_mode in ["quick", "standard", "critical"] else "standard",
            "environment": env_info,
            "guards": [],
            "current_state": "INITIALIZED",
            "repo_info": sanitize_metadata(repo_info),
            "created_at": self._now(),
            "updated_at": self._now(),
            "completed_steps": [],
            "pending_approval": None,
            "artifacts": {
                "module_context": None,
                "gap_analysis": None,
                "bug_report": None,
                "network_diagnostics": None,
                "quick_audit_report": None,
                "investigation_report": None,
                "excel_testcases": None,
                "approved_excel": None,
                "automation_summary": None
            },
            "document_hashes": doc_hashes,
            "testcase_ids": [],
            "clarification_issues": [],
            "history": [
                {
                    "state": "INITIALIZED",
                    "timestamp": self._now(),
                    "note": f"Workflow initialized for module '{module_name}' (mode: {execution_mode})"
                }
            ]
        }
        if self.state_file.exists():
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    state["_version"] = int(json.load(f).get("_version", 0))
            except Exception:
                state["_version"] = 0
        self.save(state)
        return state

    def register_guard(self, guard_id: str, title: str, spec_path: str = "", evidence: str = "") -> Dict[str, Any]:
        """Registers a verified security guard with spec_path or evidence proof."""
        state = self.load()
        if not state:
            raise RuntimeError(f"Cannot register guard: {STATE_FILE_NAME} does not exist.")
        guards = state.setdefault("guards", [])
        existing = [g for g in guards if g.get("id") == guard_id]
        if not existing:
            entry: Dict[str, Any] = {
                "id": guard_id,
                "title": title,
                "spec_path": spec_path,
                "verified_at": self._now(),
            }
            if evidence:
                entry["evidence"] = evidence
            guards.append(entry)
        self.save(state)
        return state

    def record_human_approval(
        self,
        approved: bool = True,
        approved_by: str = "human",
        workbook_path: Optional[str] = None,
        note: str = ""
    ) -> Dict[str, Any]:
        """
        Registers human approval decision for Human Gate 2.
        Binds approval to the specific workbook file via SHA-256 integrity hash.
        """
        state = self.load()
        if not state:
            raise RuntimeError(f"Cannot record approval: {STATE_FILE_NAME} does not exist.")
        
        target_wb = workbook_path
        if not target_wb:
            artifacts = state.get("artifacts", {})
            target_wb = artifacts.get("approved_excel") or artifacts.get("excel_testcases")
            
        if not target_wb:
            raise ValueError("Human Gate 2: No workbook specified or found in state artifacts.")
            
        wb_p = Path(target_wb)
        if not wb_p.is_absolute():
            wb_p = self.workspace_root / wb_p
            
        if not wb_p.exists() or not wb_p.is_file():
            raise FileNotFoundError(f"Human Gate 2: Workbook file not found on disk: {wb_p}")
            
        h = self._compute_hash(wb_p)
        state["approval"] = {
            "approved": bool(approved),
            "approved_at": self._now(),
            "approved_by": approved_by,
            "artifact_hash": h
        }
        if note:
            state["approval"]["note"] = note
            
        state.setdefault("artifacts", {})["approved_excel"] = str(wb_p)
        self.save(state)
        return state

    def check_mutation_allowed(self) -> Tuple[bool, str]:
        """Checks if mutation / concurrency operations are safe for the current environment."""
        state = self.load()
        if not state:
            return (False, "State file not initialized.")
        env = state.get("environment", {})
        tier = env.get("tier", "unknown")
        allowlisted = env.get("allowlist_verified", False)
        if tier in ["local", "test", "staging"] and allowlisted:
            return (True, f"Target environment is allowlisted '{tier}'. Mutation allowed.")
        return (
            False,
            f"Production Safety Gate: Mutations and concurrency tests are blocked on '{tier}' environment ({env.get('base_url')}) without explicit human confirmation."
        )

    def transition(self, target_state: str, note: str = "", metadata: Optional[Dict[str, Any]] = None, enforce_fsm: bool = True, approval_token: Optional[str] = None) -> Dict[str, Any]:
        if target_state not in VALID_STATES:
            raise ValueError(f"Invalid state '{target_state}'. Must be one of {VALID_STATES}")
        
        state = self.load()
        if not state:
            raise RuntimeError(f"Cannot transition: {STATE_FILE_NAME} does not exist. Run init first.")

        # Guard against tampering protected control fields via transition metadata
        if metadata:
            for k in list(metadata.keys()):
                k_norm = str(k).strip().lower()
                for protected in PROTECTED_CONTROL_FIELDS:
                    if k_norm == protected or k_norm.startswith(f"{protected}."):
                        raise PermissionError(f"Access Denied: Protected field '{k}' cannot be mutated via transition metadata.")

        prev_state = state.get("current_state")

        if enforce_fsm and prev_state and prev_state != target_state:
            allowed = ALLOWED_TRANSITIONS.get(prev_state, [])
            if target_state not in allowed:
                raise ValueError(f"FSM Transition Violation: Cannot transition from '{prev_state}' to '{target_state}'. Allowed states: {allowed}")

        if enforce_fsm and state.get("execution_mode") == "critical" and prev_state == "INITIALIZED":
            if target_state not in ("CONTEXT_DISCOVERY", "DISCOVERY_INCOMPLETE", "BLOCKED"):
                raise ValueError(
                    "Critical Mode FSM Guard: Must complete CONTEXT_DISCOVERY before advancing from INITIALIZED."
                )

        if enforce_fsm and prev_state == "BLOCKED" and target_state == "COMPLETED":
            completed_set = set(state.get("completed_steps", []))
            required_progress = {
                "RUNTIME_INVESTIGATION",
                "API_INVESTIGATION",
                "WAITING_FOR_APPROVED_TESTCASES",
                "AUTOMATION_IMPLEMENTATION",
                "AUTOMATION_EXECUTION",
            }
            if not (completed_set & required_progress):
                raise ValueError(
                    "FSM Safety Guard: Cannot transition directly from BLOCKED to COMPLETED without completed investigation or execution steps."
                )
            if completed_set & {"AUTOMATION_IMPLEMENTATION", "AUTOMATION_EXECUTION"}:
                is_valid, reason = validate_human_approval(state, self.workspace_root)
                if not is_valid:
                    raise ValueError(reason)

        if target_state == "AUTOMATION_IMPLEMENTATION":
            # If approval token was provided and no approval recorded yet, record it
            if isinstance(approval_token, str) and approval_token.strip() and approval_token.strip() != "***REDACTED***":
                if "approval" not in state or state["approval"] is None:
                    if prev_state != "WAITING_FOR_APPROVED_TESTCASES" and "WAITING_FOR_APPROVED_TESTCASES" not in state.get("completed_steps", []):
                        raise ValueError(
                            "Human Gate 2 Violation: Cannot authorize AUTOMATION_IMPLEMENTATION without reaching WAITING_FOR_APPROVED_TESTCASES."
                        )
                    artifacts = state.get("artifacts", {})
                    workbook_value = artifacts.get("approved_excel") or artifacts.get("excel_testcases")
                    workbook_path = Path(workbook_value) if workbook_value else None
                    if workbook_path and not workbook_path.is_absolute():
                        workbook_path = self.workspace_root / workbook_path
                    if workbook_path and workbook_path.is_file():
                        h = self._compute_hash(workbook_path)
                        state["approval"] = {
                            "approved": True,
                            "approved_at": self._now(),
                            "approved_by": "human",
                            "artifact_hash": h,
                            "token": approval_token.strip()
                        }
            elif "approval" not in state or state["approval"] is None:
                raise ValueError("Human Gate 2 requires a non-empty approval_token supplied by the approving user or a verified human approval object.")

            # Unified Human Gate validation
            is_valid, reason = validate_human_approval(state, self.workspace_root)
            if not is_valid:
                raise ValueError(reason)

        elif target_state == "AUTOMATION_EXECUTION":
            is_valid, reason = validate_human_approval(state, self.workspace_root)
            if not is_valid:
                raise ValueError(reason)

        # Guard against infinite clarification loops
        if prev_state == "WAITING_FOR_REQUIREMENT_CLARIFICATION" and target_state in ["CONTEXT_DISCOVERY", "GAP_ANALYSIS"]:
            cycles = state.get("clarification_cycles", 0) + 1
            if cycles > 2:
                raise ValueError(
                    f"FSM Safety Guard: Exceeded maximum allowed clarification loops ({cycles}/2). "
                    "Manual review or human gate approval is required before re-triggering discovery."
                )
            state["clarification_cycles"] = cycles

        state["current_state"] = target_state
        if prev_state and prev_state not in state.get("completed_steps", []):
            state.setdefault("completed_steps", []).append(prev_state)

        if target_state in HUMAN_CHECKPOINT_STATES:
            state["pending_approval"] = {
                "checkpoint": target_state,
                "flagged_at": self._now(),
                "status": "AWAITING_USER_ACTION"
            }
        else:
            state["pending_approval"] = None

        if metadata:
            metadata = sanitize_metadata(metadata)
            for k, v in metadata.items():
                if k == "artifacts" and isinstance(v, dict):
                    state.setdefault("artifacts", {}).update(v)
                elif k in state and isinstance(state[k], list) and isinstance(v, list):
                    state[k] = _dedup_list(state[k] + v)
                else:
                    state[k] = v

        history = state.setdefault("history", [])
        history.append({
            "from_state": prev_state,
            "to_state": target_state,
            "timestamp": self._now(),
            "note": note
        })
        # Keep history capped to last 10 entries to prevent token bloat
        if len(history) > 12:
            state["history"] = history[-10:]

        self.save(state)
        return state

    def get_field(self, field_path: str) -> Any:
        state = self.load()
        if not state:
            return None
        parts = field_path.strip().split(".")
        curr = state
        for p in parts:
            if isinstance(curr, dict) and p in curr:
                curr = curr[p]
            else:
                return None
        return curr

    def set_artifact(self, artifact_key: str, file_path: str) -> Dict[str, Any]:
        state = self.load()
        if not state:
            raise RuntimeError(f"Cannot set artifact: {STATE_FILE_NAME} does not exist.")
        if "artifacts" not in state:
            state["artifacts"] = {}
        sanitized = sanitize_metadata({artifact_key: str(file_path)})
        state["artifacts"].update(sanitized)
        self.save(state)
        return state

    def set_field(self, field_path: str, value: Any) -> Dict[str, Any]:
        state = self.load()
        if not state:
            raise RuntimeError(f"Cannot set field: {STATE_FILE_NAME} does not exist.")
        
        normalized_path = field_path.strip().lower()
        for protected in PROTECTED_CONTROL_FIELDS:
            if (
                normalized_path == protected
                or normalized_path.startswith(f"{protected}.")
                or protected.startswith(f"{normalized_path}.")
            ):
                raise PermissionError(
                    f"Access Denied: Field '{field_path}' is a protected control field and cannot be mutated via set_field."
                )

        value = sanitize_metadata(value, raise_on_secret=False) if isinstance(value, (dict, list, str)) else value
        parts = field_path.strip().split(".")
        curr = state
        for p in parts[:-1]:
            if p not in curr or not isinstance(curr[p], dict):
                curr[p] = {}
            curr = curr[p]
        curr[parts[-1]] = value
        state["updated_at"] = self._now()
        self.save(state)
        return state

    def validate_integrity(self, state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if state is None:
            state = self.load()
        if not state:
            return {"valid": False, "reason": "No state file found"}

        current_state = state.get("current_state")
        if current_state not in VALID_STATES:
            return {
                "valid": False,
                "reason": f"Unknown or invalid state: {current_state}",
                "current_state": current_state,
                "resumable": False
            }

        # Validate human approval gate if state is at automation or completed after automation
        # (Quick mode and manual-only completion from WAITING_FOR_APPROVED_TESTCASES do not require automation approval)
        completed_steps = state.get("completed_steps", [])
        requires_automation_approval = (
            current_state in ("AUTOMATION_IMPLEMENTATION", "AUTOMATION_EXECUTION")
            or (current_state == "COMPLETED" and ("AUTOMATION_IMPLEMENTATION" in completed_steps or "AUTOMATION_EXECUTION" in completed_steps))
        )
        if requires_automation_approval:
            is_valid, reason = validate_human_approval(state, self.workspace_root)
            if not is_valid:
                return {
                    "valid": False,
                    "reason": reason,
                    "current_state": current_state,
                    "resumable": False
                }

        changed_docs = []
        for doc_path, old_hash in state.get("document_hashes", {}).items():
            current_hash = self._compute_hash(Path(doc_path))
            if current_hash != old_hash:
                changed_docs.append({
                    "path": doc_path,
                    "old_hash": old_hash,
                    "current_hash": current_hash
                })

        if changed_docs:
            return {
                "valid": False,
                "reason": f"Documents modified: {', '.join(d['path'] for d in changed_docs)}",
                "current_state": current_state,
                "changed_documents": changed_docs,
                "resumable": True
            }

        return {
            "valid": True,
            "current_state": current_state,
            "changed_documents": [],
            "resumable": True
        }

    def generate_resumption_card(
        self,
        integrity_res: Optional[Dict[str, Any]] = None,
        state: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Generates a concise 7-line Atomic Resumption Card.
        Avoids dumping raw state, history, tokens, or credentials.
        """
        if state is None:
            state = self.load()
        if integrity_res is None:
            integrity_res = self.validate_integrity(state=state)

        is_valid = bool(integrity_res.get("valid", False))
        valid_str = "yes" if is_valid else "no"

        state = state or {}
        module_name = state.get("module_name") or self.module_name or "unknown"
        mode = state.get("execution_mode") or "standard"
        current_state = integrity_res.get("current_state") or state.get("current_state") or "unknown"

        route = STATE_TO_SKILL_MAP.get(current_state, {})
        next_skill = route.get("skill", "unknown")
        next_action = route.get("action", "unknown")

        if not is_valid:
            blocker = integrity_res.get("reason")
            if not blocker and integrity_res.get("changed_documents"):
                changed = [d.get("path", "") for d in integrity_res["changed_documents"]]
                blocker = f"documents modified: {', '.join(changed)}"
            if not blocker:
                blocker = "state validation failed"
        elif current_state == "BLOCKED":
            blocker = "workflow in BLOCKED state"
        elif state.get("pending_approval"):
            pa = state["pending_approval"]
            cp = pa.get("checkpoint") if isinstance(pa, dict) else "approval"
            blocker = f"awaiting {cp}"
        else:
            blocker = "none"

        card_lines = [
            f"VALID: {valid_str}",
            f"MODULE: {module_name}",
            f"MODE: {mode}",
            f"STATE: {current_state}",
            f"NEXT_SKILL: {next_skill}",
            f"NEXT_ACTION: {next_action}",
            f"BLOCKER: {blocker}",
        ]
        return "\n".join(card_lines)

if __name__ == "__main__":
    raw_args = sys.argv[1:]
    module_arg = None
    clean_args = []
    idx = 0
    while idx < len(raw_args):
        if raw_args[idx] in ("--module", "-m") and idx + 1 < len(raw_args):
            module_arg = raw_args[idx + 1]
            idx += 2
        else:
            clean_args.append(raw_args[idx])
            idx += 1

    if not clean_args:
        print("Usage: python state_manager.py [init|status|transition|approve|set-field|set-artifact|validate] [args...] [--module <mod>]")
        sys.exit(1)

    cmd = clean_args[0].lower()
    if cmd in ("-h", "--help", "help"):
        print("Usage: qa-agent state <init|status|get|approve|transition|set-field|set-artifact|register-guard|step-complete|validate> [options] [--module <mod>]")
        sys.exit(0)
    mgr = WorkflowStateManager(module_name=module_arg)

    if cmd == "init":
        mod_name = clean_args[1] if len(clean_args) > 1 and not clean_args[1].startswith("-") else (module_arg or "UnknownModule")
        mode = "standard"
        base_url = None
        for i, a in enumerate(clean_args):
            if a in ("--mode", "-M") and i + 1 < len(clean_args):
                mode = clean_args[i + 1]
            elif a in ("--url", "-u", "--base-url") and i + 1 < len(clean_args):
                base_url = clean_args[i + 1]
        s = mgr.init_state(mod_name, {"cwd": str(Path.cwd()), "base_url": base_url}, execution_mode=mode, base_url=base_url)
        print(f"[OK] Initialized workflow state for '{mod_name}' (mode: {s.get('execution_mode')}). Current state: {s['current_state']}")

    elif cmd == "status":
        if not mgr.exists():
            print(f"[ERROR] No {mgr.state_file.name} found in current directory.")
            sys.exit(1)
        s = mgr.load()
        if "--compact" in clean_args or "-c" in clean_args:
            pa = s.get('pending_approval')
            pa_str = pa.get('checkpoint') if isinstance(pa, dict) else "None"
            print(f"Module: {s.get('module_name')} | State: {s.get('current_state')} | Pending: {pa_str}")
        else:
            pa = s.get('pending_approval')
            pa_desc = f"{pa.get('checkpoint')} ({pa.get('status')})" if isinstance(pa, dict) else "None"
            arts = [f"{k}={v}" for k, v in s.get("artifacts", {}).items() if v]
            print(f"Module: {s.get('module_name')}")
            print(f"Current State: {s.get('current_state')}")
            print(f"Pending Approval: {pa_desc}")
            print(f"Completed Steps: {', '.join(s.get('completed_steps', [])) or 'None'}")
            print(f"Artifacts: {', '.join(arts) if arts else 'None'}")

    elif cmd == "get":
        if len(clean_args) < 2:
            print("Usage: python state_manager.py get <field_path> [--module <mod>]")
            sys.exit(1)
        val = mgr.get_field(clean_args[1])
        if val is None:
            print("null")
        elif isinstance(val, (dict, list)):
            print(json.dumps(val, ensure_ascii=False))
        else:
            print(val)

    elif cmd == "approve":
        wb_arg = None
        by_arg = "human"
        for i, a in enumerate(clean_args):
            if a in ("--workbook", "-w") and i + 1 < len(clean_args):
                wb_arg = clean_args[i + 1]
            elif a in ("--by", "-b") and i + 1 < len(clean_args):
                by_arg = clean_args[i + 1]
        try:
            s = mgr.record_human_approval(approved=True, approved_by=by_arg, workbook_path=wb_arg)
            print(f"[OK] Human approval recorded for workbook (hash: {s.get('approval', {}).get('artifact_hash')})")
        except Exception as exc:
            print(f"[ERROR] Failed to record approval: {exc}")
            sys.exit(1)

    elif cmd == "transition":
        if len(clean_args) < 2:
            print(f"Usage: python state_manager.py transition <TARGET_STATE> [note] [--metadata '<json>'] [--approval-token <token>] [--module <mod>]")
            sys.exit(1)
        tgt = clean_args[1]
        note_parts = []
        meta = None
        approval_token = None
        args = clean_args[2:]
        i = 0
        while i < len(args):
            if args[i] == "--metadata" and i + 1 < len(args):
                try:
                    meta = json.loads(args[i+1])
                except json.JSONDecodeError as ex:
                    print(f"[ERROR] Failed to parse --metadata JSON: {ex}")
                    sys.exit(1)
                i += 2
            elif args[i] == "--approval-token" and i + 1 < len(args):
                approval_token = args[i+1]
                i += 2
            else:
                note_parts.append(args[i])
                i += 1
        note = " ".join(note_parts)
        try:
            s = mgr.transition(tgt, note=note, metadata=meta, approval_token=approval_token)
            print(f"[OK] State transitioned to {s['current_state']}")
        except Exception as exc:
            print(f"[ERROR] Transition rejected: {exc}")
            sys.exit(1)

    elif cmd == "set-field":
        if len(clean_args) < 3:
            print("Usage: python state_manager.py set-field <field_path> <value> [--module <mod>]")
            sys.exit(1)
        field_path = clean_args[1]
        raw_val = clean_args[2]
        try:
            val = json.loads(raw_val)
        except json.JSONDecodeError:
            val = raw_val
        try:
            s = mgr.set_field(field_path, val)
            print(f"[OK] Field '{field_path}' updated successfully.")
        except PermissionError as exc:
            print(f"[ERROR] {exc}")
            sys.exit(1)

    elif cmd == "set-artifact":
        if len(clean_args) < 3:
            print("Usage: python state_manager.py set-artifact <artifact_key> <file_path> [--module <mod>]")
            sys.exit(1)
        art_key = clean_args[1]
        art_path = clean_args[2]
        s = mgr.set_artifact(art_key, art_path)
        print(f"[OK] Artifact '{art_key}' set to: {art_path}")

    elif cmd == "register-guard":
        pos_args = []
        evidence_arg = ""
        i = 1
        while i < len(clean_args):
            if clean_args[i] == "--evidence" and i + 1 < len(clean_args):
                evidence_arg = clean_args[i + 1]
                i += 2
            else:
                pos_args.append(clean_args[i])
                i += 1
        if len(pos_args) < 2 or (len(pos_args) < 3 and not evidence_arg):
            print("Usage: python state_manager.py register-guard <guard_id> <title> [spec_or_report_path] [--evidence <proof>] [--module <mod>]")
            sys.exit(1)
        spec_arg = pos_args[2] if len(pos_args) >= 3 else ""
        try:
            mgr.register_guard(pos_args[0], pos_args[1], spec_arg, evidence=evidence_arg)
            target_label = spec_arg or f"evidence={evidence_arg}"
            print(f"[OK] Guard '{pos_args[0]}' registered: {target_label}")
        except Exception as exc:
            print(f"[ERROR] Failed to register guard: {exc}")
            sys.exit(1)

    elif cmd == "step-complete":
        if len(clean_args) < 2:
            print("Usage: python state_manager.py step-complete <TARGET_STATE> [--artifact key=path ...] [note] [--module <mod>]")
            sys.exit(1)
        tgt = clean_args[1]
        note_parts = []
        artifacts_to_set = []
        args = clean_args[2:]
        i = 0
        while i < len(args):
            if args[i] == "--artifact" and i + 1 < len(args):
                pair = args[i + 1]
                if "=" not in pair:
                    print(f"[ERROR] --artifact must be key=path, got: {pair}")
                    sys.exit(1)
                k, v = pair.split("=", 1)
                artifacts_to_set.append((k.strip(), v.strip()))
                i += 2
            else:
                note_parts.append(args[i])
                i += 1
        try:
            for k, v in artifacts_to_set:
                mgr.set_artifact(k, v)
            s = mgr.transition(tgt, note=" ".join(note_parts))
            print(f"[OK] Step completed ({len(artifacts_to_set)} artifact(s) saved) -> {s['current_state']}")
        except Exception as exc:
            print(f"[ERROR] step-complete failed: {exc}")
            sys.exit(1)

    elif cmd == "validate":
        res = mgr.validate_integrity()
        if "--json" in clean_args:
            if "--compact" in clean_args or "-c" in clean_args:
                compact_res = dict(res)
                if compact_res.get("valid"):
                    for empty_key in ("missing_documents", "changed_documents"):
                        if not compact_res.get(empty_key):
                            compact_res.pop(empty_key, None)
                print(json.dumps(compact_res, separators=(",", ":"), ensure_ascii=False))
            else:
                print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(mgr.generate_resumption_card(res))
        if not res.get("valid"):
            sys.exit(1)

    else:
        print(f"[ERROR] Unknown state_manager command: '{cmd}'")
        sys.exit(1)
