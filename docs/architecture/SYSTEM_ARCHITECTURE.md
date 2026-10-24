# CommerceOS adapted architecture

Status PROPOSED, UNCERTIFIED; no CI identity assigned.
Customer -> public storefront -> customer login/portal -> commerce API -> hosted checkout or quoted on-chain deposit -> verified payment observation -> durable order/entitlement -> outbox -> private product worker -> private artifact/receipt -> customer portal. This is the target flow, not a claim of implemented or deployed functionality.
Owner -> authenticated owner application -> owner operations/readiness/approval API. Existing main owner API uses bearer identity and a public shell; preserve it until separately reviewed session integration replaces it.

GitHub stores reviewed code. Public storefront serves published catalog, never secrets or owner controls. Commerce backend owns customer resources, price lookup, orders, payment-event verification, grants and jobs. Worker executes pinned products without payment credentials. Existing agent-store must consume the same catalog and ledger, not create independent settlement records. Agents have scoped service identities and cannot self-approve releases or financial actions.

Proposed deployment: static public site, commerce web API, separately protected owner web service, private worker, commercial PostgreSQL DB and private artifact storage. Regions/domains/service IDs/resource pricing are unresolved. The revenue-rails branch adds an additive SQLite balance_events migration; it does not replace the governance store or make proposal balances server-authoritative. No deployment templates are executed. Paid resources and live finance require separate human approval.

First offer: supplied-content vendor extraction, fixed approved price, one-time job entitlement, initially test-mode card checkout, private JSON result. The collection target now includes USD, USDC and ETH under the decision below; crypto availability is not a release claim. No guessed prices, live scraping, verified market-price promise, NFT payment requirement or autonomous financial execution. Candidate product release must be explicitly selected; architecture baseline SHA is not necessarily product release SHA.

## Decision record: multi-currency payment collection

Date: 2026-10-24. Owner-requested scope: collect revenue in fiat USD, native USDC and native ETH. Implementation review: feat/revenue-rails / PR #7. Status: accepted architectural direction, PROPOSED and UNCERTIFIED for operation; not approval to deploy or collect live funds. This supersedes only the earlier blanket exclusion of crypto payment rails. It does not modify War Lab doctrine or assign a CI identity.

### Rails and boundaries

- USD: hosted Stripe Checkout with server-owned catalog prices and authenticated customer/account mapping. Verify webhook signatures over the exact raw body; match successful payment evidence to a stored order, amount, currency and environment before crediting. Checkout completion alone is not proof of settled payment.
- USDC: accept only explicitly allowlisted native-token contracts on explicitly configured chains. The current draft watcher includes Base mainnet (8453) and Base Sepolia (84532); Ethereum mainnet USDC support is a separate implementation requirement, not delivered by that configuration. Bridged or lookalike tokens are excluded unless separately reviewed.
- Eth: native ETH deposits on explicitly configured EVM networks. Validate RPC chain identity, transaction receipt success and canonical-chain evidence; contract-internal transfers are unsupported unless trace/indexer support is added and tested.
- Store amounts as integer base units with explicit asset, network and environment identity. Never add USD cents, USDC base units and ETH wei together or assume USDC is always redeemable at exactly one USD. ETH quotes require a documented price source and expiry.
- Collection does not authorize sweeps, conversions, payouts, refunds, wallet signing or autonomous spending. The application must not require spending keys for observation; deposit provisioning and custody remain separately reviewed. No NFT is required for payment.

### Ledger authority and reconciliation

PostgreSQL is the target authoritative payment/account ledger. Payments and balanced journal entries must commit atomically, with uniqueness scoped to provider/account/environment for fiat and chain/transaction/transfer identity for on-chain observations. Duplicate requests must be checked for payload conflicts, including account, asset, chain and amount. This prevents duplicate application credits; it is not a substitute for blockchain finality or spending controls.

SQLite balance_events is a governance projection, not a second settlement authority. The current branch performs a best-effort post-commit credit mirror: it has no durable retry/outbox, returns early on duplicate payment retries, and does not mirror reorg reversals. Consequently it does not guarantee reconciliation. Before live activation, implement durable delivery with replay-safe event identities for credits and reversals, monitored reconciliation and deterministic recovery. Owner attestations need explicit reconciliation cutoffs so delayed mirror delivery cannot double-count receipts. Customer account credits, gross receipts, processor settlement, fees, refunds and available treasury funds must remain distinct.

### Blocking release gates and activation sequence

1. [AUTOMATED] Local and CI validation, migration upgrade/rollback rehearsal, concurrent duplicate and conflicting-payload tests, balanced-journal checks, signature/replay tests and authenticated order/price matching. Fix package imports and the treasury test that expects a balance without an attestation; widen monetary storage beyond signed 64-bit where ETH base-unit range requires it. Existing core CI does not prove revenue-rail integration correctness.
2. [AUTOMATED] Stripe test-mode integration and Base Sepolia collection exercises. Test failed native transactions, restart backfill, chain-scoped identities, common-ancestor reorg recovery, reversal/re-credit consistency and crash recovery across the PostgreSQL-to-SQLite boundary. Confirmation/finality policy must be chain-specific; the draft default of 12 blocks is not an approved finality guarantee.
3. [HUMAN GATE] Separate approval for provider onboarding, custody/deposit configuration, paid infrastructure and live Stripe or mainnet activation. Verify business/provider eligibility, customer terms, refund handling, privacy and applicable compliance requirements. Use explicit environment isolation and a fail-closed live-mode gate; the draft health response live_execution=false is not an enforcement control.
4. [AUDIT STAMP] Record approved release SHA, evidence, environment, contract/network allowlist and activation decision. Reconcile a bounded initial live payment before widening availability; retain rollback and incident procedures. No activation, deployment, new resource or live charge is performed by this documentation update.

Release gates: complete tests including cross-offer probes; owner/customer authorization; limits and privacy; provider/order matching; atomic reservations/outbox; recovery/reconciliation; staging and rollback; approved beta. Schema validation is not any of those runtime gates.
