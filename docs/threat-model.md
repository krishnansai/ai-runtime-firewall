# Threat model — private synthetic prototype

## Assets and boundaries

Assets: human passwords/session tokens, agent credentials, policy integrity, approval integrity, mock state and audit metadata. Boundaries: untrusted caller → HTTP schema/authentication; human role → management endpoints; agent scope → policy evaluation; decision → mock mutation; application → database owner. Assume local host/database administrators are trusted and can inspect process memory and storage. Do not use employer credentials or connect real infrastructure.

| Threat | Implemented control | Residual risk |
|---|---|---|
| Agent impersonation / identity substitution | Random 256-bit bearer token stored as SHA-256; body identity must match authenticated agent | A stolen agent token carries its scopes until revoked; no token expiry/rotation UI |
| Password disclosure | Argon2id password hashing; generated seed passwords; no hardcoded defaults | No MFA, recovery, password rotation UI or login rate limiting yet |
| Viewer approving actions | Server-side reviewer/administrator authorization | Administrator can also approve; strict separation of duties is not implemented |
| Approval alteration/replay | Exact normalized request fingerprint, policy version, TTL, serialized single consumption, persisted idempotency | Retention/cleanup must preserve deduplication guarantees in a future service |
| Race between publication and execution | Same serialized database transaction lock for publication/review/execution | Coarse lock limits throughput; PostgreSQL concurrency needs independent testing |
| Default allow / rule shadowing | Default deny; deny precedence; strict schema and canonical mock URI | Policy mistakes can still explicitly authorize undesired mock actions |
| Policy service failure | Evaluation failure becomes audited deny, including monitor mode | Total DB outage prevents storing its own outage event; safe HTTP 503 returned |
| Audit failure after mutation | Single transaction rolls back resource, approval and decision | Real external side effects would require a different dispatch/outbox design |
| Shell, SSRF, cloud access | Closed action vocabulary; fixed database-only executor; no URL fetching or shell entry point | Application/host compromise is outside this boundary |
| Audit leaks | Metadata allowlist; no free-form command/payload; validation errors omit inputs | Resource names and agent identifiers are metadata, not confidential labels in this demo |
| Audit tampering | No audit mutation endpoints; database triggers reject edits/deletes | Database owner can disable controls; not cryptographic or immutable storage |
| Denial of service | Bounded rule arrays, identifiers, pagination and normal request size limit | No distributed throttling, retention, session cleanup, or complete streamed-body limit at bare API; Nginx caps bodies |
| Browser token theft | Memory-only tokens, no localStorage, React escaping, CSP in packaged console | XSS/compromised browser can steal live credentials; local HTTP only |
| Direct resource access bypass | Explicitly documented application gateway boundary | Any caller with separate direct credentials can bypass the gateway |

## Direct-access bypass and future IAM

This prototype cannot stop an agent from using an independent connection to a resource. A future cloud pilot would remove direct write credentials from agents, grant only the gateway execution identity narrowly scoped resource permissions, and restrict invocation through authenticated private ingress. Native cloud IAM, resource policies, egress controls and workload identity would need to enforce that topology. That design requires cloud-specific analysis, independent security review, credential isolation and a transactional dispatch strategy. None of those controls is claimed here.

## Synthetic comparison with native controls

| Synthetic example | This prototype | Native IAM / approval workflow |
|---|---|---|
| Read catalog in mock-prod | Agent scope + explicit read policy | IAM read permission can enforce at the actual resource |
| Delete catalog in mock-prod | Application gateway denies; direct access could bypass | Resource-level explicit IAM deny can protect direct requests as well |
| Deploy revision 42 | Five-minute review bound to exact request and policy snapshot | CI/CD approval with scoped deployment identity can offer established operational controls |
| Inspect an agent decision | App records policy reason and correlation | Cloud audit records actual service calls; context differs |

No benchmark or evidence establishes superiority over native IAM or existing approval products. This is an educational functional prototype, not compliance certification or production-ready enforcement. An independent security review is required before any pilot.
