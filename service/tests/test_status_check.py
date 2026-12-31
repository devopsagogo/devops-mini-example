"""Tests for status_check, run against a local fixture server.

The fixture mimics the two answers the pipeline cares about: an open
endpoint (200) and a gated endpoint (401 with a Basic challenge and
no-store). No external network is touched.
"""

import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import status_check  # noqa: E402


class FixtureHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/gated":
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="bench"')
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "SAMEORIGIN")
            self.end_headers()
        else:
            self.send_response(200)
            self.send_header("Cache-Control", "max-age=60")
            self.end_headers()
            self.wfile.write(b"ok")

    def log_message(self, *args):
        pass


class StatusCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), FixtureHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def url(self, path):
        return "http://127.0.0.1:%d%s" % (self.port, path)

    def test_open_endpoint_probes_200(self):
        result = status_check.probe(self.url("/"))
        self.assertTrue(result["reachable"])
        self.assertEqual(result["status"], 200)
        self.assertEqual(status_check.check(result, expect_status=200), [])

    def test_gated_endpoint_matches_gate_expectations(self):
        result = status_check.probe(self.url("/gated"))
        failures = status_check.check(
            result,
            expect_status=401,
            expect_headers=[
                "cache-control=no-store",
                "www-authenticate=Basic",
                "x-content-type-options=nosniff",
                "x-frame-options=SAMEORIGIN",
            ],
        )
        self.assertEqual(failures, [])

    def test_wrong_status_expectation_fails(self):
        result = status_check.probe(self.url("/"))
        failures = status_check.check(result, expect_status=401)
        self.assertEqual(len(failures), 1)

    def test_missing_header_fails(self):
        result = status_check.probe(self.url("/"))
        failures = status_check.check(
            result, expect_headers=["x-frame-options=SAMEORIGIN"]
        )
        self.assertEqual(len(failures), 1)

    def test_unreachable_target_reports_not_reachable(self):
        # Port 0 is never a listener; the connection is refused at once.
        result = status_check.probe("http://127.0.0.1:0/", timeout=2)
        self.assertFalse(result["reachable"])
        self.assertEqual(len(status_check.check(result, expect_status=200)), 1)

    def test_cli_exit_codes(self):
        self.assertEqual(status_check.main([self.url("/"), "--expect-status", "200"]), 0)
        self.assertEqual(
            status_check.main([self.url("/gated"), "--expect-status", "401"]), 0
        )
        self.assertEqual(status_check.main([self.url("/"), "--expect-status", "401"]), 1)

    def test_cli_output_is_json(self):
        import io
        from contextlib import redirect_stdout

        buf = io.StringIO()
        with redirect_stdout(buf):
            status_check.main([self.url("/gated"), "--expect-status", "401"])
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["status"], 401)
        self.assertTrue(payload["ok"])


if __name__ == "__main__":
    unittest.main()
