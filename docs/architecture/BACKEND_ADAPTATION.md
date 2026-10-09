# Inspected backend adaptation v0.1.1

PROPOSED integration, not runtime implementation. Baseline d5e238491962b265b099dec039243fbde257a262; source recovered from introduction commit b9f0f6acc1b6f80f5fe730e9527b6a65d72ca854 after file-reader responses exposed only hashes. Commit history for commerceos/ at baseline returned that introduction commit alone. Store bytes were independently matched locally. API/auth/policy inspection uses source-bearing commit patches; no runtime auth tests run.

Source blob identifiers: {"api.py": "154e813e2da34f02d2ad0924ad5d5816cd53103b", "auth.py": "d8e88160a50aeeafbeb2656f25c62e77e709224e", "policy.py": "b2206608e235330cbc23a950c00333b829fef5b2", "store.py": "ab3014074ccaf192199a6458a32daf7742e526c1"}.

## Current API and model
/api/admin/state, /audit, /policy, /freeze, /proposals and /proposals/{pid}/decision are owner-only APIs. ProposalIn is strict Pydantic with extra fields forbidden; kind required and bounded to 40 chars; amount/balance/spent are nonnegative integers <= 10^15; defaults include asset USDC and chain 84532. Proposals require X-Idempotency-Key (1..128 characters). Decisions use integer proposal IDs and boolean approved. PolicyIn includes expected_version and next version plus recipients/assets/chains. Preserve existing defaults and field names; commerce schemas do not replace these Pydantic types.

## Identity
owner() verifies RS256 issuer/audience/expiry/required claims via operator JWKS configuration, then compares sub to OWNER_SUBJECT. Missing configuration fails 503, missing/invalid token 401, wrong subject 403. There is no customer identity or service-principal system here. Public /admin shell and /assets are not authenticated. Google login/server sessions on feature/owner-console-v0-2 are separate work, not part of this main baseline. Do not describe main as protected owner frontend or enforce MFA by assertion.

## Persistence and decisions
SQLite state, proposals and audit only. proposals UNIQUE(actor,idem), canonical request conflict detection, integer IDs and policy version binding. Approved decisions remain approved_not_executed / executed False. Automatic policy evaluations simulate; no funds dispatch occurs. Internal operations are evaluated before frozen checks: do not redefine legacy freeze behavior as a global commerce kill switch.

## Adaptation
Add namespaced commercial IDs/customer identities; numeric governance references are explicit and do not grant payment status or execution authority. Keep old SQLite owner store intact. PostgreSQL is a future commercial migration target, not current state. Add commercial tables/outbox separately and keep paid transition/grant/outbox in one commercial transaction. No cross-database atomicity claim. Existing audit hash chain is not signed externally and is not proof of settlement.

## Amounts
Legacy simulation minor amounts are hypothetical USD valuation, despite asset/chain labels. New commercial price is integer fiat minor units plus explicit currency. Do not map USDC label or balance_minor into verified spendable funds. Crypto quantities and subscriptions need separate contracts.

## Version change
Contract schema_version 1.1 is intentionally distinct from prior 1.0 draft: order adds optional-value governance_reference; job forbids receipt in non-delivered states and binds receipt metadata structurally. Adapter/migration and compatibility tests must precede runtime adoption. No existing runtime files are modified.
