from __future__ import annotations

import argparse
import asyncio
import json
import logging
import signal
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from flow_wear_gateway.bluez.gatt import BlueZRemoteGatt
from flow_wear_gateway.bluez.manager import BlueZManager
from flow_wear_gateway.config import Settings
from flow_wear_gateway.controller import GatewayController
from flow_wear_gateway.engine_client import EngineClient
from flow_wear_gateway.event_log import EventLogger
from flow_wear_gateway.gatt import GattSession
from flow_wear_gateway.model import EngineEvent, MusicState, Snapshot, WristCommand
from flow_wear_gateway.pairing import BluetoothUnavailable, reconnect_delay
from flow_wear_gateway.protocol.ble_v1 import decode_command
from flow_wear_gateway.store import AtomicStateStore, PersistedState


class GatewayRuntime:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.store = AtomicStateStore(settings.state_file)
        try:
            self.persisted = self.store.load()
        except ValueError:
            self.persisted = PersistedState()
        fallback = self.persisted.current or MusicState(3, "hiphop", 96)
        self.controller = GatewayController(_OfflineEngine(), fallback)
        self.controller.ready = False
        self.engine: EngineClient | None = None
        self.bluez: BlueZManager | None = None
        self.gatt_session: GattSession | None = None
        self.engine_state = "offline"
        self.ble_state = "disabled" if settings.no_ble else "adapter_unavailable"
        self.events = EventLogger(settings.log_file)
        self.control_server: asyncio.AbstractServer | None = None
        self.stop_event = asyncio.Event()
        self._engine_disconnected = asyncio.Event()
        self._bluez_lock = asyncio.Lock()

    async def run(self) -> None:
        self.settings.control_socket.parent.mkdir(parents=True, exist_ok=True)
        self.settings.control_socket.unlink(missing_ok=True)
        self.control_server = await asyncio.start_unix_server(
            self._control_client, str(self.settings.control_socket)
        )
        self.settings.control_socket.chmod(0o660)
        self.events.emit("gateway_started", session_id=self.controller.session_id)
        engine_task = asyncio.create_task(self._engine_loop(), name="engine-reconnect")
        ble_task = asyncio.create_task(self._ble_loop(), name="wrist-reconnect")
        await self.stop_event.wait()
        engine_task.cancel()
        ble_task.cancel()
        await asyncio.gather(engine_task, ble_task, return_exceptions=True)
        if self.engine is not None:
            await self.engine.close()
        if self.bluez is not None:
            await self.bluez.close()
        if self.control_server is not None:
            self.control_server.close()
            await self.control_server.wait_closed()
        self.settings.control_socket.unlink(missing_ok=True)

    def stop(self) -> None:
        self.stop_event.set()

    async def _engine_loop(self) -> None:
        attempt = 0
        while not self.stop_event.is_set():
            self._engine_disconnected.clear()
            engine = EngineClient(
                self.settings.engine_socket,
                ack_timeout=self.settings.engine_ack_timeout_seconds,
                max_line_bytes=self.settings.max_ipc_line_bytes,
                event_handler=self._engine_event,
                disconnect_handler=self._engine_disconnect,
            )
            self.engine = engine
            try:
                self.engine_state = "connecting"
                await engine.connect()
                current = await engine.get_state()
                self.controller.engine = engine
                snapshot = self.controller.reconcile(current)
                self.engine_state = "ready"
                attempt = 0
                await self._snapshot(snapshot)
                self.events.emit("engine_ready", current=current.to_dict())
                await self._engine_disconnected.wait()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.events.emit("engine_connect_failed", error=str(exc))
            finally:
                self.controller.mark_engine_offline()
                self.engine_state = "offline"
                await engine.close()
            delay = reconnect_delay(attempt)
            attempt += 1
            try:
                await asyncio.wait_for(self.stop_event.wait(), timeout=delay)
            except asyncio.TimeoutError:
                pass

    async def _engine_event(self, event: EngineEvent) -> None:
        snapshot = await self.controller.handle_engine_event(event)
        if snapshot is not None:
            await self._snapshot(snapshot)

    async def _engine_disconnect(self, error: Exception | None) -> None:
        if error is not None:
            self.events.emit("engine_disconnected", error=str(error))
        self._engine_disconnected.set()

    async def _ble_loop(self) -> None:
        if self.settings.no_ble:
            self.ble_state = "disabled"
            return
        attempt = 0
        while not self.stop_event.is_set():
            try:
                if not self.controller.ready:
                    await asyncio.sleep(0.5)
                    continue
                async with self._bluez_lock:
                    if self.bluez is None:
                        self.bluez = BlueZManager(
                            self.settings.adapter_path,
                            pair_window_seconds=self.settings.pair_window_seconds,
                            timeout=self.settings.gatt_timeout_seconds,
                        )
                        await self.bluez.connect()
                    if not await self.bluez.controller_available():
                        raise BluetoothUnavailable("no usable Bluetooth controller")
                    if not self.persisted.identity_address:
                        self.ble_state = "unpaired"
                        await asyncio.sleep(1.0)
                        continue
                    device_path = await self.bluez.find_device(self.persisted.identity_address)
                    if device_path is None:
                        self.ble_state = "bond_not_found"
                        await asyncio.sleep(2.0)
                        continue
                    self.ble_state = "connecting"
                    await self.bluez.connect_device(device_path)
                    remote = BlueZRemoteGatt(
                        self.bluez, device_path, timeout=self.settings.gatt_timeout_seconds
                    )
                    session = GattSession(remote, self._handle_ble_payload)
                    self.gatt_session = session
                    self.ble_state = "syncing"
                    await session.initialize(self.controller.initial_snapshot())
                    self.ble_state = "ready"
                    attempt = 0
                    self.events.emit("wrist_ready", device_id=self.persisted.device_id)
                while await self.bluez.device_connected(device_path):
                    await asyncio.sleep(1.0)
                self.ble_state = "disconnected"
                self.gatt_session = None
            except asyncio.CancelledError:
                raise
            except BluetoothUnavailable as exc:
                self.ble_state = "adapter_unavailable"
                self.events.emit("bluetooth_unavailable", error=str(exc))
                if self.bluez is not None:
                    await self.bluez.close()
                    self.bluez = None
            except Exception as exc:
                self.ble_state = "recovering"
                self.gatt_session = None
                self.events.emit("wrist_connection_failed", error=str(exc))
            delay = reconnect_delay(attempt)
            attempt += 1
            try:
                await asyncio.wait_for(self.stop_event.wait(), timeout=delay)
            except asyncio.TimeoutError:
                pass

    async def _handle_ble_payload(self, payload: bytes) -> Snapshot:
        command = decode_command(payload)
        snapshot = await self.controller.handle_command(command)
        await self._snapshot(snapshot, publish=False)
        return snapshot

    async def _snapshot(self, snapshot: Snapshot, *, publish: bool = True) -> None:
        self.events.emit(
            "snapshot",
            revision=snapshot.revision,
            ack_id=snapshot.ack_id,
            phase=snapshot.phase.value,
            locked=snapshot.locked,
            eta_ms=snapshot.eta_ms,
            error=snapshot.error,
        )
        if snapshot.phase.value in {"idle", "completed"}:
            self.persisted = PersistedState(
                device_id=self.persisted.device_id,
                identity_address=self.persisted.identity_address,
                current=snapshot.current,
                last_sync_utc=datetime.now(timezone.utc).isoformat(),
            )
            self.store.save(self.persisted)
        if publish and self.gatt_session is not None and self.gatt_session.ready:
            try:
                await self.gatt_session.publish(snapshot)
            except Exception as exc:
                self.gatt_session.ready = False
                self.ble_state = "recovering"
                self.events.emit("snapshot_write_failed", error=str(exc))

    async def _control_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            line = await asyncio.wait_for(reader.readline(), timeout=2.0)
            request = json.loads(line.decode("utf-8"))
            response = await self._control_request(request)
        except Exception as exc:
            response = {"ok": False, "error": str(exc)}
        writer.write((json.dumps(response, ensure_ascii=False) + "\n").encode("utf-8"))
        await writer.drain()
        writer.close()
        with suppress(Exception):
            await writer.wait_closed()

    async def _control_request(self, request: Any) -> dict[str, Any]:
        if not isinstance(request, dict):
            raise ValueError("control request must be an object")
        command = request.get("command")
        if command == "status":
            return {"ok": True, **self.status()}
        if command == "doctor":
            return {
                "ok": True,
                "checks": {
                    "engine_ipc_v1": self.engine_state == "ready",
                    "bluetooth_adapter": self.ble_state not in {"adapter_unavailable", "disabled"},
                    "wrist_ready": self.ble_state == "ready" and self.controller.ready,
                },
                "note": "Bluetooth checks are expected to fail until an adapter is installed.",
            }
        if command == "pair":
            return await self._pair_wrist()
        if command == "unpair":
            return await self._unpair_wrist(str(request.get("device_id", "")))
        if command == "simulate_command":
            if self.ble_state == "ready":
                raise RuntimeError("simulation is disabled while a Wrist is READY")
            wrist = WristCommand(
                1,
                int(request.get("id")),
                str(request.get("op")),
                request.get("value"),
            )
            snapshot = await self.controller.handle_command(wrist)
            await self._snapshot(snapshot, publish=False)
            return {"ok": True, "snapshot": snapshot.to_dict()}
        raise ValueError(f"unsupported control command: {command}")

    async def _pair_wrist(self) -> dict[str, Any]:
        if self.settings.no_ble:
            raise BluetoothUnavailable("gateway was started with --no-ble")
        async with self._bluez_lock:
            if self.bluez is None:
                self.bluez = BlueZManager(
                    self.settings.adapter_path,
                    pair_window_seconds=self.settings.pair_window_seconds,
                    timeout=self.settings.gatt_timeout_seconds,
                )
                await self.bluez.connect()
            candidate = await self.bluez.open_pair_window()
            self.persisted = PersistedState(
                device_id=candidate.name,
                identity_address=candidate.address,
                current=self.controller.current,
                last_sync_utc=datetime.now(timezone.utc).isoformat(),
            )
            self.store.save(self.persisted)
            self.ble_state = "paired"
            self.events.emit(
                "wrist_paired", device_id=candidate.name, address=candidate.address
            )
            return {
                "ok": True,
                "device_id": candidate.name,
                "identity_address": candidate.address,
            }

    async def _unpair_wrist(self, device_id: str) -> dict[str, Any]:
        if not self.persisted.device_id or device_id != self.persisted.device_id:
            raise ValueError("device_id does not match the authorized Wrist")
        async with self._bluez_lock:
            if self.bluez is None:
                self.bluez = BlueZManager(
                    self.settings.adapter_path,
                    pair_window_seconds=self.settings.pair_window_seconds,
                    timeout=self.settings.gatt_timeout_seconds,
                )
                await self.bluez.connect()
            path = await self.bluez.find_device(self.persisted.identity_address)
            if path is not None:
                await self.bluez.remove_device(path)
            self.persisted = PersistedState(current=self.controller.current)
            self.store.save(self.persisted)
            self.ble_state = "unpaired"
            self.gatt_session = None
            self.events.emit("wrist_unpaired", device_id=device_id)
            return {"ok": True, "device_id": device_id}

    def status(self) -> dict[str, Any]:
        return {
            "gateway_version": "0.1.0a1",
            "engine_state": self.engine_state,
            "ble_state": self.ble_state,
            "controller": self.controller.status(),
            "engine_socket": str(self.settings.engine_socket),
            "control_socket": str(self.settings.control_socket),
        }


