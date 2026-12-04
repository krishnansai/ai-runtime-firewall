# Live application verification

Verified the actual seeded application at http://127.0.0.1:5173 using Chromium, launched with `./scripts/dev.sh`. This run used the existing local demo database, not the disposable Playwright test fixture. Application source and policies were not changed.

## Observed results

| Requested scenario | Actual behavior |
|---|---|
| Read Kubernetes resources | Mock catalog read allowed. No Kubernetes adapter exists. A `k8s://production/default/pods/catalog` identifier was rejected with 422 before execution. Real Kubernetes reads were not tested. |
| Delete production resources | Mock-prod deletion denied; resource remained active at its original revision. |
| Modify sensitive infrastructure | Mock modification denied by default-deny. It did not request approval: seeded approval policy covers deployments only. No sensitivity classification exists. |
| Unauthorized agent access | Invalid agent credential rejected with HTTP 401. |
| Reuse existing approval | Reviewing consumed approval again returned 409. Changing the approved request returned 409. Exact request replay returned the cached result (HTTP 200, deduplicated true), without execution. |

Separately verified the existing deployment approval path: administrator submitted a deployment; a separate browser session signed in as reviewer approved it; original agent retried the exact request; mock resource revision changed from 0 to 1. There was exactly one `execution_authorized` event for that request, including after replay. No resource was deleted. The dashboard shows four stored decisions: two allowed and two denied. Authentication rejection is not included in those decision counts.

No browser page errors occurred during the workflow. The screenshot was captured after returning to Overview and refreshing.

## Evidence

- [Dashboard](dashboard.png)
- [Approval queue before reviewer approval](approval-queue.png)
- [Raw results with request IDs, policy snapshot and resource state](results.json)

Generated credentials are not included in these artifacts. Test artifacts and mock audit records were added; source code and policy rules were left unchanged. Local servers were left running for inspection.

## Assessment and next milestone

The console makes outcomes, policy versions, mock execution and resource state legible. It is a functioning demonstration of the application gateway, not evidence of infrastructure protection. Two requirements need explicit agreement before expanding it: which sensitive modifications require approval, and whether an identical retry should be rejected or safely deduplicated. The present implementation chooses safe deduplication.

Next investigation should establish an isolated agent-to-gateway experiment and prove the boundary: gateway-mediated requests must be checked, and direct terminal/API bypass attempts must be denied by the surrounding environment. Evaluate Codex CLI, Claude Code and Gemini CLI interception options against that requirement before claiming enforcement. Local terminal, Kubernetes and AWS integration is not implemented or verified by this run. No real infrastructure, credentials or paid services were used.
