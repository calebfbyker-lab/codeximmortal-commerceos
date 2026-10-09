import re
from html.parser import HTMLParser
from decimal import Decimal

MAX_BYTES = 1_000_000
VERSION = "0.1.0"

class TextParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.hidden += 1
        elif not self.hidden and tag in ("p", "div", "li", "section", "article", "h1", "h2", "h3", "br", "tr"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self.hidden:
            self.hidden -= 1
        elif not self.hidden and tag in ("p", "div", "li", "section", "article", "tr"):
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)

def text_from_content(content, content_type):
    if len(content.encode("utf-8")) > MAX_BYTES:
        raise ValueError("content exceeds 1 MB")
    if content_type == "text/html":
        parser = TextParser()
        parser.feed(content)
        content = "".join(parser.parts)
    elif content_type != "text/plain":
        raise ValueError("unsupported content type")
    return [re.sub(r"\s+", " ", line).strip() for line in content.splitlines() if line.strip()]

PRICE = re.compile(r"(?P<symbol>US\$|USD\s*|EUR\s*|GBP\s*|\$|€|£)\s*(?P<amount>\d+(?:,\d{3})*(?:\.\d{1,2})?)(?![\d.])", re.I)
PERIOD = re.compile(r"(?:/|per\s+)(month|mo|year|yr|annual|request|page|credit|token|1,?000\s+(?:requests|pages|tokens))\b", re.I)

def extract(vendor):
    lines = text_from_content(vendor["content"], vendor.get("content_type", "text/html"))
    offers = []
    warnings = []
    for index, line in enumerate(lines):
        for match in PRICE.finditer(line):
            suffix = line[match.end():match.end() + 55]
            period = PERIOD.search(suffix)
            symbol = match.group("symbol").strip().upper()
            currency = {"US$": "USD", "USD": "USD", "EUR": "EUR", "€": "EUR", "GBP": "GBP", "£": "GBP"}.get(symbol)
            issues = []
            if currency is None:
                issues.append("Bare $ does not establish currency")
            unit = period.group(1).lower() if period else None
            unit = {"mo": "month", "yr": "year", "annual": "year"}.get(unit, unit)
            if unit is None:
                issues.append("Billing unit not found near amount")
            condition = "annual_commitment" if re.search(r"billed annually|annual billing|annual commitment", line, re.I) else ("monthly" if re.search(r"billed monthly", line, re.I) else None)
            offers.append({"amount_decimal": str(Decimal(match.group("amount").replace(",", ""))), "currency": currency, "billing_unit": unit, "billing_condition": condition, "plan_name": None, "evidence": line, "source_line": index + 1, "warnings": issues})
    if not offers:
        warnings.append("No supported explicit currency-prefixed prices found")
    return {"vendor_id": vendor["vendor_id"], "source_url": vendor["source_url"], "source_origin": "buyer_supplied_content_not_fetched", "offers": offers, "warnings": warnings, "extractor_version": VERSION}

def compare(vendors):
    if not 1 <= len(vendors) <= 10:
        raise ValueError("require 1 to 10 vendors")
    if len({v["vendor_id"] for v in vendors}) != len(vendors):
        raise ValueError("duplicate vendor IDs")
    if sum(len(v["content"].encode("utf-8")) for v in vendors) > 2_000_000:
        raise ValueError("batch exceeds 2 MB")
    return {"schema_version": "1.0", "status": "extraction_completed_not_independently_verified", "vendors": [extract(v) for v in vendors]}
