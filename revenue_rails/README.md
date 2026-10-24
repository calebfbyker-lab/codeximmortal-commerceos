# Revenue rails — USD / USDC / ETH collection

Draft package implementing the `orders` / `payments` target namespaces from the commerceos architecture map. PostgreSQL-backed; the SQLite governance core and owner API are unchanged.

## Components

| File | Role |
|---|---|
| `schema.sql` | Postgres schema: accounts, orders, deposit addresses, payments, double-entry ledger, balances view, webhook dedupe, watcher checkpoints |
| `ledger.py` | `credit_payment()` — the single idempotent credit path used by both rails, with treasury mirror; reorg reversal logic |
| `stripe_api.py` | FastAPI app: hosted Checkout session creation + `/v1/webhooks/stripe` with raw-body signature verification |
| `evm_watcher.py` | RPC poller: USDC ERC-20 `Transfer` logs + native ETH sends, confirmation-gated, reorg-aware |

## Treasury reconciliation (commerceos mirror)

`Ledger` optionally takes a `governance_db` path (the commerceos SQLite file, `COMMERCEOS_DB`). Every confirmed rail credit is mirrored into `balance_events` as a `kind='credit'` row keyed by `rail:provider_ref` (unique index), so replays cannot double-mirror. Treasury balance in commerceos = latest `attestation` + sum of credits after it (`Store.treasury(asset, chain)`); an attestation establishes the baseline, rail credits increment it. Same-host/disk only: if the rails run as a separate service from the commerceos API, move mirroring to an authenticated internal call or shared database. Reorg reversals are not auto-mirrored: surface `payments.reorg_failed` and true-up with a new owner attestation.

## Idempotency model (double-spend prevention)

1. `UNIQUE (rail, provider_ref)` on `payments` — Stripe retries and replayed chain transfers collide on the same row. `credit_payment()` takes a row lock (`FOR UPDATE`) and returns `duplicate` without posting entries.
2. Stripe `provider_ref` = the `payment_intent` id, not the event id — several events can describe one payment; they must all map to one row.
3. On-chain `provider_ref` = `txhash:logindex` (USDC) or `txhash:native` (ETH).
4. Reorgs: checkpoint block-hash mismatch triggers reversal entries and marks payments `reorg_failed`; if the transfer reappears in the canonical fork, the same `provider_ref` re-posts the credit.

## Setup

```
createdb revenue
psql revenue -f schema.sql
pip install -r requirements.txt
```

`.env` (see `.env.example`): `REVENUE_PG_DSN`, `COMMERCEOS_DB`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `EVM_RPC_URLS` (JSON, e.g. `{"84532":"https://sepolia.base.org"}`), `WATCHER_CONFIRMATIONS` (default 12).

Run from the repo root (imports `commerceos.store`): `uvicorn revenue_rails.stripe_api:app --port 8000` (adjust imports accordingly) and `python -m revenue_rails.evm_watcher`.

## Security and operational rules

- Deposit addresses are watch-only, derived from an HD wallet xpub. The server never holds a private key. Sweeping collected funds stays behind a separate, proposal-gated approval flow.
- Stripe verification requires the byte-exact raw body; do not add body-parsing middleware in front of the webhook route.
- Native USDC on Base mainnet is `0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913`. Bridged USDbC is a different asset — reject or track separately.
- Amounts are integer base units per asset decimals. No floats anywhere.
- Customer-facing routes need real authentication and offer prices resolved server-side before exposure.
- Rollout: Stripe test mode first, then Base Sepolia (84532), then mainnet (8453) behind an explicit human approval gate.
