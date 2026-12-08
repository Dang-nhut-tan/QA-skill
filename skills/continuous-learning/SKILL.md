---
name: continuous-learning
description: Detects recurring test errors, proposes fixes, and queries approved project learnings without bloating SKILL.md; use after debugging or /learn.
---

# Skill: Continuous Learning & Structured Knowledge Evolution

## 1. Purpose & Triggers
* **Purpose:** Capture recurring test failures, flaky locator/timing patterns, and project quirks as structured JSON learnings (`references/project-learnings.json` or workspace-local `.qa-learnings.json`) queried dynamically at runtime — **never mutating static `SKILL.md` files**.
* **Triggers:** Same root-cause failure ≥ 2 times, resolved auth/mocking quirk, end of Step 7 debugging with notable fixes, or explicit `/learn` request.

## 2. Execution Steps
1. **Detect & Propose:** Run:
   `qa-agent learn propose "<Title>" "<Recurring Error>" "<Root Cause>" "<Optimal Fix>" "<target_skill>"`
   *(Creates `LRN-xxx` in `PENDING_APPROVAL`.)*
2. **Mandatory Human Approval:** Present `LRN-xxx`, issue, root cause, fix, and `target_skill` to the user and ask for `Approve / Reject / Edit`. Never approve silently.
3. **Approve or Reject:**
   * Approve: `qa-agent learn approve <PROPOSAL_ID>` — activates the rule in `references/project-learnings.json` (skill repo) or `.qa-learnings.json` (client workspace) while keeping `SKILL.md` immutable.
   * Reject: `qa-agent learn reject <PROPOSAL_ID>`.
4. **Runtime Retrieval:** Active skills query merged bundled + workspace-local learnings dynamically:
   `qa-agent learn query --skill <target_skill> --module <module_name>`
   *(Bundled store: `qa-agent path references/project-learnings.json`.)*
