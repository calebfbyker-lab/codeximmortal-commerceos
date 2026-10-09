import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SAMPLE = {"vendors": [{"vendor_id": "synthetic", "source_url": "https://example.com/pricing", "content_type": "text/plain", "content": "US$29/month, billed annually"}]}

class CLITests(unittest.TestCase):
    def run_cli(self, raw=None, path="-"):
        return subprocess.run([sys.executable, str(ROOT / "cli.py"), str(path)], input=raw, capture_output=True, timeout=10, cwd=ROOT)

    def assert_rejected(self, raw):
        result = self.run_cli(raw)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertTrue(result.stderr.startswith(b"Error:"))

    def assert_sample(self, result):
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        self.assertEqual(result.stderr, b"")
        body = json.loads(result.stdout)
        offer = body["vendors"][0]["offers"][0]
        self.assertEqual((offer["amount_decimal"], offer["currency"], offer["billing_unit"], offer["billing_condition"]), ("29", "USD", "month", "annual_commitment"))
        self.assertEqual(body["vendors"][0]["source_origin"], "buyer_supplied_content_not_fetched")

    def test_example_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.json"
            path.write_bytes(json.dumps(SAMPLE).encode())
            self.assert_sample(self.run_cli(path=path))

    def test_stdin(self):
        self.assert_sample(self.run_cli(json.dumps(SAMPLE).encode()))

    def test_malformed_json(self): self.assert_rejected(b"{")
    def test_empty_vendors(self): self.assert_rejected(b'{"vendors":[]}')
    def test_unknown_envelope(self): self.assert_rejected(b'{"vendors":[],"extra":true}')
    def test_raw_input_limit(self): self.assert_rejected(b"x" * 2_100_001)
    def test_invalid_utf8(self): self.assert_rejected(b"\xff")

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.run_cli(path=Path(directory) / "missing.json")
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, b"")
            self.assertTrue(result.stderr.startswith(b"Error:"))

if __name__ == "__main__":
    unittest.main()
