from __future__ import annotations

import asyncio
import time
from typing import Any

from dbus_next import BusType, Variant
from dbus_next.aio import MessageBus

from flow_wear_gateway.bluez.agent import NoInputNoOutputAgent
from flow_wear_gateway.pairing import BluetoothUnavailable, PairingCandidate, select_candidate
from flow_wear_gateway.protocol.ble_v1 import FLOW_SERVICE_UUID

BLUEZ = "org.bluez"
OBJECT_MANAGER = "org.freedesktop.DBus.ObjectManager"
PROPERTIES = "org.freedesktop.DBus.Properties"
ADAPTER = "org.bluez.Adapter1"
DEVICE = "org.bluez.Device1"
AGENT_MANAGER = "org.bluez.AgentManager1"
AGENT_PATH = "/com/flowwear/Agent"
PAIR_TIMEOUT_SECONDS = 30.0


class BlueZManager:
    def __init__(
        self,
        adapter_path: str = "/org/bluez/hci0",
        *,
        pair_window_seconds: int = 120,
        timeout: float = 5.0,
    ) -> None:
        self.adapter_path = adapter_path
        self.pair_window_seconds = pair_window_seconds
        self.timeout = timeout
        self.bus: MessageBus | None = None
        self._manager = None
        self._adapter = None
        self._adapter_properties = None
        self._agent_manager = None

    async def connect(self) -> None:
        self.bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
        try:
            root = await self._proxy("/")
            self._manager = root.get_interface(OBJECT_MANAGER)
            adapter = await self._proxy(self.adapter_path)
            self._adapter = adapter.get_interface(ADAPTER)
            self._adapter_properties = adapter.get_interface(PROPERTIES)
            agent_root = await self._proxy("/org/bluez")
            self._agent_manager = agent_root.get_interface(AGENT_MANAGER)
        except Exception as exc:
            self.bus.disconnect()
            self.bus = None
            raise BluetoothUnavailable(f"BlueZ adapter unavailable: {self.adapter_path}") from exc

    async def close(self) -> None:
        if self.bus is not None:
            self.bus.disconnect()
            self.bus = None

    async def controller_available(self) -> bool:
        try:
            if self.bus is None:
                await self.connect()
            assert self._adapter_properties is not None
            await self._call(self._adapter_properties.call_get(ADAPTER, "Address"))
            return True
        except (BluetoothUnavailable, asyncio.TimeoutError, OSError):
            return False

    async def open_pair_window(self) -> PairingCandidate:
        if self.bus is None:
            await self.connect()
        assert self.bus is not None
        assert self._adapter is not None
        assert self._adapter_properties is not None
        assert self._agent_manager is not None
        discovering = False
        registered = False
        agent: NoInputNoOutputAgent | None = None
        candidate: PairingCandidate | None = None
        try:
            await self._set_adapter("Powered", Variant("b", True))
            await self._set_adapter("Pairable", Variant("b", True))
            await self._call(
                self._adapter.call_set_discovery_filter(
                    {
                        "UUIDs": Variant("as", [FLOW_SERVICE_UUID]),
                        "Transport": Variant("s", "le"),
                        "DuplicateData": Variant("b", False),
                    }
                )
            )
            await self._call(self._adapter.call_start_discovery())
            discovering = True
            candidate = await self._wait_for_candidate()
            await self._call(self._adapter.call_stop_discovery())
            discovering = False

            agent = NoInputNoOutputAgent(candidate.object_path)
            self.bus.export(AGENT_PATH, agent)
            await self._call(
                self._agent_manager.call_register_agent(AGENT_PATH, "NoInputNoOutput")
            )
            registered = True
            await self._call(self._agent_manager.call_request_default_agent(AGENT_PATH))
            device = await self._proxy(candidate.object_path)
            await asyncio.wait_for(
                device.get_interface(DEVICE).call_pair(),
                timeout=PAIR_TIMEOUT_SECONDS,
            )
            return candidate
        finally:
            if discovering:
                try:
                    await self._call(self._adapter.call_stop_discovery())
                except Exception:
                    pass
            try:
                await self._set_adapter("Pairable", Variant("b", False))
            except Exception:
                pass
            if registered:
                try:
                    await self._call(self._agent_manager.call_unregister_agent(AGENT_PATH))
                except Exception:
                    pass
            if agent is not None:
                self.bus.unexport(AGENT_PATH, agent)

    async def connect_device(self, device_path: str) -> None:
        device = await self._proxy(device_path)
        interface = device.get_interface(DEVICE)
        await self._call(interface.call_connect())
        await self._wait_device_property(device_path, "ServicesResolved", True, 10.0)

    async def disconnect_device(self, device_path: str) -> None:
        device = await self._proxy(device_path)
        await self._call(device.get_interface(DEVICE).call_disconnect())

    async def remove_device(self, device_path: str) -> None:
        assert self._adapter is not None
        await self._call(self._adapter.call_remove_device(device_path))

    async def find_device(self, identity_address: str) -> str | None:
        objects = await self.managed_objects()
        for path, interfaces in objects.items():
            properties = interfaces.get(DEVICE)
            if properties and str(_value(properties.get("Address", ""))).upper() == identity_address.upper():
                return str(path)
        return None

    async def device_connected(self, device_path: str) -> bool:
        objects = await self.managed_objects()
        properties = objects.get(device_path, {}).get(DEVICE, {})
        return _value(properties.get("Connected")) is True

    async def managed_objects(self) -> dict[str, dict[str, dict[str, Variant]]]:
        if self._manager is None:
            raise BluetoothUnavailable("BlueZ manager is not connected")
        return await self._call(self._manager.call_get_managed_objects())

    async def _wait_for_candidate(self) -> PairingCandidate:
        deadline = time.monotonic() + self.pair_window_seconds
        first_seen = 0.0
        best: PairingCandidate | None = None
        while time.monotonic() < deadline:
            objects = await self.managed_objects()
            candidates = _candidates(objects)
            selected = select_candidate(candidates)
            if selected is not None:
                if best is None or selected.rssi > best.rssi:
                    best = selected
                if first_seen == 0.0:
                    first_seen = time.monotonic()
                if time.monotonic() - first_seen >= 2.0:
                    return best
            await asyncio.sleep(0.25)
        if best is None:
            raise LookupError("no Flow Wrist found during pairing window")
        return best

    async def _wait_device_property(
        self, device_path: str, name: str, expected: object, timeout: float
    ) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            objects = await self.managed_objects()
            properties = objects.get(device_path, {}).get(DEVICE, {})
            if _value(properties.get(name)) == expected:
                return
            await asyncio.sleep(0.2)
        raise TimeoutError(f"device property did not become {name}={expected}")

    async def _set_adapter(self, name: str, value: Variant) -> None:
        assert self._adapter_properties is not None
        await self._call(self._adapter_properties.call_set(ADAPTER, name, value))

    async def _proxy(self, path: str):  # type: ignore[no-untyped-def]
        if self.bus is None:
            raise BluetoothUnavailable("BlueZ bus is not connected")
        introspection = await self._call(self.bus.introspect(BLUEZ, path))
        return self.bus.get_proxy_object(BLUEZ, path, introspection)

    async def _call(self, awaitable):  # type: ignore[no-untyped-def]
        return await asyncio.wait_for(awaitable, timeout=self.timeout)


def _value(value: Any) -> Any:
    return value.value if isinstance(value, Variant) else value


def _candidates(
    objects: dict[str, dict[str, dict[str, Variant]]],
) -> list[PairingCandidate]:
    result: list[PairingCandidate] = []
    for path, interfaces in objects.items():
        properties = interfaces.get(DEVICE)
        if not properties:
            continue
        result.append(
            PairingCandidate(
                object_path=str(path),
                name=str(_value(properties.get("Name", ""))),
                address=str(_value(properties.get("Address", ""))),
                rssi=int(_value(properties.get("RSSI", -127))),
                service_uuids=tuple(str(item).lower() for item in _value(properties.get("UUIDs", []))),
            )
        )
    return result
