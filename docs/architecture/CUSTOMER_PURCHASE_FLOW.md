# Test-mode purchase flow

Authenticate customer -> resolve immutable approved offer and price server-side -> create pending owned order -> hosted test checkout with idempotency -> verify signature and authoritative paid state -> match order/offer version/amount/currency/provider account/environment -> transactionally record paid state, unique grant and durable outbox -> reserve credit and queue job -> lease worker -> validate bounded supplied content -> produce private artifact -> durable receipt -> authorized customer delivery -> reconciliation.

Return page cannot mark paid. Duplicate/out-of-order notifications cannot double-grant. Payment verification and fulfillment are distinct. Retry reuses job/reservation and does not charge again. Refund/dispute updates preserve history, reconcile grants and route exceptions through approved policy. Failed delivery does not imply failed payment. Provider settlement, gross charges and net profit remain distinct.

Runtime rules: customer/order/entitlement/receipt ownership and foreign keys; offer version immutability; payment event uniqueness; provider environment/account matching; consumed + reserved <= granted; attempt <= max_attempts; starts_at < expires_at; receipt job and release match; actual bytes match hashes; artifact access/retention enforced. Schemas only encode structure. Linked examples are synthetic fixtures, not verified provider payment.

No actual Stripe calls or production/live credentials here. Webhook event contracts, outbox schema/migration and provider adapters remain next-stage implementation prerequisites.
