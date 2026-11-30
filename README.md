# CommerceOS

Owner-controlled commerce governance for agent-era businesses: policy, approvals and an auditable ledger, with a human always holding the final decision.

Status: prototype (2026-10). Not production-ready. Not independently security reviewed. No revenue claimed.

## The problem

Software agents are starting to propose and prepare commercial actions such as quotes, orders and payouts. Most teams have no controlled way to decide which of those actions an agent may take on its own and which need a person. CommerceOS is a foundation for that control layer.

## What it does today

Evidence labels: built = code in this repository; simulation = decisions computed with no money moved; draft = code present, status [unknown].

| Capability | Label |
| --- | --- |
| Owner-only API and dashboard with verified OIDC identity and a subject allowlist | built |
| Persistent proposals, policy and audit records (SQLite) | built |
| Policy evaluator with simulated decisions | simulation |
| Approval queue for human review | built |
| Ledger arithmetic | built |
| Revenue rails: USD/USDC/ETH collection, Stripe checkout and webhook crediting, on-chain payment watcher | draft, status [unknown] |
| Live financial execution | stated disabled; not yet verified against the revenue-rails code |

Design principle: automatic decisions are simulation only. Money movement requires explicit human approval.

## The CodexImmortal ecosystem

CodexImmortal is an independent builder's collection of public repositories on multi-agent AI systems, defensive tooling and agent-era commerce. Each repository stands alone and carries its own status and evidence labels. This section describes how they relate. Relationships are by documented interface only. No credentials, customer data or control plane is shared.

Evidence labels used across the ecosystem: specified, built, packaged, tested, simulation, unverified.

### Where CommerceOS sits

CommerceOS is the owner-side commerce governance layer: policy, approvals and a ledger. It does not sell directly to customers and does not run agents.

```text
Buyers and agents
        |
        v
Discovery and catalog (codeximmortal-mcp)
        | human-authorized checkout
        v
Commerce governance (CommerceOS, this repository)
        |
        v
Evidence and claims (Investor Hub)
```

This diagram shows the intended roles. It is not a verified integration. Today the mcp repository sends buyers to hosted checkout pages and does not call CommerceOS.

### Public repositories

| Repository | Role | Status |
| --- | --- | --- |
| codeximmortal-investor-hub | Public claims, evidence labels, a demo and a build-ledger reader | built; the CI check on the demo was failing at last check (2026-11-30) |
| codeximmortal-mcp | Product catalog and MCP server for agent discovery | built; payment execution through it is not verified |
| codeximmortal-commerceos | Owner governance, policy and ledger | prototype (this repository) |
| CodexImmortal-ImmortalOS | Heuristic simulator on abstract synthetic data | simulation; no scientific claims |
| codeximmortal-model-lab | Research scaffold and gateway code on synthetic fixtures | no model trained or benchmarked |
| codeximmortalagent | Agent code | [unknown] |

Other public repositories exist and are not described here. Private repositories are not listed.

### How the pieces are meant to connect (proposals)

- Catalog to governance: mcp purchase proposals reaching a CommerceOS approval queue, with a human approving every payment. Not built.
- Governance to evidence: approved decisions and ledger entries recorded as signed events that the Hub can display. Not built. It depends on signed-event work that is still open.
- Agents to governance: local agents proposing actions that CommerceOS evaluates under policy. Not built.

### Ground rules across the ecosystem

- Agents may propose. Humans approve signing, publishing, spending and email.
- No claim without a label, an owner and a link to evidence.
- Simulated figures are marked as simulated and kept apart from real events.
- Prices and valuations in any document are hypothetical arithmetic unless a source says otherwise.
- Security reports follow each repository's SECURITY.md.

### Ecosystem status

Several repositories are early-stage. Some are missing a LICENSE file, and some have open items on documentation and CI. That's listed here so reviewers see the real state and not a polished one.

## Roadmap (proposals, not commitments)

| Stage | Goal | Exit evidence |
| --- | --- | --- |
| 1 | Reconcile documentation with revenue_rails; confirm disabled-by-default execution | A test or config check proving live execution is off |
| 2 | Production-grade owner login: BFF session, CSRF, step-up authentication | External review |
| 3 | Test-mode payments end to end (Stripe test mode, then a test network) | Recorded test-run logs |
| 4 | Customer-facing flows behind an explicit human approval gate | Separate review and sign-off |

Dates are [unknown].

## Controls

- Owner-only access with a verified OIDC subject. No valid identity means no data access.
- Short-lived tokens held in browser memory only.
- Policy is product configuration. It does not bypass any payment provider's rules.
- Deposit addresses in the draft rails are watch-only. The server holds no private keys.
- Live execution and mainnet rollout are gated by human approval.

## Not implemented

- Production login and MFA enforcement
- Public storefront
- Wallet signing and an NFT contract
- Bank or provider integration in the main application
- Real ledger reconciliation and refunds
- Multi-user tenancy and distributed rate limits
- Cryptographic external audit anchoring

## Known documentation conflict

An earlier version of this README listed provider integration as not implemented. The revenue_rails package contains Stripe and on-chain payment code. Its operating status is [unknown] and is under review. Do not enable it with real credentials.

## Quick start (local development)

Requires Python 3.12.

1. `pip install -r requirements.txt`
2. Set the variables from `.env.example` in your process. The app does not auto-load `.env`.
3. `uvicorn commerceos.api:app --host 127.0.0.1 --port 8000`, then open `/admin`.

Use a dedicated OIDC application with authorization code plus PKCE and MFA. `OWNER_SUBJECT` is that application's verified subject, not a username or email.

Tests: `python -m unittest discover -s tests -v` and `pytest tests_api -q`. CI runs both.

## Hosting

`render.yaml` is an opt-in template with `autoDeploy: false`. No deployment is claimed. It uses a paid disk for SQLite and supports a single instance. A multi-instance setup would need Postgres.

## For investors and partners

- Financial figures, traction and market sizing are not provided here: [unknown].
- Any valuation discussion is hypothetical arithmetic and is not part of this repository.
- This README is not an offer or solicitation. Product descriptions are statements by the maintainer and not independent evidence.
- Verify claims through the linked tests, CI runs and releases.

## Security and license

See [SECURITY.md](SECURITY.md). License: proprietary, source available for viewing only. See [LICENSE](LICENSE). Commercial use requires a written agreement. Contact: [unknown].
