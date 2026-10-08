# CommerceOS Owner Console v0.2 — local integration overlay
Built here, no Copilot. Prototype, not production-certified. Not pushed/deployed at generation.
This overlay targets existing commerceos repo (root policy.py/store.py retained). It replaces commerceos/auth.py, api.py and admin UI; adds auth_core and tests. agent-store is untouched.

## Install
Back up current repo, inspect overlay diff, then copy files at root. Existing root requirements.txt already supplies FastAPI, PyJWT[crypto], httpx and pytest. requirements-owner.txt includes it. Install dependencies, then run:
python -m unittest discover -s tests_owner -v
python -m pytest tests_owner_api -q
python -m unittest discover -s tests -v
Old tests_api/test_auth.py expects bearer behavior and must be retired/replaced; the new API tests supersede it. Included CI replacement runs tests_owner_api instead of the superseded bearer tests. No claim CI has run remotely. Actions use version tags; pin reviewed commit SHAs before hardened production use.
Start: uvicorn commerceos.api:app --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers. HTTPS reverse proxy required, even local, since Secure __Host cookies are used. Production origin must exactly match Google callback configuration.

## Implemented
Google auth code + PKCE S256, browser-bound state and nonce, verified ID token via PyJWT, configured stable owner subject, opaque hashed session IDs, 15m idle/1h absolute expiration, session rotation/revocation, SQLite bounded global login-rate counters, CSRF+Origin checks, protected admin HTML/assets, typed policy editor and review, proposal decisions (never funds), paginated audit/CSV with formula-safe values, config presence only. Owner crypto data remains Not connected. Simulator freeze is local, NOT Agent Store freeze. Global auth limit can deny availability under attack; production gateway rate limits still needed.

## Owner credentials
Create dedicated Google Auth Platform Web client, openid email scopes, set callback to actual PUBLIC_ORIGIN/auth/google/callback. Configure env from .env.owner.example directly in Render/secret manager; files are not auto-loaded. OWNER_GOOGLE_SUB must be independently verified before access. scripts/verify_owner_sub.py consumes a user-supplied ID token locally via getpass and validates signature/issuer/audience; it does NOT obtain tokens or auto-enroll. Do not paste tokens/secrets into chat. For existing email owner, email alone is not sufficient. No Google Gmail or Calendar access.

## Deployment
render-owner.yaml is only a paid-plan template (compute + disk charge). Requires approval and actual hostname; do not use the example domain. One instance/worker with SQLite persistent disk/backups. Health only shows process readiness, not configured Google or disk durability. Public login page remains accessible; every private asset/API protected. Google login does not prove MFA; add passkey/2-Step Verification to account and do not claim verified app MFA. No live payments/payouts.

## Audit and logging
Auth events record categories/verified sub only, never provider payload/code/token. Existing simulation audit chain retained; auth event table is not cryptographically chained. DB admin can edit both. Disable Uvicorn access log and inspect/redact Render proxy request logs (callback queries can contain auth code/state). Auth rate rejected attempts lack separate events; extend if needed. DB cleanup needed for historical events.

## Tests / remaining
Dependency-free auth-core tests run locally; tests_owner_api written but NOT run here (FastAPI/PyJWT unavailable). Token signature/JWKS verification, real Google PKCE, browser cookies, access denial on live host, logout fetch behavior and Render persistence require tests. Mock token-signature/issuer/nonce/PKCE transport tests before production. No enforced server-side CPU deadlines, distributed rate limits, setup wizard, remote Agent Store operations, verified profit ledger, wallet or NFT controls. Package is a concrete integration build, not a claim dashboard production completion.
Rollback: restore backed-up auth/API/admin files. Revocation: run python -m scripts.revoke_owner_sessions against correct DB. Keep Google client secrets only in process secret storage; rotate in provider if exposed. Use .env.owner.example only, never real .env in git.
