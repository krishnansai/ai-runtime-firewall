# Architecture and database schema

```mermaid
flowchart LR
  S[React agent simulator] -->|Agent bearer credential| G[FastAPI gateway]
  C[Other local clients] -->|Same POST /api/decisions| G
  H[Human console] -->|Expiring bearer session| R[Role authorization]
  R --> P[Versioned deterministic policies]
  R --> A[Reviewer queue]
  G --> I[Identity, scope, canonical schema, idempotency]
  I --> P
  P -->|approval required| A
  A -->|Approve exact request; agent resubmits| G
  P -->|Allow or mock monitor mode| X[In-process mock executor]
  X --> D[(SQL transaction)]
  G --> D
  A --> D
  P --> D
  D --- E[Append-only redacted audit]
```

The executor is isolated by capability: it can only read/write the `resources` table through a fixed function. It has no subprocess, shell, outbound network, plugin or Docker API access. This is **not OS/process isolation**. All targets use `mock://` identifiers, including simulated production. PostgreSQL is the Compose database; local development and automated acceptance tests use SQLite for a zero-service workflow.

All gateway writes, policy publication, reviews and mode changes serialize through a singleton `state` row (`SELECT FOR UPDATE` in PostgreSQL; `BEGIN IMMEDIATE` in SQLite). Transactions commit the mock mutation, approval consumption, decision and audit together. This deliberately sacrifices throughput for clear prototype safety. Failed writes roll back all effects. There are no real external side effects and no claim of distributed exactly-once delivery.

Requests are strictly structured. Allowed fields are identity, environment, canonical resource, action, UUID request ID, timezone-aware timestamp and an integer mock revision. Unknown fields are rejected. New requests must be within five minutes of server time. Canonical identifiers accept lowercase mock environment/type/name segments only: no encoding, traversal, queries, fragments or alternate schemes. Agents have exact resource, action and environment scopes. Policies can use an exact resource or `*`; credential scopes cannot use wildcards.

The policy engine selects deny before approval-required before allow; no match is deny. Rules retain list order to choose a deterministic reason within each outcome. Published versions are immutable through the API; optimistic version checks reject stale editors. Dry-run is explicitly policy-only and does not check credential scope or execute.

A globally unique request ID is the idempotency key. Its SHA-256 fingerprint includes every validated request field. A mismatch returns 409. A completed exact replay returns its stored result without executing again. Pending requests are re-evaluated. Approvals expire in 300 seconds, bind to fingerprint and policy version, and transition through pending → approved/rejected → consumed/expired/invalidated. Policy or mode changes invalidate outstanding approvals, including a mode toggle back to its original value. An approved request still needs a valid active agent credential and policy evaluation at execution time.

Monitor mode can execute mock actions whose policy outcome would be deny or approval-required. Those outcomes are labeled `would_deny` and `would_approval_required`. Invalid schemas, credential scope restrictions, policy outages and audit failures still fail closed.

## Tables

| Table | Key | Stored data / relationship |
|---|---|---|
| users | username | Argon2id hash, role |
| sessions | token SHA-256 digest | user FK, one-hour expiry |
| agents | agent ID | token digest, exact scopes, active flag |
| state | singleton 1 | current policy version, gateway mode, serialization lock |
| policies | version | JSON rule snapshot, author, creation time |
| decisions | request UUID | agent FK, fingerprint, validated request, policy version, mode, outcome, result, timing |
| approvals | approval UUID | unique decision FK, fingerprint, version, expiry, reviewer, status |
| resources | canonical mock URI | synthetic value, revision, deleted flag |
| events | monotonic integer | correlation ID, actor, event kind, timestamp, allowlisted JSON metadata |
| alembic_version | revision | applied schema migration |

Migration `001` creates all tables and audit mutation triggers. SQLite rejects UPDATE/DELETE; PostgreSQL additionally rejects TRUNCATE. No API updates or deletes events. The local database owner can disable triggers or modify storage, so this is not tamper-proof. Compose currently uses one database owner identity; splitting migration and runtime database roles is backlog work.

Security-sensitive metadata uses allowlists instead of logging request bodies. Passwords, bearer credentials and mock secret values are not included in audit payloads. Secret access returns `[REDACTED]`. Request-validation errors omit submitted values. A request ID correlates lifecycle events; `X-Correlation-ID` separately identifies an HTTP attempt. Replays are represented by the stored decision rather than generating a new execution event.

Browser sessions and agent tokens live only in React memory. Reload signs out. The native details dialog provides keyboard focus containment and Escape dismissal. The production console uses same-origin API proxying and a restrictive CSP. API documentation at `/docs` is generated locally without third-party scripts.
