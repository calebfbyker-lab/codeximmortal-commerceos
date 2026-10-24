# Revenue rails — USD / USDC / ETH collection

Draft package implementing the `orders` / `payments` target namespaces from the commerceos architecture map. PostgreSQL-backed; the SQLite governance core and owner API are unchanged.

## Components

| File | Role |
|---|---|
| `migrations/` | Versioned Postgres schema (`001_init` base, `002_offers_quotes` quote lifecycle + price history), applied transactionally via `migrations/apply.py` |
| `ledger.py` | `credit_payment()` — single idempotent credit path for both rails, treasury mirror, reorg reversals, sets `orders.paid_at` |
| `customer.py` | Fail-closed customer OIDC bearer verification on a separate dedicated IdP application |
| `stripe_api.py` | Customer-authenticated checkout and quotes, offer-priced, order-bound webhook crediting |
| `evm_watcher.py` | RPC poller: USDC Transfer logs + native ETH sends, confirmation-gated, reorg-aware |
| `tests_pg/` | Integration suite — see below |

## Pricing authority

Offers are the only price authority. Checkout and quote requests carry `offer_id` only; amount, account identity and order linkage are resolved server-side from the verified customer subject. One offer row per payable asset — a USD offer and a USDC offer for the same product are separate rows; amounts are never mixed across assets. Price changes are captured in `offer_price_history` by trigger; set `app.actor` in the session making catalog changes so history records the responsible principal. Retired offers stay in the table so historical orders keep their reference.

## Customer identity

`customer.py` mirrors the owner auth design: 503 when the customer IdP is unconfigured, 401 without or with an invalid token, verified `sub` mapped to `accounts.external_subject` (created on first checkout, race-safe upsert). Deposit-address issuance for on-chain quotes is intentionally unavailable pending custody configuration per the architecture decision record.

## Postgres integration tests

`tests_pg/` contains the integration suite. `test_runner_mock.py` runs everywhere — it validates the migration runner's transactional contract (ordering, atomic ledger inserts, idempotency) against a fake connection and executes in CI. The migration and ledger tests need a live Postgres and skip when `asyncpg` is unavailable or `REVENUE_PG_DSN` is unset. Run the full suite against a disposable container from the repo root:

    bash revenue_rails/tests_pg/run_pg_tests.sh

Coverage: migration apply/idempotency, object inventory, the `offer_price_history` trigger, FK enforcement; `credit_payment()` idempotency + double-entry + `paid_at`; the SQLite governance mirror including duplicate-ref rejection and fail-closed `treasury()`; reorg reversal and canonical-fork re-credit.

## Idempotency model

1. `UNIQUE (rail, provider_ref)` on `payments`; `credit_payment()` locks the row and returns `duplicate` without posting entries.
2. Stripe `provider_ref` = the `payment_intent` id; on-chain = `txhash:logindex` or `txhash:native`.
3. Webhook credits are parameterized from the stored order; Stripe event amounts are asserted against `orders.amount_base` and mismatches are skipped, never credited.
4. Reorgs post reversal entries and mark payments `reorg_failed`; canonical-fork reappearances re-credit.

## Treasury reconciliation (commerceos mirror)

`Ledger` optionally takes a `governance_db` path (the commerceos SQLite file, `COMMERCEOS_DB`). Every confirmed rail credit is mirrored into `balance_events` as a `kind='credit'` row keyed by `rail:provider_ref` (unique index), so replays cannot double-mirror. Treasury balance in commerceos = latest `attestation` + sum of credits after it (`Store.treasury(asset, chain)`). Same-host/disk only: if the rails run as a separate service from the commerceos API, move mirroring to an authenticated internal call or shared database. Reorg reversals are not auto-mirrored: surface `payments.reorg_failed` and true-up with a new owner attestation.

## Setup

```
export REVENUE_PG_DSN=postgresql://user:pass@localhost:5432/revenue
python -m revenue_rails.migrations.apply
pip install -r requirements.txt
```

Seed the catalog (prices are owner-approved; `app.actor` is recorded in price history):

```
SET app.actor = 'owner';
INSERT INTO offers(id,name,asset,chain_id,amount_base) VALUES
  ('vendor-comparison-report','Vendor Comparison Report','USD',0,4900),
  ('vendor-comparison-usdc','Vendor Comparison Report (USDC)','USDC',84532,49000000);
```

`.env` (see `.env.example`): `REVENUE_PG_DSN`, `COMMERCEOS_DB`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `CUSTOMER_OIDC_ISSUER`/`AUDIENCE`/`JWKS_URL`, `ONCHAIN_CHAIN_ID`, `ETH_PRICE_SOURCE`, `EVM_RPC_URLS`, `WATCHER_CONFIRMATIONS`.

Run from the repo root: `uvicorn revenue_rails.stripe_api:app --port 8000` and `python -m revenue_rails.evm_watcher`.

## Security and operational rules

- Deposit addresses are watch-only, derived from an HD wallet xpub; the server never holds a private key. Sweeps stay behind a separate, proposal-gated approval flow.
- Stripe verification requires the byte-exact raw body; no body-parsing middleware in front of the webhook route.
- Native USDC on Base mainnet is `0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913`; bridged USDbC is a different asset.
- Customer routes need per-IP rate limiting before public exposure (the current limiter covers the owner API only).
- Rollout: Stripe test mode, then Base Sepolia (84532), then mainnet (8453) behind an explicit human approval gate.
