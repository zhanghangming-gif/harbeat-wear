from __future__ import annotations

import importlib.util
import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


APP_ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("flow_ring_rk_app", APP_ROOT / "app.py")
assert SPEC and SPEC.loader
APP = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = APP
SPEC.loader.exec_module(APP)


class FakeEdgeHandler(BaseHTTPRequestHandler):
    bank = "performance"
    token = None

    def log_message(self, *_args):
        pass

    def do_GET(self):  # noqa: N802
        if self.path != "/v1/ring/status":
            self.send_error(404)
            return
        type(self).token = self.headers.get("X-Edge-Token")
        self._json(200, {
            "connected": True,
            "paired": True,
            "device_id": "FLOW-RING-TEST",
            "battery_pct": 76,
            "bank": type(self).bank,
            "ring_audio_ready": True,
        })

    def do_PUT(self):  # noqa: N802
        if self.path != "/v1/ring/bank":
            self.send_error(404)
            return
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).bank = body["bank"]
        self._json(200, {"bank": type(self).bank, "ring_audio_ready": True})

    def _json(self, status, payload):
        raw = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class FlowRingAppTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.edge = ThreadingHTTPServer(("127.0.0.1", 0), FakeEdgeHandler)
        edge_url = f"http://127.0.0.1:{cls.edge.server_port}"
        cls.app = APP.FlowRingAppServer(
            ("127.0.0.1", 0),
            APP_ROOT / "static",
            APP.AppConfig(edge_url=edge_url, edge_token="test-token"),
        )
        cls.threads = [
            threading.Thread(target=cls.edge.serve_forever, daemon=True),
            threading.Thread(target=cls.app.serve_forever, daemon=True),
        ]
        for thread in cls.threads:
            thread.start()
        cls.base = f"http://127.0.0.1:{cls.app.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.app.shutdown()
        cls.edge.shutdown()
        cls.app.server_close()
        cls.edge.server_close()

    def test_serves_touchscreen_app(self):
        with urlopen(f"{self.base}/", timeout=2) as response:
            html = response.read().decode("utf-8")
        self.assertIn("Flow Ring", html)
        self.assertIn("选择音效库", html)
        self.assertIn("Content-Security-Policy", response.headers)

    def test_proxies_status_without_exposing_token(self):
        with urlopen(f"{self.base}/api/ring/status", timeout=2) as response:
            status = json.load(response)
        self.assertTrue(status["connected"])
        self.assertEqual(status["bank"], "performance")
        self.assertEqual(FakeEdgeHandler.token, "test-token")

    def test_persists_supported_bank(self):
        request = Request(
            f"{self.base}/api/ring/bank",
            data=b'{"bank":"dj"}',
            headers={"Content-Type": "application/json"},
            method="PUT",
        )
        with urlopen(request, timeout=2) as response:
            result = json.load(response)
        self.assertEqual(result["bank"], "dj")
        self.assertEqual(FakeEdgeHandler.bank, "dj")
        FakeEdgeHandler.bank = "performance"

    def test_rejects_invalid_bank_before_proxy(self):
        request = Request(
            f"{self.base}/api/ring/bank",
            data=b'{"bank":"custom"}',
            headers={"Content-Type": "application/json"},
            method="PUT",
        )
        with self.assertRaises(HTTPError) as context:
            urlopen(request, timeout=2)
        self.assertEqual(context.exception.code, 400)
        self.assertEqual(json.load(context.exception)["detail"], "invalid_bank")


if __name__ == "__main__":
    unittest.main()
