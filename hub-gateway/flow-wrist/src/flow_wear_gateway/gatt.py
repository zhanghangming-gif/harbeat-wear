from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Protocol

from flow_wear_gateway.model import Snapshot
from flow_wear_gateway.protocol.ble_v1 import (
    CATALOG_UUID,
    COMMAND_UUID,
    FLOW_SERVICE_UUID,
    HUB_STATE_UUID,
    encode_catalog,
    encode_snapshot,
)

CommandHandler = Callable[[bytes], Awaitable[Snapshot]]


class RemoteGattPort(Protocol):
    async def require_encrypted(self) -> None: ...

    async def discover_service(self, service_uuid: str) -> None: ...

    async def subscribe_indications(
        self, characteristic_uuid: str, handler: Callable[[bytes], Awaitable[None]]
    ) -> None: ...

    async def write_with_response(self, characteristic_uuid: str, payload: bytes) -> None: ...


class GattSession:
    """Frozen BLE v1 initialization order, independent from D-Bus details."""

    def __init__(self, port: RemoteGattPort, command_handler: CommandHandler) -> None:
        self.port = port
        self.command_handler = command_handler
        self.ready = False
        self._write_lock = asyncio.Lock()
        self._command_lock = asyncio.Lock()
        self._business_ack_published = asyncio.Event()
        self._business_ack_published.set()

    async def initialize(self, initial_snapshot: Snapshot) -> None:
        self.ready = False
        await self.port.require_encrypted()
        await self.port.discover_service(FLOW_SERVICE_UUID)
        await self.port.subscribe_indications(COMMAND_UUID, self._on_command)
        await self.port.write_with_response(CATALOG_UUID, encode_catalog())
        await self.port.write_with_response(HUB_STATE_UUID, encode_snapshot(initial_snapshot))
        self.ready = True

    async def publish(self, snapshot: Snapshot) -> None:
        if not self.ready:
            raise RuntimeError("GATT session is not ready")
        # Engine progress can arrive immediately after its accepted response.
        # Hold those writes until the matching business ACK is on the Wrist,
        # then serialize every State write to preserve revision order in BlueZ.
        await self._business_ack_published.wait()
        await self._write_snapshot(snapshot)

    async def _on_command(self, payload: bytes) -> None:
        async with self._command_lock:
            self._business_ack_published.clear()
            try:
                snapshot = await self.command_handler(payload)
                await self._write_snapshot(snapshot)
            finally:
                self._business_ack_published.set()

    async def _write_snapshot(self, snapshot: Snapshot) -> None:
        async with self._write_lock:
            await self.port.write_with_response(HUB_STATE_UUID, encode_snapshot(snapshot))
