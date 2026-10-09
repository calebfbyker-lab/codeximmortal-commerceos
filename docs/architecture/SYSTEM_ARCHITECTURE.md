# CommerceOS adapted architecture

Status PROPOSED, UNCERTIFIED; no CI identity assigned.
Customer -> public storefront -> customer login/portal -> commerce API -> hosted test checkout -> verified provider event -> durable order/entitlement -> outbox -> private product worker -> private artifact/receipt -> customer portal.
Owner -> authenticated owner application -> owner operations/readiness/approval API. Existing main owner API uses bearer identity and a public shell; preserve it until separately reviewed session integration replaces it.

GitHub stores reviewed code. Public storefront serves published catalog, never secrets or owner controls. Commerce backend owns customer resources, price lookup, orders, payment-event verification, grants and jobs. Worker executes pinned products without payment credentials. Existing agent-store must consume the same catalog and ledger, not create independent settlement records. Agents have scoped service identities and cannot self-approve releases or financial actions.

Proposed deployment: static public site, commerce web API, separately protected owner web service, private worker, commercial DB and private artifact storage. Regions/domains/service IDs/resource pricing are unresolved. Existing SQLite governance store remains unchanged. No deployment templates are executed. Paid resources and live finance require separate human approval.

First offer: supplied-content vendor extraction, fixed approved price, one-time job entitlement, test-mode card checkout, private JSON result. No guessed prices, live scraping, verified market-price promise, crypto/NFT rails or autonomous financial execution. Candidate product release must be explicitly selected; architecture baseline SHA is not necessarily product release SHA.

Release gates: complete tests including cross-offer probes; owner/customer authorization; limits and privacy; provider/order matching; atomic reservations/outbox; recovery/reconciliation; staging and rollback; approved beta. Schema validation is not any of those runtime gates.
