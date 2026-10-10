# Validation scope — adapted package

## Current executed result

Tested commit: f9296b9eba0041b7fba4d681f4c2310c5b0f9dbd.
Schema introduction revision: 02a8930308d6d93925c20742f2105af83449c1b7.
Architecture baseline: d5e238491962b265b099dec039243fbde257a262.

Command:

```sh
python -m unittest discover -s tests/contracts -v
```

Environment: isolated local Python subprocess using reconstructed files whose exact bytes were verified against GitHub Git blob hashes for the tested commit. This was not a full repository checkout, GitHub Actions run, production environment or deployed test.

Python: 3.12.8. jsonschema: 4.23.0.
Verified inputs: 14 files — six schemas, six examples, the case manifest and test harness.

Exact unittest summary:

```text
Ran 25 tests in 0.230s

OK
```

Passed: 25. Failures: 0. Errors: 0. Skips: 0. Process exit code: 0. Stdout: empty; verbose unittest output was written to stderr.

Coverage: six accepted synthetic examples; unknown-field, missing-version and unsafe-state rejection for each of six schemas; one premature job-receipt rejection. The test harness uses Draft202012Validator and FormatChecker.

Full local evidence artifacts were generated as a text execution log and JSON report containing command, environment versions, commit, all 14 verified blob hashes and complete verbose output. Those generated artifacts are not committed by this documentation update. This result records the factored committed schemas, superseding the previously pending fixture validation.

## Historical context

The original unfactored v0.1.1 schemas previously passed 25 local fixture cases. All six factored schemas passed syntax/metaschema checks during preparation. The current executed result above independently covers the committed representation and compact mutation-based case manifest.

## Limits

These are structural contract tests only. No Pydantic API, OIDC, payment provider, database migration, webhook, worker, HTTP, tenant-isolation, recovery, financial or deployed integration tests were executed in this run. Runtime invariants remain documented rather than implemented. Passing fixtures does not establish proof authenticity, legal state transitions, transaction safety, production readiness or certification.

No CI registry identity is assigned. No merge, deployment, credentials or live payment activation is authorized by this result.
