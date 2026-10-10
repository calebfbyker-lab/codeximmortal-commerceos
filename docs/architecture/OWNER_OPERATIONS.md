# Owner operations

Current main: OIDC bearer owner API and public prototype shell. Existing policy approvals never execute funds. Owner-console session branch must be reviewed separately before using it. No authentication replacement included here.

Target panels: catalog, readiness bound to release SHA and evidence expiry, orders/payment and delivery status, job exceptions, settlement/fees/refunds/cost accounting, security, exact-action approvals, release/rollback. No simulation balances as live funds or invented profit metrics.

[AUTOMATED]: read/collect status, run sandbox checks and draft proposals with scoped authority. [HUMAN GATE]: live payment activation, funding, deploy/resource changes and financial exceptions. [AUDIT STAMP]: record approved payload, identity, reference, result and reconciliation. Agents cannot self-approve.

Add a separate commerce admission pause; legacy freeze allows internal simulation operations before its frozen check. Pausing new checkout/jobs must not discard incoming provider events or reconciliation. Approvals use existing integer governance proposal references only as historical links, not executable permission.

Trusted evidence collectors populate timestamps/reference/release binding. Freshness, environment, source authentication and human approval remain runtime checks. Unknown/stale/conflicting evidence blocks release. Existing SHA-256 audit chain is unkeyed; external attestation is not implemented.
