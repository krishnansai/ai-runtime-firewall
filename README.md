# AI Runtime Firewall

Private, functional application-level gateway for **synthetic agent actions only**. FastAPI + SQLAlchemy backend, React + TypeScript console, versioned policies, exact-request approvals and append-only audit events. No shell execution, real cloud integrations or Docker socket access. **Not production-ready.**

Project created from `../AI_Runtime_Firewall_Codex.md`; the source document and unrelated files are unchanged.

## Start locally (recommended on this machine)

Requirements: Python 3.12, Node 22, npm. SQLite is built into Python; no external database service is needed. Dependencies require package downloads during setup; the running app makes no external service calls.

```bash
cd /home/krishnansai/Documents/ai-runtime-firewall
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
npm ci --prefix frontend
.venv/bin/alembic -c backend/alembic.ini upgrade head
mkdir -p .local
chmod 700 .local
# First initialization only: generated passwords and agent credential are shown once.
umask 077
PYTHONPATH=backend .venv/bin/python -m app.seed > .local/demo-credentials.json
./scripts/dev.sh
```

Open **http://127.0.0.1:5173**. Read `.local/demo-credentials.json` locally and sign in as `administrator`, `reviewer` or `viewer` with its generated password. The simulator needs the separate generated `demo-agent` credential. Credentials are not committed; the local credential file has owner-only permissions. Reloading the browser signs out because tokens are held in memory only. Stop the local servers with Ctrl+C.

**This workspace is already installed, migrated and seeded.** Use `./scripts/dev.sh` directly. Do not overwrite the existing credential file by redirecting a second seed: re-running seed preserves existing accounts and only prints newly created credentials. No fixed default password exists.

API health: http://127.0.0.1:8000/api/health. Offline generated API documentation: http://127.0.0.1:8000/docs. OpenAPI JSON: http://127.0.0.1:8000/openapi.json and [docs/openapi.json](docs/openapi.json).

## Docker Compose / PostgreSQL

Requires Docker Engine **and the Compose v2 plugin**. The plugin is absent on the build machine, so this path is provided but not runtime-validated here. No Docker socket is mounted. Published ports bind to loopback; the database is private to the Compose network.

```bash
cp .env.example .env
# Replace POSTGRES_PASSWORD with a random URL-safe local value (letters/digits/-/_).
# Generate one with: python3 -c 'import secrets; print(secrets.token_urlsafe(32))'
docker compose up --build -d
# Run once and save the generated local passwords securely:
docker compose exec api python -m app.seed
```

Console: http://127.0.0.1:8080. API: http://127.0.0.1:8000. `docker compose down` stops containers and preserves the database volume. `migrate` applies the Alembic migration before the API starts; the health endpoint reports initialization required until seed has run. Do not use `down -v` unless intentionally deleting all demo state. `.env.example` contains a placeholder, not a usable production credential.

## Acceptance walkthrough

1. Sign in as administrator, open **Simulator**, enter the seeded agent credential. Leave `mock-prod`, `read resource`, and `mock://mock-prod/service/catalog`. Submit. Outcome is `allow`; result is a synthetic value.
2. Choose **delete resource** and submit a new request. Outcome is `deny`; Overview still shows the mock-prod catalog active.
3. Choose **deploy change**, revision `42`, and submit. Outcome is `approval_required`. Open **Approvals**, inspect the exact request, and approve. Administrators may review in this prototype; a separate reviewer account can also review from another browser session. Return to Simulator and **Retry exact request**. It executes once. Repeat: `deduplicated: true`, without another execution.
4. Use the automated backend tests below for unknown actions, malformed resources, unauthorized reviewers, expired approvals, altered request IDs/payloads, concurrent retries, revocation, and policy changes. The viewer UI hides review actions; the API enforces authorization independently.
5. Tests inject a synthetic policy-engine exception and an audit failure. Policy outage produces an audited deny. Audit failure returns 503 and rolls back the resource mutation and decision. Fault controls are deliberately not exposed as API endpoints.
6. Open **Policies**, set **Monitor only**. Submit **access secret** in Simulator: default deny is labeled `would_deny`, mock execution occurs, and the value is `[REDACTED]`. Credential scopes and dependency failures are still enforced. Return to enforcement mode afterward.
7. Inspect **Audit log** and decision details. Filter by agent/resource/outcome or request ID. Policy editor supports exact resource rules, version checks and policy-only dry-runs through the simulator. No dry-run mutates resources.

Approvals expire after five minutes. Policies or mode changes invalidate pending approvals. A new policy context requires a fresh request ID. A denied exact replay returns the recorded deny. In monitor mode a delete really deletes the **mock row state**; use the harmless secret-access example if preserving the seeded resources matters. Seed never restores existing resources automatically.

## Tests and build

Run from the project root:

```bash
PYTHONPATH=backend .venv/bin/pytest backend/tests -q
npm run build --prefix frontend
frontend/node_modules/.bin/playwright install chromium
npm run test:e2e --prefix frontend
PYTHONPATH=backend .venv/bin/python scripts/benchmark.py
PYTHONPATH=backend .venv/bin/python scripts/export_openapi.py
```

Browser tests launch their own disposable SQLite database and servers on `127.0.0.1:8011` and `127.0.0.1:4175`. They do not modify the interactive demo database. Test screenshots are written to `frontend/test-results/`. On restrictive execution sandboxes, Python event-loop wakeups and browser/local listening ports may require running tests outside the sandbox.

[Validation results](docs/validation.md) record actual commands, counts, latency and limitations. [Benchmark raw data](docs/benchmark.json) includes platform, warmup and transport conditions. The UI's per-decision time excludes transaction commit/HTTP overhead; the benchmark separately measures end-to-end in-process gateway latency. Neither is a production SLA.

## Project map

- `backend/app/`: API, authentication, strict schemas, deterministic engine, mock executor, database models and seed command.
- `backend/migrations/`: frozen initial database migration with audit mutation triggers.
- `backend/tests/`: policy/schema and gateway acceptance tests.
- `frontend/src/`: responsive console and agent simulator.
- `frontend/tests/`: Playwright browser workflows.
- `scripts/`: local runner, isolated E2E server, benchmark, OpenAPI export.
- `compose.yaml`, Dockerfiles, `.env.example`: local container setup.
- [Architecture and database schema](docs/architecture.md), [threat model and IAM comparison](docs/threat-model.md), [known limitations and backlog](docs/backlog.md).

All human endpoints require expiring bearer sessions; `/api/decisions` POST requires an active agent credential. Viewer can inspect and dry-run; reviewer can also approve/reject; administrator can manage agents, policies and mode, and review. Health, login and API documentation are unauthenticated. Agent registration returns a credential once; revocation disables it.

The gateway cannot prevent direct access made with independent resource credentials. Future real enforcement would require resource-side IAM constraints, private ingress, workload identity and independent security review. See the threat model for a synthetic comparison with native IAM and approval workflows; no superiority claim is made.

Implementation references: [FastAPI security documentation](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/) and [SQLAlchemy transaction documentation](https://docs.sqlalchemy.org/en/20/orm/session_transaction.html). This app uses opaque database-backed sessions rather than JWTs.
