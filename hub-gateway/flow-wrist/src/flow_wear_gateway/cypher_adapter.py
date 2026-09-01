from __future__ import annotations

import argparse
import asyncio
import time
from contextlib import suppress
from pathlib import Path
from typing import Any

from flow_wear_gateway.cypher_client import CypherClient
from flow_wear_gateway.model import WristCommand
from flow_wear_gateway.music_catalog import MusicCatalog, Track
from flow_wear_gateway.protocol.engine_ipc_v1 import CAPABILITIES, decode_line, encode_line


class CypherEngineAdapter:
    """Engine IPC v1 server isolated from all Ring gesture/effect code."""

    def __init__(
        self,
        socket_path: Path,
        catalog: MusicCatalog,
        cypher: CypherClient,
        *,
        transition_seconds: float = 12.0,
    ) -> None:
        self.socket_path = socket_path
        self.catalog = catalog
        self.cypher = cypher
        self.transition_seconds = transition_seconds
        self.server: asyncio.AbstractServer | None = None
        self._transition_lock = asyncio.Lock()

    async def start(self) -> None:
        self.socket_path.parent.mkdir(parents=True, exist_ok=True)
        self.socket_path.unlink(missing_ok=True)
        self.server = await asyncio.start_unix_server(self._client, str(self.socket_path))
        self.socket_path.chmod(0o660)

    async def serve_forever(self) -> None:
        if self.server is None:
            await self.start()
        assert self.server is not None
        async with self.server:
            await self.server.serve_forever()

    async def close(self) -> None:
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()
        self.socket_path.unlink(missing_ok=True)

    async def _client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        write_lock = asyncio.Lock()
        tasks: set[asyncio.Task[None]] = set()
        try:
            while line := await reader.readline():
                message = decode_line(line)
                kind = message["kind"]
                if kind == "hello":
                    await _send(writer, write_lock, {"v": 1, "kind": "hello_ok", "server": "music-engine", "capabilities": CAPABILITIES})
                elif kind == "get_state":
                    current = await self._current()
                    if current is None:
                        raise RuntimeError("Cypher current song is absent or missing from music catalog")
                    await _send(writer, write_lock, {"v": 1, "kind": "state", "request_id": message["request_id"], "current": current.music.to_dict()})
                elif kind == "set_direction":
                    task = asyncio.create_task(self._direction(message, writer, write_lock))
                    tasks.add(task)
                    task.add_done_callback(tasks.discard)
                else:
                    raise ValueError(f"unsupported Engine IPC message: {kind}")
        finally:
            for task in tasks:
                task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            writer.close()
            with suppress(Exception):
                await writer.wait_closed()

    async def _current(self) -> Track | None:
        state = await self.cypher.state()
        return self.catalog.by_id.get(str(state.get("current_song_id")))

    async def _direction(
        self,
        message: dict[str, Any],
        writer: asyncio.StreamWriter,
        write_lock: asyncio.Lock,
    ) -> None:
        request_id = str(message.get("request_id", ""))
        try:
            command = WristCommand(1, int(message["wrist_command_id"]), str(message["op"]), message["value"])
            if self._transition_lock.locked():
                await _rejected(writer, write_lock, request_id, "engine_error")
                return
            async with self._transition_lock:
                state = await self.cypher.state()
                target = self.catalog.select(command, state.get("current_song_id"))
                if target is None or not await self.cypher.validate(target.song_id):
                    await _rejected(writer, write_lock, request_id, "no_candidate")
                    return
                eta_ms = int(self.transition_seconds * 1000)
                await _send(writer, write_lock, {"v": 1, "kind": "accepted", "request_id": request_id, "target": target.music.to_dict(), "eta_ms": eta_ms})
                await _send(writer, write_lock, {"v": 1, "kind": "progress", "request_id": request_id, "phase": "preparing", "eta_ms": eta_ms})
                await self.cypher.transition(target.song_id, self.transition_seconds)
                await _send(writer, write_lock, {"v": 1, "kind": "progress", "request_id": request_id, "phase": "transitioning", "eta_ms": eta_ms})
                await self._wait_completed(target, request_id, writer, write_lock)
        except asyncio.CancelledError:
            raise
        except Exception:
            await _rejected(writer, write_lock, request_id, "engine_error")

    async def _wait_completed(
        self,
        target: Track,
        request_id: str,
        writer: asyncio.StreamWriter,
        write_lock: asyncio.Lock,
    ) -> None:
        started = time.monotonic()
        deadline = started + max(20.0, self.transition_seconds + 8.0)
        last_eta = int(self.transition_seconds * 1000)
        while time.monotonic() < deadline:
            state = await self.cypher.state()
            if str(state.get("current_song_id")) == str(target.song_id) and not state.get("in_transition"):
                await _send(writer, write_lock, {"v": 1, "kind": "completed", "request_id": request_id, "current": target.music.to_dict()})
                return
            eta = max(0, int((self.transition_seconds - (time.monotonic() - started)) * 1000))
            if eta < last_eta:
                last_eta = eta
                await _send(writer, write_lock, {"v": 1, "kind": "progress", "request_id": request_id, "phase": "transitioning", "eta_ms": eta})
            await asyncio.sleep(0.5)
        raise TimeoutError("Cypher transition did not complete")


async def _send(writer: asyncio.StreamWriter, lock: asyncio.Lock, message: dict[str, Any]) -> None:
    async with lock:
        writer.write(encode_line(message))
        await writer.drain()


async def _rejected(writer: asyncio.StreamWriter, lock: asyncio.Lock, request_id: str, error: str) -> None:
    await _send(writer, lock, {"v": 1, "kind": "rejected", "request_id": request_id, "error": error})


def main() -> None:
    parser = argparse.ArgumentParser(description="Flow Wear adapter for the Cypher music engine")
    parser.add_argument("--socket", type=Path, default=Path("/run/flow-wear/engine.sock"))
    parser.add_argument("--cypher-socket", type=Path, default=Path("/tmp/cypher-audio.sock"))
    parser.add_argument("--catalog", type=Path, default=Path("/etc/flow-wear/music-catalog.json"))
    parser.add_argument("--transition-seconds", type=float, default=12.0)
    args = parser.parse_args()
    adapter = CypherEngineAdapter(args.socket, MusicCatalog.load(args.catalog), CypherClient(args.cypher_socket), transition_seconds=args.transition_seconds)
    try:
        asyncio.run(adapter.serve_forever())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

