from __future__ import annotations

import argparse
import asyncio
from contextlib import suppress
from pathlib import Path
from typing import Any

from flow_wear_gateway.model import STYLES, MusicState
from flow_wear_gateway.protocol.engine_ipc_v1 import CAPABILITIES, decode_line, encode_line


class FakeEngineServer:
    def __init__(self, socket_path: Path, transition_seconds: float = 12.0) -> None:
        self.socket_path = socket_path
        self.transition_seconds = transition_seconds
        self.current = MusicState(3, "hiphop", 96)
        self.server: asyncio.AbstractServer | None = None
        self.request_count = 0
        self._active_request: str | None = None

    async def start(self) -> None:
        self.socket_path.parent.mkdir(parents=True, exist_ok=True)
        self.socket_path.unlink(missing_ok=True)
        self.server = await asyncio.start_unix_server(self._client, str(self.socket_path))
        self.socket_path.chmod(0o660)

    async def close(self) -> None:
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()
        self.socket_path.unlink(missing_ok=True)

    async def serve_forever(self) -> None:
        if self.server is None:
            await self.start()
        assert self.server is not None
        async with self.server:
            await self.server.serve_forever()

    async def _client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        tasks: set[asyncio.Task[None]] = set()
        try:
            while line := await reader.readline():
                message = decode_line(line)
                kind = message["kind"]
                if kind == "hello":
                    await _send(
                        writer,
                        {
                            "v": 1,
                            "kind": "hello_ok",
                            "server": "music-engine",
                            "capabilities": CAPABILITIES,
                        },
                    )
                elif kind == "get_state":
                    await _send(
                        writer,
                        {
                            "v": 1,
                            "kind": "state",
                            "request_id": message["request_id"],
                            "current": self.current.to_dict(),
                        },
                    )
                elif kind == "set_direction":
                    if self._active_request is not None:
                        await _send(
                            writer,
                            {
                                "v": 1,
                                "kind": "rejected",
                                "request_id": message["request_id"],
                                "error": "engine_error",
                            },
                        )
                        continue
                    target = self._target(message)
                    if target is None:
                        await _send(
                            writer,
                            {
                                "v": 1,
                                "kind": "rejected",
                                "request_id": message["request_id"],
                                "error": "no_candidate",
                            },
                        )
                        continue
                    self.request_count += 1
                    self._active_request = str(message["request_id"])
                    await _send(
                        writer,
                        {
                            "v": 1,
                            "kind": "accepted",
                            "request_id": message["request_id"],
                            "target": target.to_dict(),
                            "eta_ms": int(self.transition_seconds * 1000),
                        },
                    )
                    task = asyncio.create_task(
                        self._transition(writer, str(message["request_id"]), target)
                    )
                    tasks.add(task)
                    task.add_done_callback(tasks.discard)
                else:
                    raise ValueError(f"unsupported fake engine message: {kind}")
        finally:
            for task in tasks:
                task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            writer.close()
            with suppress(Exception):
                await writer.wait_closed()

    def _target(self, message: dict[str, Any]) -> MusicState | None:
        operation = message.get("op")
        value = message.get("value")
        if operation == "set_energy" and isinstance(value, int) and 1 <= value <= 5:
            return MusicState(value, self.current.style, 78 + value * 6)
        if operation == "set_style" and value in STYLES:
            return MusicState(self.current.energy, str(value), self.current.bpm)
        return None

    async def _transition(
        self, writer: asyncio.StreamWriter, request_id: str, target: MusicState
    ) -> None:
        try:
            half = max(0.01, self.transition_seconds / 2)
            await _send(
                writer,
                {
                    "v": 1,
                    "kind": "progress",
                    "request_id": request_id,
                    "phase": "preparing",
                    "eta_ms": int(self.transition_seconds * 1000),
                },
            )
            await asyncio.sleep(half)
            await _send(
                writer,
                {
                    "v": 1,
                    "kind": "progress",
                    "request_id": request_id,
                    "phase": "transitioning",
                    "eta_ms": int(half * 1000),
                },
            )
            await asyncio.sleep(half)
            self.current = target
            await _send(
                writer,
                {
                    "v": 1,
                    "kind": "completed",
                    "request_id": request_id,
                    "current": target.to_dict(),
                },
            )
        finally:
            self._active_request = None


async def _send(writer: asyncio.StreamWriter, message: dict[str, Any]) -> None:
    writer.write(encode_line(message))
    await writer.drain()


def main() -> None:
    parser = argparse.ArgumentParser(description="Flow Wear Engine IPC v1 simulator")
    parser.add_argument("--socket", type=Path, default=Path("/run/flow-wear/engine.sock"))
    parser.add_argument("--transition-seconds", type=float, default=12.0)
    args = parser.parse_args()
    server = FakeEngineServer(args.socket, args.transition_seconds)
    try:
        asyncio.run(server.serve_forever())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

