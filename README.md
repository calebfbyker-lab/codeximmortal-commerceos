# CommerceOS — independent commercial foundation
Built 2026-10-07. Prototype, not production-ready. No War Lab module IDs, credentials, data or control plane. No existing doctrine is modified.

## Implemented
Owner-only API and dashboard, verified OIDC bearer token subject allowlist, SQLite persistent proposals/policy/audit records, policy evaluator, simulation decisions, approval queue, ledger arithmetic. All live financial execution is disabled. Automatic decisions are SIMULATION ONLY.

## Run
Python 3.12: `pip install -r requirements.txt`; configure environment from `.env.example` through your process (the app does not auto-load .env); `uvicorn commerceos.api:app --host 127.0.0.1 --port 8000`. Open `/admin`.
Configure a dedicated OIDC application with authorization-code + PKCE and MFA at the identity provider. OWNER_SUBJECT is that application's verified subject, not a username or email. Paste a short-lived API access token in the dashboard for this prototype: kept only in browser memory, never localStorage. Production needs a BFF/HttpOnly cookie session login, CSRF controls and step-up authentication. Do not publish until those controls and external review are complete.
`python -m unittest discover -s tests -v` runs dependency-free core tests. `pytest tests_api -q` requires installed backend dependencies. CI runs both.

## Explicitly not implemented
Production browser login/MFA enforcement, public storefront, on-chain payment verifier/indexer, NFT contract, wallet signing, bank/provider integration, real ledger reconciliation, refunds, multi-user tenancy, distributed rate limits, cryptographic external audit anchoring. No revenue claimed. Policy is new product configuration, not permission to bypass provider or project controls. Rendering the UI without valid owner identity grants no access to data.

## Persistence / hosting
Render deployment specification is an opt-in template, not an executed deployment. It uses a paid disk for SQLite, single API instance only. For multi-instance production migrate to Postgres with transactional locking. Existing services are not changed. Storefront hosting is out of scope; no GitHub Pages commerce deployment.
