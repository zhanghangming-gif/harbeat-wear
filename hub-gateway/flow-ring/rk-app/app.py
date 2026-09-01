#!/usr/bin/env python3
"""Local touchscreen app server for the Flow Ring RK3588 display.

The browser never talks to the Ring Gateway or carries an Edge token. This
loopback-only process serves the UI and proxies the two approved Edge Agent
Ring endpoints.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
from dataclasses import dataclass
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener


LOG = logging.getLogger("flow-ring-app")
MAX_REQUEST_BYTES = 4096
# The Edge Agent is always on the RK host. Never route this control path through
# HTTP_PROXY/HTTPS_PROXY inherited from a user or service environment.
DIRECT_OPENER = build_opener(ProxyHandler({}))


@dataclass(frozen=True)
class AppConfig:
    edge_url: str = "http://127.0.0.1:9000"
    edge_token: str | None = None
    upstream_timeout: float = 2.0


class FlowRingAppServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        static_root: Path,
        config: AppConfig,
    ) -> None:
        self.app_config = config
        handler = partial(FlowRingAppHandler, directory=str(static_root))
        super().__init__(server_address, handler)


class FlowRingAppHandler(SimpleHTTPRequestHandler):
    server_version = "FlowRingApp/1.0"

    @property
    def config(self) -> AppConfig:
        return self.server.app_config  # type: ignore[attr-defined]

    def log_message(self, fmt: str, *args: Any) -> None:
        LOG.info("client=%s " + fmt, self.client_address[0], *args)

    def end_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'")
        super().end_headers()

    def do_GET(self) -> None:  # noqa: N802 - stdlib handler API
        route = self.path.partition("?")[0]
        if route == "/api/ring/status":
            self._proxy("GET", "/v1/ring/status")
            return
        if route == "/health":
            self._send_json(HTTPStatus.OK, {"ok": True})
            return
        if route == "/":
            self.path = "/index.html"
        super().do_GET()

    def do_PUT(self) -> None:  # noqa: N802 - stdlib handler API
        route = self.path.partition("?")[0]
        if route != "/api/ring/bank":
            self._send_json(HTTPStatus.NOT_FOUND, {"detail": "not_found"})
            return

        try:
            body = self._read_json()
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"detail": str(exc)})
            return

        if not isinstance(body, dict) or body.get("bank") not in {"performance", "dj"}:
            self._send_json(HTTPStatus.BAD_REQUEST, {"detail": "invalid_bank"})
            return
        self._proxy("PUT", "/v1/ring/bank", {"bank": body["bank"]})

    def _read_json(self) -> Any:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("invalid_content_length") from exc
        if length <= 0 or length > MAX_REQUEST_BYTES:
            raise ValueError("invalid_request_size")
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("invalid_json") from exc

    def _proxy(self, method: str, path: str, payload: dict[str, Any] | None = None) -> None:
        headers = {"Accept": "application/json"}
        data = None
        if payload is not None:
            data = json.dumps(payload, separators=(",", ":")).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if self.config.edge_token:
            headers["X-Edge-Token"] = self.config.edge_token

        request = Request(
            f"{self.config.edge_url.rstrip('/')}{path}",
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with DIRECT_OPENER.open(request, timeout=self.config.upstream_timeout) as response:
                raw = response.read()
                parsed = json.loads(raw.decode("utf-8"))
                self._send_json(response.status, parsed)
        except HTTPError as exc:
            try:
                parsed = json.loads(exc.read().decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                parsed = {"detail": "edge_agent_error"}
            self._send_json(exc.code, parsed)
        except (URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            LOG.warning("Edge Agent request failed: %s", exc)
            self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"detail": "edge_agent_unreachable"})

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=os.getenv("FLOW_RING_APP_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("FLOW_RING_APP_PORT", "8765")))
    parser.add_argument("--edge-url", default=os.getenv("FLOW_RING_EDGE_URL", "http://127.0.0.1:9000"))
    parser.add_argument("--static-root", type=Path, default=Path(__file__).with_name("static"))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    config = AppConfig(
        edge_url=args.edge_url,
        edge_token=os.getenv("FLOW_RING_EDGE_TOKEN") or None,
    )
    server = FlowRingAppServer((args.host, args.port), args.static_root.resolve(), config)
    LOG.info("Flow Ring App listening on http://%s:%d", args.host, args.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
