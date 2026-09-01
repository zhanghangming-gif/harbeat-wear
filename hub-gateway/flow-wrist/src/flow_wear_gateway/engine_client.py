from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from flow_wear_gateway.model import EngineEvent, EngineSubmission, MusicState, Phase, WristCommand
from flow_wear_gateway.protocol.engine_ipc_v1 import (
    decode_line,
    encode_line,
    hello_message,
    state_from_message,
    validate_hello,
)

EventHandler = Callable[[EngineEvent], Awaitable[None]]
DisconnectHandler = Callable[[Exception | None], Awaitable[None]]


class EngineProtocolError(RuntimeError):
    pass


class EngineClient:
    """Single-flight Engine IPC v1 client.

    V0.1 intentionally allows only one accepted transition at a time. The
    controller enforces that rule, while this class owns NDJSON framing and
    correlates asynchronous progress with the active request.
    """

    def __init__(
        self,
        socket_path: Path,
        *,
        ack_timeout: float = 0.4,
        max_line_bytes: int = 16384,
        event_handler: EventHandler | None = None,
        disconnect_handler: DisconnectHandler | None = None,
    ) -> None:
        self.socket_path = socket_path
        self.ack_timeout = ack_timeout
        self.max_line_bytes = max_line_bytes
        self.event_handler = event_handler
        self.disconnect_handler = disconnect_handler
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._reader_task: asyncio.Task[None] | None = None
        self._pending: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self._hello: asyncio.Future[dict[str, Any]] | None = None
        self._write_lock = asyncio.Lock()
        self.connected = False

    async def connect(self) -> None:
        if self.connected:
            return
        self._reader, self._writer = await asyncio.open_unix_connection(str(self.socket_path))
        loop = asyncio.get_running_loop()
        self._hello = loop.create_future()
        self._reader_task = asyncio.create_task(self._reader_loop(), name="flow-engine-reader")
        await self._send(hello_message())
        try:
            response = await asyncio.wait_for(self._hello, timeout=self.ack_timeout)
            validate_hello(response)
        except Exception:
            await self.close()
            raise
        self.connected = True

    async def close(self) -> None:
        self.connected = False
        current = asyncio.current_task()
        task = self._reader_task
        self._reader_task = None
        if task is not None and task is not current:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        if self._writer is not None:
            self._writer.close()
            await self._writer.wait_closed()
        self._reader = None
        self._writer = None
        for future in self._pending.values():
            if not future.done():
                future.set_exception(ConnectionError("engine disconnected"))
        self._pending.clear()

    async def get_state(self) -> MusicState:
        request_id = self._request_id()
        response = await self._request(
            {"v": 1, "kind": "get_state", "request_id": request_id}, request_id
        )
        if response.get("kind") != "state":
            raise EngineProtocolError("get_state did not return state")
        return state_from_message(response)

    async def submit(self, command: WristCommand) -> EngineSubmission:
        request_id = self._request_id()
        response = await self._request(
            {
                "v": 1,
                "kind": "set_direction",
                "request_id": request_id,
                "wrist_command_id": command.command_id,
                "op": command.operation,
                "value": command.value,
                "received_at_ms": int(time.time() * 1000),
            },
            request_id,
        )
        kind = response.get("kind")
        if kind == "accepted":
            return EngineSubmission(
                request_id=request_id,
                accepted=True,
                target=MusicState.from_dict(response.get("target")),
                eta_ms=_eta(response),
            )
        if kind == "rejected":
            return EngineSubmission(
                request_id=request_id,
                accepted=False,
                error=_engine_error(response.get("error")),
            )
        raise EngineProtocolError(f"unexpected engine response: {kind}")

    async def _request(self, message: dict[str, Any], request_id: str) -> dict[str, Any]:
        if not self.connected:
            raise ConnectionError("engine is not connected")
        loop = asyncio.get_running_loop()
        future: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._pending[request_id] = future
        try:
            await self._send(message)
            return await asyncio.wait_for(future, timeout=self.ack_timeout)
        finally:
            self._pending.pop(request_id, None)

    async def _send(self, message: dict[str, Any]) -> None:
        if self._writer is None:
            raise ConnectionError("engine writer is unavailable")
        data = encode_line(message, self.max_line_bytes)
        async with self._write_lock:
            self._writer.write(data)
            await self._writer.drain()

    async def _reader_loop(self) -> None:
        error: Exception | None = None
        try:
            assert self._reader is not None
            while True:
                line = await self._reader.readline()
                if not line:
                    break
                message = decode_line(line, self.max_line_bytes)
                if message["kind"] == "hello_ok" and self._hello is not None:
                    if not self._hello.done():
                        self._hello.set_result(message)
                    continue
                request_id = message.get("request_id")
                if not isinstance(request_id, str):
                    raise EngineProtocolError("engine event missing request_id")
                future = self._pending.get(request_id)
                if future is not None and not future.done():
                    future.set_result(message)
                    continue
                event = _event_from_message(message)
                if self.event_handler is not None:
                    await self.event_handler(event)
        except asyncio.CancelledError:
            return
        except Exception as exc:
            error = exc
        finally:
            self.connected = False
            if self.disconnect_handler is not None:
                await self.disconnect_handler(error)

    @staticmethod
    def _request_id() -> str:
        return "gw-" + uuid.uuid4().hex


def _eta(message: dict[str, Any]) -> int:
    value = message.get("eta_ms", 0)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise EngineProtocolError("invalid eta_ms")
    return value


def _engine_error(value: object) -> str:
    return value if value in {"no_candidate", "engine_error", "protocol_error"} else "engine_error"


def _event_from_message(message: dict[str, Any]) -> EngineEvent:
    kind = message.get("kind")
    request_id = str(message["request_id"])
    if kind == "progress":
        phase_value = message.get("phase")
        if phase_value not in {"preparing", "transitioning"}:
            raise EngineProtocolError("invalid progress phase")
        return EngineEvent(request_id, Phase(phase_value), eta_ms=_eta(message))
    if kind == "completed":
        return EngineEvent(
            request_id,
            Phase.COMPLETED,
            current=MusicState.from_dict(message.get("current")),
        )
    if kind == "rejected":
        return EngineEvent(request_id, Phase.REJECTED, error=_engine_error(message.get("error")))
    raise EngineProtocolError(f"unknown engine event: {kind}")

