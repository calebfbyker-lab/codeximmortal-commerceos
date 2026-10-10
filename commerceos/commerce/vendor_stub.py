"""Deterministic offline STUB extractor for sandbox proof only.

It is not the reviewed vendor-comparison product, performs no network access,
and makes no quality claim. Replace it by an inspected product adapter that
passes ground-truth tests before any paid pilot.
"""
import re

_PRICE = re.compile(r"\$(\d+(?:\.\d{1,2})?)\s*/\s*(month|year)", re.I)


def extract(payload):
    vendors = []
    for vendor in payload["vendors"]:
        plans, unknown = [], []
        for line in vendor["content"].splitlines():
            line = line.strip()
            if not line:
                continue
            m = _PRICE.search(line)
            if m:
                cents = int(round(float(m.group(1)) * 100))
                plans.append({"label": line[: m.start()].strip(), "amount_minor": cents,
                              "currency": "USD", "period": m.group(2).lower(), "source_line": line})
            else:
                unknown.append(line)
        vendors.append({"name": vendor["name"], "plans": plans, "unknown_lines": unknown})
    return {"schema": "vendor-comparison/0.1-stub", "vendors": vendors}, 7
