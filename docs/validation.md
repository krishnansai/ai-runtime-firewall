# Validation report

Date: 2026-12-04. Local Linux host, Python 3.12.3, Node 22.23.0. Source is a new repository at `/home/krishnansai/Documents/ai-runtime-firewall`; no existing application files were replaced. The original project specification remains unchanged.

## Milestone results

1. **Schema, scaffold, policy engine:** `PYTHONPATH=backend .venv/bin/pytest backend/tests/test_policy.py -q` → **5 passed**. Default deny, precedence and canonical identifier validation.
2. **Gateway, authentication, approvals and audit:** initial complete suite → **22 passed**. Additional concurrency, scope and session lifecycle coverage expanded the suite.
3. **Final backend:** `PYTHONPATH=backend .venv/bin/pytest backend/tests -q` → **25 passed in 16.72 seconds**, with SQLite foreign-key enforcement and the frozen migration. One upstream deprecation warning: Starlette recommends moving its TestClient from httpx to httpx2; current tests pass. No warning was suppressed.
4. **Frontend:** `npm run build --prefix frontend` → **passed** (TypeScript compilation and Vite production build, 26 transformed modules).
5. **Browser acceptance:** `npm run test:e2e --prefix frontend` → **3 Chromium tests passed**. Covers permitted read, enforced production deletion denial, exact deployment approval and replay, resource state, audit dialog, mobile width/viewer controls/logout, policy draft dry-run and monitor-mode secret redaction.
6. **Dependency consistency:** `.venv/bin/pip check` → **no broken requirements**. Final `npm ci --prefix frontend` → **0 known npm vulnerabilities reported**. This is not a full supply-chain/security assessment. Backend dependencies were updated and then pinned before final tests.
7. **Database and API artifacts:** local Alembic migration + seed succeeded; OpenAPI export succeeded; PostgreSQL migration SQL generated successfully offline. PostgreSQL runtime and Compose were **not tested** because this machine lacks the Compose plugin (`docker: unknown command: docker compose`).

## Safety behaviors exercised

- Deny precedence over approval and allow; unknown action and malformed resource rejection.
- Agent identity binding, exact credential scopes, viewer rejection on admin/reviewer endpoints, revoked credentials and expired human session.
- Permitted reads and denied mock production deletion without resource mutation.
- Single-use approval, exact request fingerprint, altered replay rejection, expiration, rejection, policy-version invalidation and mode toggling.
- Eight concurrent exact requests execute once; eight concurrent approved requests consume one approval once.
- Policy evaluation exception produces audited deny even in monitor mode.
- Audit failure **after a synthetic modification** returns 503 and rolls back the modified resource and decision.
- SQL UPDATE/DELETE of events rejected by append-only triggers.
- Secret values/credentials excluded from audit; validation response does not echo unknown secret input.
- Monitor does not bypass credential scope and labels hypothetical policy blocks; policy dry-run has no execution.

## Latency measurement

Command: `PYTHONPATH=backend .venv/bin/python scripts/benchmark.py`.

Measured 200 distinct allowed reads after 20 warmups, concurrency 1, three policy rules, temporary SQLite file with transaction commit. FastAPI TestClient runs the complete local application request path in-process, without TCP/TLS. Shared development host; CPU scheduling and other host load were not isolated. Values are observations, not a throughput benchmark or production guarantee.

| Measurement | Median | p95 | Maximum |
|---|---:|---:|---:|
| Complete in-process gateway request incl. commit | 15.281 ms | 18.951 ms | 58.826 ms |
| Internal decision timer, excluding commit/transport | 3.300 ms | 4.889 ms | 7.127 ms |

Raw conditions and timestamp: [benchmark.json](benchmark.json). A prior dependency-version run measured 14.292/17.425 ms median/p95; the table uses the later run after the framework update.

## Environment issues and fixes

- The sandbox blocked dependency-registry DNS and Chromium download DNS. Approved downloads outside the sandbox completed.
- FastAPI TestClient stalled in its event-loop thread inside the sandbox; the same suite passed outside it. The initial stalled run is not counted as a pass.
- Playwright's disposable API server could not bind loopback inside the sandbox; running outside it resolved this restriction.
- An interrupted npm download left partial packages. `npm ci` restored the exact lockfile installation.
- Initial browser tests had two dropdown locator timeouts. Selecting dropdowns by accessible combobox role corrected the test selectors; all workflows then passed.
- npm identified Vite advisories in the initial scaffold version. Vite was pinned to 6.4.6, after which npm reported zero known vulnerabilities.
- Chromium uses Playwright's Ubuntu 24.04 fallback build for this host; browser tests passed. Only Chromium was exercised.

## Files and commands

New deliverables include backend source/tests/migration, frontend source/Playwright tests, pinned Python and npm dependencies, Compose and Dockerfiles, local seed/run/benchmark/export scripts, `.env.example`, README, architecture diagram/schema, threat model, backlog, OpenAPI JSON, PostgreSQL DDL, this report and desktop/mobile screenshots. No credentials or database files are included in version control; `.local/`, `.env`, virtualenv, generated DB and build/test caches are ignored.

Setup commands executed: `git init`, `python3 -m venv .venv`, Python dependency installs and `pip freeze`, `npm install`/`npm ci`, `alembic upgrade head`, explicit `python -m app.seed`, `playwright install chromium`. Verification commands are listed with results above. `git diff --check` reported no whitespace errors. No commits, public deployments, cloud connections, accounts or external messages were created.

## Remaining validation boundary

This is a working **mock-only prototype**. PostgreSQL execution/concurrency, Docker image builds/Compose startup, cross-browser accessibility, load/soak testing and independent security review remain outstanding. See [backlog](backlog.md) for priorities. The local app is installed and seeded; launch it with `./scripts/dev.sh` as documented in the README.
