# Defect Severity Classification Guidelines

Severity measures **business impact and user harm if a test case fails** — never use it as a test count quota.

| Severity | Priority | Definition & Examples |
| :--- | :---: | :--- |
| **Critical / Blocker** | P0 | System crash, WSOD, unrecoverable HTTP 500, blocked core flow (login/checkout/payment), PII leak, auth/RBAC bypass. No workaround. |
| **Major** | P1 | Flow completes with wrong business output, calculation error (tax/discount/totals), DB state corruption, wrong redirect, or high-friction workaround. |
| **Minor** | P2 | Cosmetic/UI issue that neither blocks core workflows nor corrupts data: typos, minor alignment offset, missing tooltip, slight animation stutter. |
