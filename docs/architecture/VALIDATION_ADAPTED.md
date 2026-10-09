# Validation scope — adapted package

Architecture baseline: d5e238491962b265b099dec039243fbde257a262. Committed factored schema revision: 02a8930308d6d93925c20742f2105af83449c1b7.

Historical result: 25 local fixture cases passed against the originally generated, unfactored v0.1.1 schemas. This is not a test result for the committed factored schema bytes.

Current schema representation: all six factored schemas passed syntax/metaschema checks during preparation. The fixture suite has not been rerun against the committed schema revision.

Current remaining-file preparation: test-harness Python syntax checked; compact case manifest contains 25 cases (6 valid, 19 invalid). Mutation instructions replace duplicated full payloads. Fixture/runtime validation remains pending.

After execution, record exact commit, command, Python/jsonschema versions, environment, discovered count, failures/errors/skips and log reference. Until then, do not claim current CI or fixture success.

No Pydantic API, OIDC, provider, database migration, webhook, worker, HTTP or deployed integration tests were executed for this package. Runtime invariants are documented, not implemented.
