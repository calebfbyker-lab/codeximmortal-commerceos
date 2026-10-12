# CommerceOS x402 intelligence integration candidate

## Scope and status
An authenticated fulfillment-export adapter, Base receipt verifier, durable SQLite
research projection, CLI ingestion and owner-only GET report. No trading, signing,
funds movement, Copilot delegation or automatic production rollout.
This is CommerceOS first-party sample intelligence, NOT an external x402 marketplace
scanner. No ACP/Claw/BasedAgents live adapter. No CI ID or registry change.

## Run
Configure a separate research DB path on persistent disk:
COMMERCEOS_INTELLIGENCE_DB=/persistent/research.db
COMMERCEOS_BASE_READ_RPC_URL=<operator-reviewed HTTPS Base RPC>
COMMERCEOS_EXPORT_HMAC_KEY_HEX=<64+ hex chars, separate exporter secret>

python -m commerceos.intelligence_collect --export batch.json --signature batch.sig
uvicorn commerceos.intelligence_api:app --host 127.0.0.1 --port 8000
GET /api/admin/intelligence/report uses the EXISTING owner dependency.
Existing commerceos.api launch remains unchanged and does NOT mount this report.
No migration or ingestion is run by a GET request. No POST ingestion exposed.

## Export contract
Raw JSON bytes signed with HMAC-SHA256. schema=commerceos-x402-fulfillment-v1,
environment=mainnet, records=list (maximum 1000). Each record requires:
job_id, category, buyer, provider, accepted_by, external=true,
status=buyer_accepted, payment_kind=provider_service_release, fee_split=false,
principal_atomic=0, service_atomic=positive integer USDC atoms, chain_id=8453,
tx_hash, log_index, sender, artifact_sha256 (64 hex chars),
order_ref, acceptance_ref, payment_ref.

A separately trusted exporter MUST authenticate actual buyer acceptance, bind the
artifact/order/job/payment, classify external purchases and exclude principal.
The engine authenticates the exporter, not an arbitrary buyer signature.
Do not let agent output, user JSON or a public endpoint manufacture acceptance.
No exporter exists in this patch; wire it to reviewed fulfillment ledger records.
Current adapter handles one full-gross USDC transfer per job only. Direct x402
payment may precede delivery; export it ONLY after genuine buyer acceptance.
If no accepted-delivery evidence exists, no completed-job metric is published.

## Persistence and reporting
Transactional SQLite WAL projection, duplicate batch/job/receipt protection,
quarantine counts, exact Decimal USDC arithmetic, mean/median by category and
last-ingestion timestamp. Single-instance deployment only. No existing ledger
schema is touched. Payload data includes buyer addresses; protect the disk.
Report exposes aggregates only, not raw artifacts or wallet identities.

## Production blockers
SQLite candidate is not the requested multi-instance PostgreSQL production layer.
Reorg checks happen on ingestion; scheduled revalidation/invalidation is missing.
20 confirmations is an application policy, not Base L1 finality proof. Single RPC
provider is trusted. Export HMAC does not establish independent marketplace demand.
No retention policy, scheduled ingestion, full browser auth tests, live chain test,
provider eligibility check or deployment approval. HTTP reporting uses existing
prototype identity; this patch does not implement production BFF sessions.
Use reviewed PostgreSQL migrations and unique constraints before scaling instances.

## Validation
17 synthetic receipt/adapter/storage tests passed locally. Includes durable reopen,
replay, duplicate settlement, quarantine, signature rejection, wrong chain/token,
failed receipt, reorg, confirmations, amount, principal, fee split and buyer checks.
No FastAPI owner-denial integration tests run; no repo-wide suite or CI run.
Run: python -m unittest discover -s tests -p test_intelligence.py -v

## Release sequence
1. Review and commit patch to feat/production-hardening-01.
2. Run repository CI and owner-authorized/owner-denied report tests.
3. Implement exporter from authoritative accepted fulfillment records.
4. Validate one independent real job against Base RPC, without making purchases.
5. Add PostgreSQL projection, checkpoints, rate limits and reorg invalidation.
6. Reviewed staging release; no live-payment activation implied.
