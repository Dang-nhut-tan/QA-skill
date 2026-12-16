#!/usr/bin/env python3
"""
scripts/learn_manager.py
Manages dynamic knowledge capture, continuous learning, and human-approved skill augmentation.
Detects recurring errors or framework quirks, formulates proposals,
and appends approved insights into target SKILL.md files within verified project roots.
Protects against path traversal and prohibits silent global plugin overwrites.
"""

import sys
import os
import json
import re
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

try:
    from state_manager import StateFileLock, ConcurrentStateUpdateError
except ImportError:
    from scripts.state_manager import StateFileLock, ConcurrentStateUpdateError

logger = logging.getLogger(__name__)

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError) as exc:
        logger.debug("Unable to reconfigure stdout encoding: %s", exc)

SYSTEM_ROOT = Path(__file__).resolve().parent.parent

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()

def resolve_skills_root(explicit_root: Optional[str] = None) -> Path:
    """
    Resolves the skills directory where project learnings should be saved.
    Priority order:
    1. Explicit root (--project-root or QA_PROJECT_ROOT env var).
    2. Candidate layout <root>/.agent/skills/ (embedded project mode).
    3. Candidate layout <root>/skills/ (verified QA Skill development repo mode).
    Never writes to global plugin directory unless explicitly verified.
    """
    root_str = explicit_root or os.environ.get("QA_PROJECT_ROOT")
    
    # Mode 1: Explicit root provided
    if root_str:
        p_root = Path(root_str).resolve()
        embedded_skills = p_root / ".agent" / "skills"
        if embedded_skills.is_dir():
            return embedded_skills
        
        # Check if verified QA skill repo
        repo_skills = p_root / "skills"
        is_verified_repo = (
            repo_skills.is_dir() and
            (p_root / "plugin.json").exists() and
            (p_root / "scripts" / "learn_manager.py").exists()
        )
        if is_verified_repo:
            return repo_skills
            
        raise RuntimeError(
            f"Explicit project root '{root_str}' does not have a valid skills layout "
            f"(.agent/skills/ or verified QA Skill repo with skills/). Aborting to prevent corrupting external files."
        )

    # Mode 2: Auto-detect upward from current working directory
    cur = Path.cwd().resolve()
    candidates = [cur, *cur.parents]
    
    for c in candidates:
        embedded = c / ".agent" / "skills"
        if embedded.is_dir():
            return embedded

    for c in candidates:
        repo_skills = c / "skills"
        if (
            repo_skills.is_dir() and
            (c / "plugin.json").exists() and
            (c / "scripts" / "learn_manager.py").exists()
        ):
            return repo_skills

    raise RuntimeError(
        "Could not detect a valid project root containing '.agent/skills' or a verified QA Skill repository. "
        "Please specify --project-root <path> or set the QA_PROJECT_ROOT environment variable."
    )

def get_learnings_file(skills_root: Optional[Path] = None) -> Path:
    if skills_root:
        # Determine parent references dir
        ref_dir = skills_root.parent / "references"
        ref_dir.mkdir(parents=True, exist_ok=True)
        return ref_dir / "project-learnings.json"
    return SYSTEM_ROOT / "references" / "project-learnings.json"


def resolve_learnings_context(project_root: Optional[str] = None) -> Tuple[Path, Path]:
    """
    Resolves (skills_root, learnings_file) for learning persistence and skill validation.
    If project_root or QA_PROJECT_ROOT is provided, uses strict resolve_skills_root().
    Otherwise tries auto-detection; in client workspaces without .agent/skills/, validates
    target skills read-only against SYSTEM_ROOT/skills while storing workspace-local
    learnings in <cwd>/.qa-learnings.json without mutating global SYSTEM_ROOT.
    """
    explicit = project_root or os.environ.get("QA_PROJECT_ROOT")
    if explicit:
        skills_root = resolve_skills_root(explicit)
        return skills_root, get_learnings_file(skills_root)

    try:
        skills_root = resolve_skills_root(None)
        return skills_root, get_learnings_file(skills_root)
    except RuntimeError:
        return SYSTEM_ROOT / "skills", Path.cwd().resolve() / ".qa-learnings.json"

