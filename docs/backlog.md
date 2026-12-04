# Known limitations and prioritized backlog

## P0 — before any pilot

- Independent security and threat-model review; test direct-access bypass assumptions.
- Separate migration owner and least-privilege runtime PostgreSQL roles; prevent audit mutation with GRANTs in addition to triggers.
- PostgreSQL integration, concurrency and outage tests in CI. Compose has not been run on this machine because the Compose plugin is missing.
- Auth throttling, account lifecycle, password reset, MFA/SSO, strict separation of reviewer and requester duties; expiring/rotatable agent credentials.
- TLS/private ingress, full body-size enforcement, global exception/telemetry policy and hardened container image scans.

## P1 — operational robustness

- Replace the coarse global transaction lock only with proven concurrency semantics.
- Database backup/recovery tests, retention and immutable external audit export; monitor audit availability independently.
- Real executor design, process isolation and durable dispatch/outbox reconciliation before integrating any external system. Current executor is only a capability-limited in-process mock.
- Distributed rate limits, session cleanup, decision retention strategy that preserves replay protection.
- Expand OpenAPI typed response models, property-based policy tests, accessibility audit, and browser matrix.
- Structured audit of authentication/validation rejection attempts with independently rate-limited metadata. Current invalid schema/auth failures return safe errors but are not persisted as decisions.

## P2 — console and ergonomics

- Visual rule builder, policy diff and rollback-as-new-version.
- Server-side dashboard aggregations and pagination UI; current console reports latest 100 decisions/events and 200 approvals, not all-time totals.
- Persistent redacted simulator history, resource lifecycle fixtures, better revocation confirmation and agent scope editor.
- Approval cancellation and push updates. Queue expiry is computed on read; no background cleanup job.

Docker images and language dependencies are version-pinned, not image-digest pinned or supply-chain attested. The app has not undergone a penetration test, load test or production security assessment. Local latency results are narrow in-process SQLite observations, not a service SLA.


## Phase 2 — prove integration and enforcement before product expansion

1. Threat-model and source-review the current gateway; write explicit security invariants and bypass tests.
2. Prototype an MCP-facing adapter over the existing decision service using synthetic tools. Document the trust boundary and tool identity.
3. Run one coding agent in a disposable isolated environment. Remove direct resource credentials and test denied shell/network/API bypass paths. Keep the first adapter read-only until the boundary is independently verified.
4. Demonstrate allowed, denied and approval-required operations end-to-end, then inject gateway, audit and approval outages. Record requests, effects, screenshots and local measurements.
5. Compare the evidence with Docker MCP Gateway, Cisco AI Defense, Check Point AI Guard, Noma AI-DR and native IAM/approval patterns. Avoid uniqueness/superiority claims unless comparative tests support them.
6. Only after one path is sound, assess Claude Code, Gemini CLI, broader MCP, Kubernetes and AWS adapters.
