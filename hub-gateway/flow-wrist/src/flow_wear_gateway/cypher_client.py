from __future__ import annotations

import asyncio
import json
import socket
import struct
from pathlib import Path
from typing import Any


class CypherClient:
    """Client for Cypher's existing 4-byte-length-prefixed JSON socket."""

    def __init__(self, socket_path: Path = Path("/tmp/cypher-audio.sock"), timeout: float = 2.0) -> None:
        self.socket_path = socket_path
        self.timeout = timeout

    async def state(self) -> dict[str, Any]:
        return await self.command({"cmd": "state"})

    async def validate(self, song_id: int | str) -> bool:
        response = await self.command({"cmd": "validate_cache", "song_id": song_id})
        return bool(response.get("ok"))

    async def transition(self, song_id: int | str, fade_seconds: float) -> dict[str, Any]:
        return await self.command(
            {"cmd": "xfade", "to_song_id": song_id, "fade_sec": fade_seconds, "style": "smooth"},
            timeout=max(self.timeout, 10.0),
        )

    async def command(self, payload: dict[str, Any], timeout: float | None = None) -> dict[str, Any]:
        return await asyncio.to_thread(self._command, payload, timeout or self.timeout)

    def _command(self, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if len(body) > 1024 * 1024:
            raise ValueError("Cypher command too large")
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(timeout)
            client.connect(str(self.socket_path))
            client.sendall(struct.pack(">I", len(body)) + body)
            size = struct.unpack(">I", _recv_exact(client, 4))[0]
            if size > 1024 * 1024:
                raise ValueError("Cypher response too large")
            response = json.loads(_recv_exact(client, size).decode("utf-8"))
        if not isinstance(response, dict):
            raise ValueError("Cypher response is not an object")
        return response


def _recv_exact(client: socket.socket, size: int) -> bytes:
    result = bytearray()
    while len(result) < size:
        chunk = client.recv(size - len(result))
        if not chunk:
            raise ConnectionError("Cypher socket closed early")
        result.extend(chunk)
    return bytes(result)

