import json
import unittest
from pathlib import Path
from extractor import extract

CASES = json.loads((Path(__file__).resolve().parent / "fixtures" / "extraction_regression.json").read_text())

class ExtractionRegression(unittest.TestCase):
    pass

def make_test(case):
    def test(self):
        vendor = {"vendor_id": case["name"], "source_url": "https://example.com/synthetic", "content": case["content"], "content_type": case["content_type"]}
        result = extract(vendor)
        self.assertEqual(len(result["offers"]), len(case["expected_offers"]))
        for actual, expected in zip(result["offers"], case["expected_offers"]):
            for key, value in expected.items():
                self.assertEqual(actual[key], value, f"{case['name']}: {key}")
            self.assertTrue(actual["evidence"])
        self.assertEqual(result["source_origin"], "buyer_supplied_content_not_fetched")
    return test

for case in CASES:
    setattr(ExtractionRegression, "test_" + case["name"], make_test(case))

if __name__ == "__main__":
    unittest.main()
