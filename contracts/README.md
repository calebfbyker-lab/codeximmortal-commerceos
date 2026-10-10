# Adapted contracts 1.1

Draft 2020-12; URN IDs identify schemas, not deployed endpoints. Unknown fields are rejected. Validate date-time with a format checker. Local $defs factor repeated definitions. Governance compatibility describes the existing proposal/decision boundary; its envelope is not a live endpoint body and grants no authority.

Runtime checks still required: valid currency/minor-unit exponent and approved price; authenticated customer ownership; legal state transitions; signed provider state and exact order/amount/currency/account/environment matching; foreign keys; consumed + reserved <= granted; attempt <= max_attempts; timestamp ordering; job/receipt IDs and release equality; hashes against artifact bytes; evidence authenticity/current release/expiry; uniqueness and transaction constraints. JSON acceptance is not payment proof or authorization.

Offer approval_reference must resolve through a trusted approval mechanism. Order governance_reference is a required key whose value may be null; a non-null reference preserves approved_not_executed and executed=false. Actor+idem uniqueness in the legacy governance store does not supply commercial idempotency constraints. Legacy simulation balances are not verified funds.

All examples are synthetic TEST fixtures. Amount 100 USD minor units is not approved pricing. Shared identifiers illustrate linkage, but independent schema validation does not enforce a valid business lifecycle. No actual provider event or input file is represented. Current contract scope is hosted-card fiat and prepaid job entitlements; subscriptions, crypto/NFT rails and delegated agent purchases are deferred.

Tests require jsonschema in the test environment. Run explicitly from the repository root:

```sh
python -m unittest discover -s tests/contracts -v
```

The 25 cases comprise 6 accepted examples and 19 rejected mutations. The harness materializes mutations from examples; these are structural tests, not HTTP, provider, database or fulfillment tests. This batch does not add a dependency lock or CI workflow. Do not assume existing root test discovery executes this nested suite.
