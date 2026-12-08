# Bidirectional Requirement Traceability & Deduplication Guide

Contracts enforced by `scripts/traceability_validator.py` (`qa-agent traceability`) across **Step 4** and **Step 5**.

## 1. Three Blocking Contracts
| Contract | Rule | Meaning |
| :--- | :--- | :--- |
| **Forward Coverage** | `len(orphan_requirements) == 0` | Every critical requirement/gap in `module-context.md` has ≥ 1 covering test case. |
| **Backward Grounding** | `len(orphan_testcases) == 0` | Every test case cites a verified spec tag (`SPEC-01`, `GAP-001`) or AST symbol (`src/auth.ts#L45`) — never empty or placeholder (`N/A`, `none`, `null`, `-`, `unspecified`, `chưa có`). |
| **Deduplication** | `len(duplicate_groups) == 0` | Single-pass $O(N)$ SHA-256 over normalized tuple `(n_steps, n_exp, n_pre, n_data)` detects duplicate test cases. |

## 2. Context-Aware Reference Splitting
* **Delimiters:** `,`, `;`, `|`, or ` / `.
* **Code Paths Preserved:** File paths with extensions/lines (`src/features/auth.ts#L45`) stay intact.
* **Paired IDs Split:** Compact pairs (`REQ-01/REQ-02`, `GAP-001/GAP-002`) split into individual tokens.

## 3. Export Gate & Remediation
* `is_valid = (len(orphan_testcases) == 0 and len(orphan_requirements) == 0 and len(duplicate_groups) == 0)`.
* On `False`, `qa-agent traceability` exits `1`, blocking Step 5 export and `WAITING_FOR_APPROVED_TESTCASES`. Route back to Step 4 to fix missing coverage, grounding, or duplicates.