def load_learnings(learnings_file: Optional[Path] = None) -> Dict[str, Any]:
    l_file = learnings_file or get_learnings_file()
    if not l_file.exists():
        return {"_version": 0, "proposals": [], "applied": []}
    try:
        with open(l_file, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError, TypeError) as exc:
        logger.warning("Unable to load learning store %s; using an empty store: %s", l_file, exc)
        return {"proposals": [], "applied": []}

def save_learnings(data: Dict[str, Any], learnings_file: Optional[Path] = None) -> None:
    l_file = learnings_file or get_learnings_file()
    l_file.parent.mkdir(parents=True, exist_ok=True)
    lock_file = l_file.with_name(f"{l_file.name}.lock")
    with StateFileLock(lock_file):
        disk_version = 0
        if l_file.exists():
            try:
                with open(l_file, "r", encoding="utf-8") as current_file:
                    disk_version = int(json.load(current_file).get("_version", 0))
            except (OSError, ValueError, TypeError, json.JSONDecodeError):
                disk_version = 0
        expected_version = int(data.get("_version", 0))
        if l_file.exists() and expected_version != disk_version:
            raise ConcurrentStateUpdateError(
                f"Learning store changed on disk (expected version {expected_version}, found {disk_version}); reload and retry."
            )
        data["_version"] = disk_version + 1
        # Atomic write to prevent file corruption during parallel execution
        tmp_file = l_file.with_name(f"{l_file.name}.{os.getpid()}.tmp")
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp_file, l_file)

def propose_learning(title: str, issue: str, root_cause: str, solution: str, target_skill: str, module: Optional[str] = None, tags: Optional[List[str]] = None, project_root: Optional[str] = None) -> Dict[str, Any]:
    _, learnings_file = resolve_learnings_context(project_root)
    
    data = load_learnings(learnings_file)
    max_id_num = 0
    for bucket in ("proposals", "applied", "rejected"):
        for item in data.get(bucket, []):
            if isinstance(item, dict):
                m = re.match(r"^LRN-(\d+)$", str(item.get("id", "")).strip(), re.IGNORECASE)
                if m:
                    max_id_num = max(max_id_num, int(m.group(1)))
    proposal_id = f"LRN-{max_id_num + 1:03d}"
    
    proposal = {
        "id": proposal_id,
        "title": title,
        "module": module or "General",
        "tags": tags or [],
        "issue": issue,
        "root_cause": root_cause,
        "solution": solution,
        "target_skill": target_skill,
        "status": "PENDING_APPROVAL",
        "active": True,
        "created_at": _now()
    }
    
    data.setdefault("proposals", []).append(proposal)
    save_learnings(data, learnings_file)
    print(f"[PROPOSED] Created proposal {proposal_id}: {title} (Saved in {learnings_file})")
    return proposal

def approve_learning(proposal_id: str, project_root: Optional[str] = None) -> Dict[str, Any]:
    skills_root, learnings_file = resolve_learnings_context(project_root)
    
    data = load_learnings(learnings_file)
    proposal = None
    for p in data.get("proposals", []):
        if p["id"] == proposal_id:
            proposal = p
            break
            
    if not proposal:
        raise ValueError(f"Proposal {proposal_id} not found in {learnings_file}.")
        
    target_skill_name = proposal["target_skill"].strip()
    
    # Path Traversal Guard: Skill name must be strictly alphanumeric with hyphens/underscores
    if not re.match(r'^[A-Za-z0-9_-]+$', target_skill_name):
        raise ValueError(f"Invalid target skill name '{target_skill_name}'. Path traversal rejected.")

    skill_file = (skills_root / target_skill_name / "SKILL.md").resolve()
    
    # Verify skill_file is strictly within skills_root
    try:
        skill_file.relative_to(skills_root)
    except ValueError:
        raise PermissionError(f"Path traversal detected: target '{skill_file}' escapes skills root '{skills_root}'.")

    if not skill_file.exists():
        raise FileNotFoundError(f"Target skill file '{skill_file}' does not exist.")

    # ARCHITECTURAL DECISION: Prevent Token Bloat in SKILL.md
    # Instead of unbounded append into SKILL.md system prompt, learnings are stored structured
    # in references/project-learnings.json and retrieved dynamically per module context.
    data["proposals"].remove(proposal)
    proposal["status"] = "APPLIED"
    proposal["active"] = True
    proposal["applied_at"] = _now()
    data.setdefault("applied", []).append(proposal)
    save_learnings(data, learnings_file)
    print(f"[OK] Learning {proposal_id} approved and persisted in {learnings_file} (SKILL.md kept clean).")
    
    return proposal

