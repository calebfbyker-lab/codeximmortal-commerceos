# v0.1 regression package — prepared, not executed

Adds 8 CLI tests and 11 extraction fixtures/tests. Nine fixtures cover supported behavior; two are strict release-blocking probes for billing-unit and commitment leakage between offers on one line. These probes are not skipped or marked expected failures. Their expectations express desired behavior, not verified current behavior.

All pricing examples are synthetic. No live fetching or production changes occur.

Place the files under products/vendor_comparison/v0_1 and run there:

python -m unittest -v test_extractor test_cli test_extraction_regression test_http_integration

With the existing 12 extractor tests and 6 HTTP test methods, this discovers 37 test methods; HTTP methods also contain subtests. This is a planned discovery count, not a passing-test claim.

FastAPI/Uvicorn must be installed for real HTTP tests. This preparation performed syntax and fixture validation only. No new runtime results or CI success are claimed. The existing HTTP workflow still needs a reviewed update to include these new modules. No dependency, workflow, extractor, or production settings are modified by this package. No registry identity is assigned and certification is not claimed.
