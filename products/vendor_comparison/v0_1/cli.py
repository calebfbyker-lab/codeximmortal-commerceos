import argparse
import json
import sys
from pathlib import Path
from extractor import compare

MAX_INPUT_BYTES = 2_100_000

def validate_payload(payload):
    if not isinstance(payload, dict) or set(payload) != {"vendors"}:
        raise ValueError("Expected an object with a vendors field only")
    vendors = payload["vendors"]
    if not isinstance(vendors, list) or not 1 <= len(vendors) <= 10:
        raise ValueError("Expected 1 to 10 vendors")
    for vendor in vendors:
        if not isinstance(vendor, dict):
            raise ValueError("Each vendor must be an object")
        required = {"vendor_id", "source_url", "content"}
        if not required <= set(vendor) or set(vendor) - required - {"content_type"}:
            raise ValueError("Invalid vendor fields")
        for key in required:
            if not isinstance(vendor[key], str):
                raise ValueError(f"{key} must be a string")
        if not vendor["vendor_id"].strip() or len(vendor["vendor_id"]) > 128:
            raise ValueError("vendor_id must contain 1 to 128 characters")
        if not vendor["source_url"].strip() or len(vendor["source_url"]) > 2048:
            raise ValueError("source_url must contain 1 to 2048 characters")
        if vendor.get("content_type", "text/html") not in ("text/html", "text/plain"):
            raise ValueError("Unsupported content_type")
    return vendors

def main(argv=None):
    parser = argparse.ArgumentParser(description="Extract prices from supplied vendor content; URLs are not fetched.")
    parser.add_argument("input", help="JSON input file, or - for stdin")
    args = parser.parse_args(argv)
    try:
        if args.input == "-":
            raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
        else:
            with Path(args.input).open("rb") as source:
                raw = source.read(MAX_INPUT_BYTES + 1)
        if len(raw) > MAX_INPUT_BYTES:
            raise ValueError("JSON input exceeds byte limit")
        result = compare(validate_payload(json.loads(raw)))
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