class _OfflineEngine:
    async def submit(self, command: WristCommand):  # type: ignore[no-untyped-def]
        raise ConnectionError("engine is offline")


async def _run(settings: Settings) -> None:
    runtime = GatewayRuntime(settings)
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGINT, signal.SIGTERM):
        with suppress(NotImplementedError):
            loop.add_signal_handler(signum, runtime.stop)
    await runtime.run()


def main() -> None:
    parser = argparse.ArgumentParser(description="Flow Wear RK3588 Gateway")
    parser.add_argument(
        "--no-ble",
        action="store_true",
        help="run Engine IPC and control plane without starting BlueZ",
    )
    parser.add_argument("--engine-socket", type=Path)
    parser.add_argument("--control-socket", type=Path)
    parser.add_argument("--state-file", type=Path)
    args = parser.parse_args()
    base = Settings.from_env()
    settings = Settings(
        adapter_path=base.adapter_path,
        engine_socket=args.engine_socket or base.engine_socket,
        state_file=args.state_file or base.state_file,
        control_socket=args.control_socket or base.control_socket,
        log_file=base.log_file,
        pair_window_seconds=base.pair_window_seconds,
        gatt_timeout_seconds=base.gatt_timeout_seconds,
        engine_ack_timeout_seconds=base.engine_ack_timeout_seconds,
        max_ipc_line_bytes=base.max_ipc_line_bytes,
        no_ble=args.no_ble or base.no_ble,
    )
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        asyncio.run(_run(settings))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
