# Vendor Comparison v0.1 — reconstructed import

Newly reconstructed CLI/API wrappers and synthetic examples for the imported extractor. These are not recovered original files. No independent price verification, ranking, currency conversion, or URL fetching occurs. Extraction results retain source evidence and warnings.

## Local use

Run from this directory:

```sh
python cli.py examples/vendors.json
python -m unittest -v test_extractor
python -m pip install -r requirements.txt
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

The CLI also accepts `-` for JSON on stdin. It writes JSON to stdout and reports input errors on stderr with exit code 2. The extractor and CLI use only the Python standard library; the API needs the listed dependencies.

## API

`GET /health` reports process health, not certification or extractor accuracy. `POST /compare` accepts the same JSON envelope as the example:

```sh
curl --fail-with-body http://127.0.0.1:8000/compare \
  -H 'Content-Type: application/json' \
  --data-binary @examples/vendors.json
```

The envelope contains only `vendors`. Each vendor requires string fields `vendor_id`, `source_url`, and `content`; optional `content_type` is `text/html` (default) or `text/plain`. Unknown fields are rejected. Source URLs are labels supplied by the caller and are not validated as proof of origin.

Limits: 1–10 vendors, unique IDs, 1,000,000 UTF-8 bytes per vendor content, 2,000,000 content bytes per batch, and 2,100,000 raw JSON bytes. IDs are limited to 128 characters and source labels to 2,048 characters.

Bare `$` leaves currency unknown. Missing billing units remain unknown. Plan names remain null. Synthetic examples are not real vendor prices. The output is extraction, not a normalized cost comparison.

## Safety and verification status

Local development only. No authentication, rate limiting, durable storage, or production deployment configuration is included. Keep the API bound to loopback; add access controls, request timeouts and traffic limits before exposing it.

The imported extractor has a 12-test suite. This preparation does not assert a fresh test run, API validation, dependency compatibility verification, or CI success. Dependency ranges are not a lockfile. No CI registry identity is assigned; certification is not claimed.
