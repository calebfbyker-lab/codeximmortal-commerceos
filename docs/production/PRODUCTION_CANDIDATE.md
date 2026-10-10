# Production candidate: commerce core

Status: SANDBOX ONLY. Not production-ready. No live payments, provider calls, deployment, or revenue claims. CommerceOS is separate from War Lab; no CI registry identity is assigned.

## What exists
One store contract (`tests_commerce`) with 20 cases run against three repos: `MemoryRepo`, `SqliteRepo` and `PgRepo` (PostgreSQL via pooled psycopg 3 with numbered migrations). Three PostgreSQL-only cases check migrations apply once, that the database itself enforces primary/unique/foreign keys, and that two separate connection pools apply one payment once.

Path covered: quote -> order -> signed sandbox payment evidence -> entitlement + job + outbox in one transaction -> worker -> private artifact with SHA-256 receipt -> reconciliation where unknown cost is `None`, not zero.

## Evidence status
- Memory and SQLite passed locally earlier (40 tests) on a prior copy of this code.
- PostgreSQL has NOT been run locally. Its only evidence is the GitHub Actions job `Commerce core (memory, sqlite, postgres)` on `postgres:16`, which fails if any test is skipped or errors.

## Known limits
- PgRepo takes one global advisory lock per transaction (same serialization as SQLite). Correct, but limits throughput.
- Rows are a generic JSONB document store. Typed columns, CHECK constraints and business-table foreign keys are not built.
- `SandboxVerifier` is HMAC test evidence and is never live-capable. `vendor_stub` is an offline regex stub, not the reviewed product.
- No HTTP API, buyer authentication, owner-console integration, artifact cleanup, backups/restore drill, alerts, or SSRF-safe retrieval.
- No measured costs, price evidence, reviewed terms, merchant eligibility, or independent buyers.

## Gates before any live pilot
1. PostgreSQL CI job green on the integrated commit.
2. Real provider sandbox verification bound to order, amount, currency, environment and account.
3. Inspected vendor product passes ground-truth tests; 100-operation cost benchmark recorded.
4. Owner login, buyer identity and result authorization tested over HTTP.
5. Restore drill, pause/rollback test and alerts.
6. Exact live approval by the owner for each financial or customer-binding action.
