# Product hypothesis and market landscape

Reviewed 2026-12-04 against the vendors' public documentation linked below. Product capabilities and packaging can change; descriptions here are short, attributed summaries, not a full competitive analysis.

## Problem

Agent tool calls can cause real changes when the agent receives credentials or capabilities that permit those changes. A policy or approval UI alone does not guarantee enforcement: if an agent can reach the tool or resource directly, it can bypass an application gateway. The key engineering question is where authorization can be enforced on every path, including command-line tools and direct API calls.

## Proposed direction

Explore a gateway that authenticates agent/tool identity, authorizes structured actions against resource/environment policies, pauses selected operations for exact-request human approval, and records the decision and execution outcome. Future adapters might cover MCP and provider-specific tool interfaces. An isolated runner and downstream IAM should remove direct credentials and access paths. These are proposed requirements; the repository currently contains only an application API and simulated executor.

## Existing public product descriptions

- **Docker MCP Gateway** documents centralized orchestration of MCP tools and containerized MCP servers: [Docker docs](https://docs.docker.com/ai/mcp-catalog-and-toolkit/mcp-gateway/).
- **Cisco AI Defense** describes runtime guardrails for AI applications and agentic/MCP environments: [Cisco product page](https://www.cisco.com/c/en/us/products/security/ai-defense.html).
- **Check Point AI Guard Agent Behavior Defense** describes screening agent behavior and whether tool calls are allowed: [product documentation](https://docs.lakera.ai/docs/agent-behavior-defense).
- **Noma AI-DR** describes runtime agent monitoring and policy enforcement across environments: [Noma product page](https://noma.security/platform/runtime-protection/).
- **Native cloud IAM and CI/CD approvals** remain relevant alternatives because they can enforce authorization at the actual resource/deployment boundary.

This list is illustrative and does not establish feature parity, implementation details, pricing, or relative effectiveness. Confirm current capabilities with vendors before a procurement or competitive decision.

## What the code can substantiate

The local synthetic workflow authenticates scoped agent credentials; validates canonical mock URIs; applies versioned rules with deny precedence and default deny; requires approval for seeded deployments; binds approval to one validated request and policy version; deduplicates exact retries; mutates only a local mock resource; and stores redacted audit records transactionally. Browser and backend test counts in `docs/validation.md` are project-run results. They do not prove performance or security on real agents or infrastructure.

## Differentiation remains unproven

No basis currently exists for saying the product is “completely different” from these products. A defensible position may emerge if isolated testing demonstrates a valuable combination: one consistent authorization and approval path across multiple agent protocols; direct-access denial enforced outside the agent; transparent exact-operation approvals; and usable audit evidence tied to resulting operations. Each item needs an implemented test and an independently reviewable result. Compare with existing MCP gateways, runtime security products, native IAM and approval workflows before making uniqueness or superiority claims.

## Proposed evaluation questions

1. Which agent surfaces expose a supported tool adapter or MCP integration, and what remains outside it?
2. Can sandbox policy prevent shell, network, credential and direct API bypass while preserving safe reads?
3. Can the gateway distinguish harmless from sensitive writes without relying on fragile command-string matching?
4. Does an approval bind caller identity, normalized operation, target, policy snapshot, expiry and execution result?
5. How do bypass resistance, missed/false blocks, latency, audit completeness and operator effort compare with native controls and available gateways?

No real Codex, Claude Code or Gemini CLI integration, Kubernetes adapter, AWS adapter, competitor benchmark or external infrastructure test is implemented in this repository today.