def reject_learning(proposal_id: str, reason: str = "", project_root: Optional[str] = None) -> Dict[str, Any]:
    _, learnings_file = resolve_learnings_context(project_root)
    
    data = load_learnings(learnings_file)
    proposal = None
    for p in data.get("proposals", []):
        if p["id"] == proposal_id:
            proposal = p
            break
            
    if not proposal:
        raise ValueError(f"Proposal {proposal_id} not found in {learnings_file}.")

    data["proposals"].remove(proposal)
    proposal["status"] = "REJECTED"
    proposal["active"] = False
    proposal["rejected_at"] = _now()
    if reason:
        proposal["reject_reason"] = reason
    data.setdefault("rejected", []).append(proposal)
    save_learnings(data, learnings_file)
    print(f"[REJECTED] Learning proposal {proposal_id} marked as REJECTED in {learnings_file}.")
    return proposal

def _load_merged_learnings(project_root: Optional[str] = None) -> Tuple[Path, Dict[str, Any], List[Path]]:
    """
    Loads learning store(s). When no explicit project_root/QA_PROJECT_ROOT is given,
    merges workspace-local learnings (such as <cwd>/.qa-learnings.json) with bundled
    SYSTEM_ROOT/references/project-learnings.json, deduplicating entries by id.
    """
    explicit = project_root or os.environ.get("QA_PROJECT_ROOT")
    if explicit:
        try:
            _, primary_file = resolve_learnings_context(project_root)
        except (OSError, ValueError, RuntimeError) as exc:
            logger.warning("Unable to resolve project learning store; using bundled fallback: %s", exc)
            primary_file = get_learnings_file()
        return primary_file, load_learnings(primary_file), ([primary_file] if primary_file.exists() else [])

    _, primary_file = resolve_learnings_context(None)
    candidates = [
        primary_file,
        Path.cwd().resolve() / ".qa-learnings.json",
        get_learnings_file(),
    ]
    unique_existing: List[Path] = []
    seen_paths = set()
    for cand in candidates:
        resolved = cand.resolve()
        if resolved not in seen_paths and cand.exists():
            seen_paths.add(resolved)
            unique_existing.append(cand)

    merged: Dict[str, Any] = {"proposals": [], "applied": [], "rejected": []}
    for section in ("proposals", "applied", "rejected"):
        seen_ids = set()
        for src in unique_existing:
            src_data = load_learnings(src)
            for item in src_data.get(section, []):
                if not isinstance(item, dict):
                    continue
                item_id = item.get("id")
                if item_id is not None and item_id in seen_ids:
                    continue
                if item_id is not None:
                    seen_ids.add(item_id)
                merged[section].append(item)

    return primary_file, merged, unique_existing


