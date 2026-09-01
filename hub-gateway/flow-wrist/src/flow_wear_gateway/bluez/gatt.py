from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from dbus_next import Variant

from flow_wear_gateway.bluez.manager import (
    BLUEZ,
    DEVICE,
    PROPERTIES,
    BlueZManager,
    _value,
)
from flow_wear_gateway.protocol.ble_v1 import (
    CATALOG_UUID,
    COMMAND_UUID,
    FLOW_SERVICE_UUID,
    HUB_STATE_UUID,
)

GATT_SERVICE = "org.bluez.GattService1"
GATT_CHARACTERISTIC = "org.bluez.GattCharacteristic1"


class BlueZRemoteGatt:
    """RemoteGattPort backed by BlueZ proxy objects."""

    def __init__(self, manager: BlueZManager, device_path: str, timeout: float = 5.0) -> None:
        self.manager = manager
        self.device_path = device_path
        self.timeout = timeout
        self._service_path = ""
        self._characteristic_paths: dict[str, str] = {}
        self._signal_refs: list[tuple[Any, Any]] = []

    async def require_encrypted(self) -> None:
        objects = await self.manager.managed_objects()
        properties = objects.get(self.device_path, {}).get(DEVICE, {})
        if _value(properties.get("Connected")) is not True:
            raise RuntimeError("Wrist is not connected")
        if _value(properties.get("Paired")) is not True:
            raise RuntimeError("Wrist link is not bonded")

    async def discover_service(self, service_uuid: str) -> None:
        objects = await self.manager.managed_objects()
        for path, interfaces in objects.items():
            properties = interfaces.get(GATT_SERVICE)
            if (
                properties
                and str(path).startswith(self.device_path + "/")
                and str(_value(properties.get("UUID", ""))).lower() == service_uuid.lower()
            ):
                self._service_path = str(path)
                break
        if not self._service_path:
            raise RuntimeError(f"required service missing: {FLOW_SERVICE_UUID}")
        required = {COMMAND_UUID, HUB_STATE_UUID, CATALOG_UUID}
        for path, interfaces in objects.items():
            properties = interfaces.get(GATT_CHARACTERISTIC)
            if not properties or not str(path).startswith(self._service_path + "/"):
                continue
            uuid = str(_value(properties.get("UUID", ""))).lower()
            if uuid in required:
                self._characteristic_paths[uuid] = str(path)
        missing = required - self._characteristic_paths.keys()
        if missing:
            raise RuntimeError(f"required characteristic missing: {sorted(missing)[0]}")

    async def subscribe_indications(
        self,
        characteristic_uuid: str,
        handler: Callable[[bytes], Awaitable[None]],
    ) -> None:
        proxy = await self._characteristic_proxy(characteristic_uuid)
        characteristic = proxy.get_interface(GATT_CHARACTERISTIC)
        properties = proxy.get_interface(PROPERTIES)

        def changed(interface: str, values: dict[str, Variant], invalidated: list[str]) -> None:
            del invalidated
            if interface != GATT_CHARACTERISTIC or "Value" not in values:
                return
            payload = bytes(_value(values["Value"]))
            if 1 <= len(payload) <= 192:
                asyncio.create_task(handler(payload))

        properties.on_properties_changed(changed)
        self._signal_refs.append((properties, changed))
        await asyncio.wait_for(characteristic.call_start_notify(), timeout=self.timeout)

    async def write_with_response(self, characteristic_uuid: str, payload: bytes) -> None:
        if len(payload) > 512:
            raise ValueError("GATT payload exceeds 512 bytes")
        proxy = await self._characteristic_proxy(characteristic_uuid)
        characteristic = proxy.get_interface(GATT_CHARACTERISTIC)
        await asyncio.wait_for(
            characteristic.call_write_value(payload, {"type": Variant("s", "request")}),
            timeout=self.timeout,
        )

    async def _characteristic_proxy(self, uuid: str):  # type: ignore[no-untyped-def]
        path = self._characteristic_paths.get(uuid.lower())
        if path is None:
            raise RuntimeError(f"required characteristic missing: {uuid}")
        if self.manager.bus is None:
            raise RuntimeError("BlueZ bus is disconnected")
        introspection = await asyncio.wait_for(
            self.manager.bus.introspect(BLUEZ, path), timeout=self.timeout
        )
        return self.manager.bus.get_proxy_object(BLUEZ, path, introspection)

