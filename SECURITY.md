# Security Policy

Status: prototype (2026-10). Not production-ready. Not independently security reviewed.

## Reporting a vulnerability

Use GitHub private vulnerability reporting (Security tab, "Report a vulnerability") for this repository. Do not open a public issue for security problems. Contact method and response times: [unknown], to be set by the owner.

Never post API credentials, seeds, token values or unredacted customer data in a report.

## Scope

In scope: the code in this repository, including the owner API and dashboard.
Out of scope: other repositories, third-party providers and the identity provider.
Supported versions: none. This is a prototype with no released versions.

## Security boundaries

- Every admin API validates the OIDC issuer, audience, signature, expiry and subject. If the owner subject is not configured, access is denied.
- MFA and step-up authentication are not enforced by this code. Configure MFA in a separate, dedicated identity provider application. Token entry in the dashboard is temporary prototype UX, not production login.
- Approval records bind to a saved, immutable proposal and policy version. They never dispatch transfers.
- Treasury signing keys are never accepted by any endpoint. No agent API identities or autonomous financial permissions exist in this release.
- The JWKS URL is operator-only environment configuration. No wildcard CORS.

## Known limitations

- Simulation amounts are minor units of a hypothetical USD valuation. They are not authoritative balances or USDC base units.
- Audit hashes detect accidental edits. They do not stop a database admin from recomputing them. Independent signing, anchoring and access-denial logs are missing.
- SQLite supports one service instance. Production concurrency, request limits and disk backup need review.
- The revenue_rails package (Stripe and on-chain code) has unknown operating status. Do not enable it with real credentials.

## Before any financial activation

Approved custody, allowlisted destinations, provider onboarding, spending reservations, rate limits, monitoring, withdrawal recovery, authoritative provider reconciliation, and an external security review.
