import json
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent

class HTTPIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        cls.base = f'http://127.0.0.1:{port}'
        cls.log = tempfile.TemporaryFile(mode='w+b')
        cls.addClassCleanup(cls.log.close)
        cls.server = subprocess.Popen(
            [sys.executable, '-m', 'uvicorn', 'api:app', '--host', '127.0.0.1', '--port', str(port)],
            cwd=ROOT, stdout=cls.log, stderr=subprocess.STDOUT,
        )
        cls.addClassCleanup(cls.stop_server)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if cls.server.poll() is not None:
                break
            try:
                with urlopen(cls.base + '/health', timeout=1) as response:
                    if response.status == 200:
                        return
            except (URLError, TimeoutError):
                time.sleep(0.1)
        cls.log.seek(0)
        raise RuntimeError('Uvicorn startup failed: ' + cls.log.read().decode(errors='replace'))

    @classmethod
    def stop_server(cls):
        if cls.server.poll() is None:
            cls.server.terminate()
            try:
                cls.server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                cls.server.kill()
                cls.server.wait(timeout=5)

    def request(self, path, payload=None, raw=None, media='application/json', method='POST'):
        body = raw if raw is not None else (json.dumps(payload).encode() if payload is not None else None)
        request = Request(self.base + path, data=body, headers={'Content-Type': media}, method=method)
        try:
            response = urlopen(request, timeout=10)
        except HTTPError as exc:
            response = exc
        with response:
            return response.code, json.loads(response.read())

    def vendor(self, **changes):
        return dict({'vendor_id': 'test', 'source_url': 'https://example.com/pricing',
                     'content': 'US$29/month, billed annually', 'content_type': 'text/plain'}, **changes)

    def test_health(self):
        status, body = self.request('/health', method='GET')
        self.assertEqual(status, 200)
        self.assertEqual(body, {'status': 'ok', 'version': '0.1.0'})

    def test_example(self):
        sample = json.loads((ROOT / 'examples' / 'vendors.json').read_text())
        for media in ('application/json', 'application/json; charset=utf-8'):
            with self.subTest(media=media):
                status, body = self.request('/compare', sample, media=media)
                self.assertEqual(status, 200)
                self.assertEqual(body['status'], 'extraction_completed_not_independently_verified')
                offers = [v['offers'][0] for v in body['vendors']]
                self.assertEqual([(o['amount_decimal'], o['currency'], o['billing_unit'], o['billing_condition']) for o in offers],
                                 [('29', 'USD', 'month', 'annual_commitment'), ('19', 'EUR', 'month', 'monthly')])

    def test_bad_requests(self):
        for raw, media, expected in [(b'{', 'application/json', 422), (b'{}', 'text/plain', 415),
                                      (b'x' * 2_100_001, 'application/json', 413)]:
            with self.subTest(status=expected):
                status, body = self.request('/compare', raw=raw, media=media)
                self.assertEqual(status, expected)
                self.assertIn('detail', body)

    def test_invalid_payloads(self):
        cases = [
            {}, {'vendors': []}, {'vendors': [], 'extra': True},
            {'vendors': [self.vendor(), self.vendor()]},
            {'vendors': [{'vendor_id': 'missing'}]},
            {'vendors': [self.vendor(content_type='application/pdf')]},
            {'vendors': [self.vendor(content=42)]},
            {'vendors': [self.vendor(extra=True)]},
            {'vendors': [self.vendor(vendor_id=' ')]},
            {'vendors': [self.vendor(vendor_id='x' * 129)]},
            {'vendors': [self.vendor(source_url='x' * 2049)]},
            {'vendors': [self.vendor(content='x' * 1_000_001)]},
            {'vendors': [self.vendor(vendor_id=str(i), content='x' * 666_667) for i in range(3)]},
            {'vendors': [self.vendor(vendor_id=str(i)) for i in range(11)]},
        ]
        for index, payload in enumerate(cases):
            with self.subTest(case=index):
                status, body = self.request('/compare', payload)
                self.assertEqual(status, 422)
                self.assertIn('detail', body)

    def test_unknown_route(self):
        status, _ = self.request('/missing', method='GET')
        self.assertEqual(status, 404)

    def test_wrong_method(self):
        status, _ = self.request('/compare', method='GET')
        self.assertEqual(status, 405)

if __name__ == '__main__':
    unittest.main()
