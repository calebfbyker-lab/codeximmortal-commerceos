# Architecture package v0.1.1

Proposed adaptation to the inspected main backend. Package scope: five architecture documents, six contract schemas, six synthetic examples, two contract-test files, contract guidance, validation notes and this README (22 files). Code formatting and local $defs factoring are reviewed separately from execution claims.

Existing governance store is SQLite. PostgreSQL remains a commercial migration proposal. Main uses owner OIDC bearer APIs and a public prototype shell; separate owner-session work is not asserted merged or deployed. Preserve runtime files and existing owner-console work.

Completing this package commit does not implement checkout, provider verification, commercial migrations, customer identity, workers or live evidence collectors. Architecture/contract approval is not approval to deploy or accept payments. No credentials, paid resources, registry identity or certification are created.

Next implementation stages: review contract/runtime invariants; design migrations and customer identity; build public catalog/portal with purchases disabled; implement one hosted TEST checkout -> verified event -> entitlement/outbox -> bounded worker -> private result/receipt; test recovery/authorization; then separately review staging and live beta.

Run contract tests explicitly with jsonschema installed in a test environment: python -m unittest discover -s tests/contracts -v. Dependency setup and workflow integration are separate reviewed changes. Historical schema results, current preparation checks and unexecuted tests are separated in VALIDATION_ADAPTED.md.
