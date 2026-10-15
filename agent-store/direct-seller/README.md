# CommerceOS Direct Seller 0.1.2
Reconstructed from this conversation, not byte-identical to the earlier ZIP. Local sandbox implementation candidate, NOT production-ready. No CI number assigned. Separate commercial authority from War Lab systems.

## Run
Node >=22.13 and Python >=3.10. Run npm install, npm run check, npm test. Run npm run keygen and configure environment using .env.example; do not commit secrets. Server does not auto-load .env. Use exported variables or node --env-file=.env --import tsx src/server.ts. Start with npm start, then run python examples/buyer.py in another terminal. Exact PUBLIC_ORIGIN host must match buyer URL. Only local HTTP and sandbox Stripe keys/profiles accepted.

Dependencies are unverified ranges; install, resolve API compatibility, audit and retain lockfile before testing payments. No lockfile is fabricated. mppx SDK integration is uncompiled. Buyer helper makes free local quotes and observes 402; no JWS verification or payment. Do not mistake smoke tests for purchase verification.

## Rebuild ZIP
From this directory run python build_zip.py. The builder uses an explicit source allowlist, rejects symlinks, excludes secrets/databases/node_modules and produces output/commerceos_direct_seller_rebuilt.zip with a generated source manifest and checksum sidecar. ZIP metadata and entry ordering are fixed. Reproducibility applies to the same source bytes and compatible Python/zlib environment, not the earlier chat archive.

## Outputs
Product ZIP includes schema/sample, Node validator, package.json, README and SHA-256 manifest. Buyer installs dependencies then npm test. Fixed USD 1.00 sandbox price is a hypothesis, not demand or approved live pricing. No arbitrary code, URLs, refs, regex or nested schemas.

## Blockers
Explicit supported payment-challenge/order binding, provider idempotency and unique settlement reference extraction are NOT implemented. A URL containing an order ID is not cryptographic binding. SDK receipt headers are retained, not reconciled. Ambiguous payments remain payment_uncertain; no automatic recharge or operator recovery endpoint. MCP tokens are sandbox tool arguments and may be visible in model traces; production needs authenticated scopes. No retention cleanup, production tenant integration, webhooks, refunds, encrypted storage or restore tests. Do not expose publicly or collect live money. No deployment, payment or financial activation is authorized by this commit.
