# Code and service map

Existing: admin/, agent-store/, commerceos/api.py, auth.py, policy.py, store.py, products/, tests/, tests_api/, docs/, render.yaml. New target namespaces: storefront/, customer-portal/, commerceos/identity/, catalog/, orders/, payments/, entitlements/, fulfillment/, operations/, readiness/, audit/; workers/, migrations/, contracts/, infra/. These are proposed placement, not newly implemented runtime directories.

Existing /api/admin/* stays owner-only. Proposed public /v1/catalog and /v1/offers/{id}. Proposed customer /v1/checkout, /orders, /entitlements, /jobs and authorized artifact routes. Proposed provider webhook /v1/webhooks/stripe uses raw-body signature verification. Proposed owner readiness and financial routes use server-side owner auth. All customer lookups derive identity from verified backend principal, never body customer_id alone.

The architecture branch is documentation/contracts/tests only; never replace api.py/auth.py/policy.py/store.py here. Changes to owner-console branch require separate comparison/review. Separate test/live secrets and storage. No secrets in browser or Git. App worker has no repository write token. Authenticated private assets must be tested, not assumed from hostname separation.
