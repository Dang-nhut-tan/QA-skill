# Global System Architecture & Cross-System Interaction Flows

> **Generated:** `<YYYY-MM-DD>` | **Repo:** `<repo-path>` | **Lifecycle:** Generated once at Step 0 (`module-intake`) and reused across modules.

## 1. High-Level System Landscape & Subsystems Overview
* **Paradigm:** `[Monolith / Modular Monolith / Microservices / Serverless]`
* **Subsystems:**

| Subsystem | Stack | Responsibility | Exposed Interfaces |
| :--- | :--- | :--- | :--- |
| `[Auth / Identity]` | `[Node / Keycloak]` | AuthN, token issuance, RBAC | JWT, OAuth2, `/api/v1/auth` |
| `[Core Domain]` | `[TS / Python]` | Primary workflows & persistence | REST/RPC/GraphQL, DB tables |
| `[Async / Messaging]` | `[Redis / Queue]` | Notifications, webhooks, jobs | Event bus / Queue |

## 2. Cross-System & Inter-Module Interaction Flows
```mermaid
flowchart TD
    User(["End-User"]) --> Gateway["API Gateway"]
    Gateway --> Auth{"Session Valid?"}
    Auth -->|No| Login["Auth Provider"]
    Auth -->|Yes| Target["Target Module"]
    Target --> Upstream["Upstream Service"]
    Target -.-> Ext["3rd-Party API / Webhook"]
    Target --> DB[("Primary DB")]
```

## 3. External Boundaries & Shared Contracts
* **3rd-Party Integrations:** `[Payment / Auth / Notification]` — verify timeouts, retry limits, webhook signature & replay protection.
* **Shared Entities & State Machines:** `[User/Tenant DTO, Transaction states, Event topics]`.

## 4. Cross-System Blindspots Checklist (for Step 2)
1. **Unbounded Timeouts:** Does a hanging downstream API block the caller indefinitely?
2. **Distributed Idempotency:** Are duplicate webhooks / double-clicks deduplicated?
3. **Split-Brain State:** Can local status diverge from ledger/downstream state?
4. **Orphaned Side-Effects:** Are queued jobs/emails cancelled on DB rollback?
5. **Boundary RBAC:** Do internal RPC calls enforce the caller's original tenant/role scope?
