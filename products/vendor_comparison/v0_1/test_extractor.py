import unittest
from extractor import compare, extract

def vendor(content, kind="text/html"):
    return {"vendor_id": "one", "source_url": "https://example.com/pricing", "content": content, "content_type": kind}

class Tests(unittest.TestCase):
    def test_explicit_usd(self):
        r = extract(vendor("<p>Starter US$29/month, billed annually</p>"))["offers"][0]
        self.assertEqual(r["currency"], "USD")
        self.assertEqual(r["amount_decimal"], "29")
        self.assertEqual(r["billing_condition"], "annual_commitment")

    def test_ambiguous_dollar(self):
        self.assertIsNone(extract(vendor("$20/month"))["offers"][0]["currency"])

    def test_hide_scripts(self):
        self.assertEqual(extract(vendor("<script>USD 999/month</script><p>Contact sales</p>"))["offers"], [])

    def test_euro(self):
        self.assertEqual(extract(vendor("€12.50/year"))["offers"][0]["currency"], "EUR")

    def test_no_guessed_price(self):
        self.assertEqual(extract(vendor("Contact sales"))["offers"], [])

    def test_evidence(self):
        self.assertEqual(extract(vendor("USD 7 per request", "text/plain"))["offers"][0]["evidence"], "USD 7 per request")

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            compare([vendor("USD 7"), vendor("USD 8")])

    def test_size(self):
        with self.assertRaises(ValueError):
            extract(vendor("x" * 1_000_001))

    def test_thousands(self):
        self.assertEqual(extract(vendor("USD 1,250/year"))["offers"][0]["amount_decimal"], "1250")

    def test_no_currency_conversion(self):
        self.assertEqual(len(extract(vendor("USD 20/month or EUR 19/month"))["offers"]), 2)

    def test_no_fetch(self):
        self.assertEqual(extract(vendor("USD 1/page"))["source_origin"], "buyer_supplied_content_not_fetched")

    def test_missing_period(self):
        self.assertIsNone(extract(vendor("USD 99"))["offers"][0]["billing_unit"])

if __name__ == "__main__":
    unittest.main()