def query_learnings(module_name: Optional[str] = None, target_skill: Optional[str] = None, limit: int = 3, project_root: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Dynamic Context Injection: Retrieves top active learnings relevant to the target module and skill.
    Injected on-demand into prompt context without polluting static SKILL.md files.
    """
    _, data, _ = _load_merged_learnings(project_root)
    applied = data.get("applied", [])

    matching = []
    mod_clean = (module_name or "").strip().lower()
    skill_clean = (target_skill or "").strip().lower()

    for item in applied:
        if not item.get("active", True):
            continue
        # Filter by target_skill or target_skills list if specified
        if skill_clean:
            raw_skills = item.get("target_skills")
            if isinstance(raw_skills, list) and raw_skills:
                item_skills = {str(s).strip().lower() for s in raw_skills if str(s).strip()}
            else:
                scalar_skill = str(item.get("target_skill", "")).strip().lower()
                item_skills = {scalar_skill} if scalar_skill else set()
            if skill_clean not in item_skills:
                continue
        # Filter by module_name if specified (treat missing/empty module as "general")
        item_mod = str(item.get("module") or "general").strip().lower() or "general"
        if mod_clean and (item_mod == mod_clean or mod_clean in item_mod):
            matching.append(item)
        elif not mod_clean or item_mod == "general":
            matching.append(item)

    # Return top 'limit' matches
    return matching[:limit]

def _format_target_skills(entry: Dict[str, Any]) -> str:
    raw_skills = entry.get("target_skills")
    if isinstance(raw_skills, list) and raw_skills:
        return ", ".join(str(s) for s in raw_skills)
    return str(entry.get("target_skill", "general"))

def _compact_learning_entry(entry: Dict[str, Any]) -> Dict[str, Any]:
    skills = entry.get("target_skills")
    if not isinstance(skills, list) or not skills:
        ts = entry.get("target_skill")
        skills = [ts] if ts else []
    return {
        "id": entry.get("id"),
        "title": entry.get("title"),
        "solution": entry.get("solution"),
        "skills": skills,
    }


def list_learnings(as_json: bool = False, compact: bool = False, project_root: Optional[str] = None) -> None:
    primary_file, data, loaded_files = _load_merged_learnings(project_root)
    if as_json:
        if compact:
            compact_data = {
                "proposals": [_compact_learning_entry(p) for p in data.get("proposals", [])],
                "applied": [_compact_learning_entry(a) for a in data.get("applied", [])],
            }
            print(json.dumps(compact_data, separators=(",", ":"), ensure_ascii=False))
        else:
            print(json.dumps(data, indent=2, ensure_ascii=False))
        return

    props = data.get("proposals", [])
    apps = data.get("applied", [])
    source_desc = ", ".join(str(p) for p in loaded_files) if loaded_files else str(primary_file)
    print(f"[LEARNINGS from {source_desc}] Pending: {len(props)} | Applied: {len(apps)}")
    if props:
        print("\nPending Proposals:")
        for p in props:
            print(f"  - [{p['id']}] {p['title']} (Target: {_format_target_skills(p)})")
    if apps:
        print("\nApplied Learnings:")
        for a in apps:
            print(f"  - [{a['id']}] {a['title']} -> {_format_target_skills(a)}")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Continuous Learning Manager for QA Agent System")
    parser.add_argument("action", choices=["propose", "approve", "reject", "list", "query"], help="Action to execute")
    parser.add_argument("--module", dest="module", default=None, help="Target module name for propose or query")
    parser.add_argument("--skill", dest="skill", default=None, help="Target skill name to filter learnings")
    parser.add_argument("--limit", dest="limit", type=int, default=3, help="Max results for query action")
    parser.add_argument("args", nargs="*", help="Arguments for the selected action")
    parser.add_argument("--project-root", dest="project_root", default=None, help="Explicit target project root path")
    parser.add_argument("--json", action="store_true", help="Output in JSON format (for list/query actions)")
    parser.add_argument("--compact", "-c", action="store_true", help="Project concise fields & minify JSON output")
    
    parsed = parser.parse_args()
    
    if parsed.action == "propose":
        if len(parsed.args) < 5:
            print("Usage: python learn_manager.py propose <title> <issue> <root_cause> <solution> <target_skill> [--project-root <path>]")
            sys.exit(1)
        p = propose_learning(parsed.args[0], parsed.args[1], parsed.args[2], parsed.args[3], parsed.args[4], module=parsed.module, project_root=parsed.project_root)
    elif parsed.action == "approve":
        if len(parsed.args) < 1:
            print("Usage: python learn_manager.py approve <PROPOSAL_ID> [--project-root <path>]")
            sys.exit(1)
        p = approve_learning(parsed.args[0], project_root=parsed.project_root)
        print(f"[SUCCESS] Approved and applied {p['id']}")
    elif parsed.action == "reject":
        if len(parsed.args) < 1:
            print("Usage: python learn_manager.py reject <PROPOSAL_ID> [reason] [--project-root <path>]")
            sys.exit(1)
        reason = parsed.args[1] if len(parsed.args) > 1 else ""
        p = reject_learning(parsed.args[0], reason=reason, project_root=parsed.project_root)
        print(f"[SUCCESS] Rejected {p['id']}")
    elif parsed.action == "list":
        list_learnings(as_json=parsed.json, compact=parsed.compact, project_root=parsed.project_root)
    elif parsed.action == "query":
        res = query_learnings(module_name=parsed.module, target_skill=parsed.skill, limit=parsed.limit, project_root=parsed.project_root)
        if parsed.json:
            if parsed.compact:
                print(json.dumps([_compact_learning_entry(r) for r in res], separators=(",", ":"), ensure_ascii=False))
            else:
                print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"[RELEVANT LEARNINGS for module '{parsed.module or 'All'}']: {len(res)} items")
            for r in res:
                print(f"  - [{r['id']}] {r['title']}: {r['solution']}")
