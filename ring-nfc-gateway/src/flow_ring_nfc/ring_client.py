from __future__ import annotations

import json
import socket
import struct
from pathlib import Path
from typing import Any


class RingGatewayClient:
    def __init__(self, socket_path: Path, timeout: float = 1.0) -> None:
        self.socket_path = socket_path
        self.timeout = timeout

    @staticmethod
    def _recv_exact(sock: socket.socket, size: int) -> bytes:
        chunks = bytearray()
        while len(chunks) < size:
            chunk = sock.recv(size - len(chunks))
            if not chunk:
                raise ConnectionError("ring gateway closed the connection")
            chunks.extend(chunk)
        return bytes(chunks)

    def status(self) -> dict[str, Any]:
        body = b'{"cmd":"status"}'
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(self.timeout)
            sock.connect(str(self.socket_path))
            sock.sendall(struct.pack(">I", len(body)) + body)
            length = struct.unpack(">I", self._recv_exact(sock, 4))[0]
            if not 0 < length <= 65536:
                raise ValueError("invalid ring gateway response length")
            response = json.loads(self._recv_exact(sock, length).decode("utf-8"))
        if not isinstance(response, dict):
            raise ValueError("invalid ring gateway response")
        return response
