# Owner-console reconciliation package v0.3.1 (regenerated)

New reconstruction, not a byte-identical recovery of the prior ZIP. No CI registry ID or certification. No repository write, deployment, payment, or Copilot job was performed to generate this package.

Main baseline: 8f33aa23170fcd30a6a75110a1e721768530249a.
Owner source: a1e6218e81bba27c53c0741b7646c872c9b29b93.

## Usage
Both revisions must already exist in your local Git object database. No network fetch is performed. Extract outside your repo; use a clean working tree. The builder accepts pinned main, or a descendant whose net changes are limited to tools/owner-reconciliation-v0-3/. This permits committing this package before applying it. Baseline runtime files must still match pinned main exactly.

python reconcile_owner.py --repo /path/to/commerceos
python reconcile_owner.py --repo /path/to/commerceos --apply

Dry-run is default. All transformations and Python syntax checks precede file writes. A filesystem error during writes can still leave a partial overlay; review/backup first. No branch, commit, push, merge, environment change or deployment is made by the builder.

From the target repo, in a dedicated virtual environment:
python -m pip install -r requirements-owner.txt
python scripts/run_owner_reconciliation_tests.py
node --check admin/app.js
git diff --check

## Scope
Port Google owner sign-in and session implementation from the pinned owner commit. Preserve main contracts/, products/, agent-store/, policy behavior and render.yaml. Session auth replaces bearer auth intentionally. Migrate old bearer test intents to missing-config, missing-session and wrong-owner-session checks. Add local RSA signature tests and governance/API regressions.

Logout returns 204 and the UI checks it. Count actual body bytes for admin mutations and logout. Apply security headers on rejection responses. Move audit SQL into Store.records_page while preserving Store.records. Explicitly run core, nested contracts, owner/core, HTTP and vendor extractor suites. Pin jsonschema test dependency.

This package's overlay is a template, not an independently runnable application. The builder obtains the remaining owner files from Git. A commit under tools/ alone does not activate owner login or the staged CI workflow; application of the builder and a separately reviewed runtime commit are required.

## Identity configuration
GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REDIRECT_URI, OWNER_GOOGLE_SUB, PUBLIC_ORIGIN, COMMERCEOS_DB. Exact HTTPS callback required: PUBLIC_ORIGIN + /auth/google/callback. Secure cookies require HTTPS. Old bearer variables do not configure session login. No secret values included. MFA is not enforced.

## Evidence limits
See BUILD_RESULTS.json and logs for newly executed results. Dependency-free middleware tests and synthetic builder transformations are executed separately. Synthetic transformation tests are not a repository integration run. Full core, original owner, contract, vendor, FastAPI/JWT/browser and provider suites remain unexecuted here unless explicitly recorded otherwise. The combined runner is ready for local/CI execution, records all exit codes, and fails on missing required suites or failed commands. Passing middleware tests are not production readiness.

## Remaining gates
Real Google and browser tests; callback failure/PKCE transport coverage; auth-event retention; ingress timeouts and rate controls; versioned auth migrations; MFA/step-up requirements; backup/restore; separate commerce/payment runtime; owner review. Middleware bounds body bytes, not slow-client duration. Actions use version tags, not immutable reviewed commit SHAs. render-owner.yaml remains a proposed paid template, never executed. Earlier README/docs describe historical bearer auth; this document supersedes their login instructions for the overlay.

## Correction
303 normally redirects POST to GET. The previous review did not establish a redirect-method logout bug. Returning 204 is a simplification, not evidence of an observed outage.
