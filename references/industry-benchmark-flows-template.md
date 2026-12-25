# Industry Benchmark & Reference System Flows

> **Module / Domain:** `<Domain>` | **References:** `<e.g., Stripe, Shopify, Auth0>` | **Lifecycle:** Generated once at Step 0 (`module-intake`).

## 1. Top Industry Reference Implementations
| Leading System | Core Workflow Highlight | Standard Fail-Safes |
| :--- | :--- | :--- |
| `[System 1]` | `[Flow structure]` | `[Idempotency, atomic hold, auto-reversal]` |
| `[System 2]` | `[Auth/state lifecycle]` | `[Rate limit, optimistic lock, audit log]` |

## 2. Standard Industry Operational Flowchart (Mermaid)
```mermaid
flowchart TD
    User(["End-User"]) --> Submit["Submit Form"] --> Gate{"Valid & Within Limit?"}
    Gate -->|Rate limit| Throttle["429 Retry-After"]
    Gate -->|OK| Reserve["Atomic Hold / Idempotency"] --> Core["Execute Core Mutation"]
    Core -->|Timeout/Fail| Rollback["Compensate / Release Hold"]
    Core -->|200/201| Done(["Commit + Receipt"])
```

## 3. Universal Industry Edge Cases & Anti-Patterns
* **Edge Cases:** (1) Concurrency/double-submit (disable + idempotency key + atomic SQL). (2) TTL/expiration countdown. (3) Partial failure compensation (Saga/retry queue). (4) Rate limiting & backoff. (5) User-actionable vs transient system errors.
* **Anti-Patterns:** Silent failures, duplicate mutations, infinite spinners, premature state commit, cleared form inputs on error.

## 4. User Friction & Comparison Checklist (Step 2)
Compare 5 phases (**Data Entry, Submission, Async Wait, Error Recovery, Completion**) using `references/requirement-gaps-template.md` Section 3.5 to surface Technical Inadequacies & **User Friction & Frustration Point** items. Check: double-submit safety, timeouts/rollbacks, error differentiation, overlooked edge cases, lost context/spinners.
