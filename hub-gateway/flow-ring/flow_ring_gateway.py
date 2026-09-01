#!/usr/bin/env python3
"""Production BLE Central gateway for Flow Ring on RK3588/Linux."""

import argparse
import asyncio
import json
import logging
import os
from pathlib import Path
import random
import signal
import struct
import time

from bleak import BleakClient, BleakScanner

from ble_gateway_core import BleEventProcessor
from ble_protocol import decode_event, decode_status


SERVICE_UUID = "464c4f57-0002-4f57-8101-000000000001"
EVENT_UUID = "464c4f57-0002-4f57-8101-000000000002"
ACK_UUID = "464c4f57-0002-4f57-8101-000000000003"
STATUS_UUID = "464c4f57-0002-4f57-8101-000000000004"

ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG = ROOT / "gateway.json"


def load_config(path: Path) -> dict:
    config = json.loads(path.read_text(encoding="utf-8"))
    required = {
        "audio_socket",
        "control_socket",
        "state_path",
        "device_state_path",
        "banks",
    }
    missing = sorted(required - config.keys())
    if missing:
        raise ValueError(f"missing config keys: {', '.join(missing)}")
    gestures = {"punch_forward", "flick_up", "swipe_side", "wrist_roll"}
    for bank in ("performance", "dj"):
        mapping = config["banks"].get(bank)
        if not isinstance(mapping, dict) or set(mapping) != gestures:
            raise ValueError(f"invalid {bank} mapping")
    config.setdefault("scan_timeout_seconds", 8.0)
    config.setdefault("connect_timeout_seconds", 15.0)
    config.setdefault("reconnect_schedule_seconds", [1, 2, 4, 8, 10])
    config.setdefault("pair", True)
    return config


async def _read_exact(reader: asyncio.StreamReader, count: int) -> bytes:
    return await reader.readexactly(count)


async def _read_json(reader: asyncio.StreamReader) -> dict:
    length = struct.unpack(">I", await _read_exact(reader, 4))[0]
    if length <= 0 or length > 65536:
        raise ValueError("invalid control frame")
    payload = json.loads((await _read_exact(reader, length)).decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("control request must be an object")
    return payload


async def _write_json(writer: asyncio.StreamWriter, payload: dict) -> None:
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    writer.write(struct.pack(">I", len(body)) + body)
    await writer.drain()


class BleGateway:
    def __init__(self, config: dict, processor: BleEventProcessor | None = None):
        self.config = config
        self.processor = processor or BleEventProcessor(config)
        self.stop_event = asyncio.Event()
        self.disconnected_event = asyncio.Event()
        self.event_queue: asyncio.Queue[tuple[bytes, int]] = asyncio.Queue(maxsize=16)
        self.client: BleakClient | None = None
        self.device_id: str | None = None
        self.control_server: asyncio.AbstractServer | None = None
        self.device_state_path = Path(config["device_state_path"]).expanduser()

    def _load_saved_device(self) -> str | None:
        try:
            payload = json.loads(self.device_state_path.read_text(encoding="utf-8"))
            value = payload.get("device_id")
            return value if isinstance(value, str) and value else None
        except (FileNotFoundError, OSError, ValueError, json.JSONDecodeError):
            return None

    def _save_device(self, device_id: str) -> None:
        self.device_state_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.device_state_path.with_suffix(self.device_state_path.suffix + ".tmp")
        temporary.write_text(
            json.dumps({"schema_version": 1, "device_id": device_id}, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, self.device_state_path)

    async def find_ring(self):
        saved = self._load_saved_device()
        if saved:
            # A bonded peripheral may filter scan requests to its accepted Hub.
            # BlueZ can connect by the persisted identity without requiring the
            # device to be rediscovered by name or advertisement payload first.
            logging.info("using bonded ring identity device_id=%s", saved)
            return saved
        devices = await BleakScanner.discover(
            timeout=float(self.config["scan_timeout_seconds"]), return_adv=True
        )
        service_match = None
        for device, advertisement in devices.values():
            uuids = {value.lower() for value in (advertisement.service_uuids or [])}
            name = advertisement.local_name or device.name or ""
            if SERVICE_UUID in uuids and service_match is None:
                service_match = device
                logging.info("found ring service device_id=%s name=%s", device.address, name)
        return service_match

    def _on_disconnect(self, _client) -> None:
        self.disconnected_event.set()

    def _on_event(self, _sender, data: bytearray) -> None:
        try:
            self.event_queue.put_nowait((bytes(data), time.monotonic_ns()))
        except asyncio.QueueFull:
            logging.error("BLE event queue full device_id=%s", self.device_id)
            with self.processor.lock:
                self.processor.status["last_error"] = "gateway_error"

    async def event_worker(self, client: BleakClient, device_id: str) -> None:
        while client.is_connected and not self.stop_event.is_set():
            data, received_at_ns = await self.event_queue.get()
            try:
                event = decode_event(data)
                ack = await asyncio.to_thread(
                    self.processor.handle_event,
                    device_id,
                    event,
                    received_at_ns=received_at_ns,
                )
                await client.write_gatt_char(ACK_UUID, ack, response=True)
            except ValueError as exc:
                logging.warning("invalid BLE event device_id=%s error=%s", device_id, exc)
                with self.processor.lock:
                    self.processor.status["last_error"] = "protocol_error"
            except Exception:
                logging.exception("BLE event handling failed device_id=%s", device_id)
                with self.processor.lock:
                    self.processor.status["last_error"] = "gateway_error"
            finally:
                self.event_queue.task_done()

    async def run_connection(self, device) -> None:
        device_id = device if isinstance(device, str) else device.address
        self.disconnected_event.clear()
        while not self.event_queue.empty():
            self.event_queue.get_nowait()
            self.event_queue.task_done()
        async with BleakClient(
            device,
            disconnected_callback=self._on_disconnect,
            timeout=float(self.config["connect_timeout_seconds"]),
            pair=bool(self.config.get("pair", True)),
        ) as client:
            self.client = client
            self.device_id = device_id
            paired = bool(self.config.get("pair", True))
            await client.start_notify(EVENT_UUID, self._on_event)
            self._save_device(device_id)
            self.processor.set_connection(connected=True, paired=paired, device_id=device_id)
            try:
                status = decode_status(bytes(await client.read_gatt_char(STATUS_UUID)))
                self.processor.update_ring_status(status)
            except Exception as exc:
                logging.warning("Ring status read failed device_id=%s error=%s", device_id, exc)
            logging.info("BLE_GATEWAY_CONNECTED device_id=%s paired=%s", device_id, paired)
            worker = asyncio.create_task(self.event_worker(client, device_id))
            stop_wait = asyncio.create_task(self.stop_event.wait())
            disconnect_wait = asyncio.create_task(self.disconnected_event.wait())
            done, pending = await asyncio.wait(
                {worker, stop_wait, disconnect_wait}, return_when=asyncio.FIRST_COMPLETED
            )
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            if worker in done:
                await worker
        self.processor.set_connection(connected=False, device_id=self.device_id)
        self.client = None

    async def clear_bond(self) -> dict:
        device_id = self._load_saved_device()
        if self.client is not None and self.client.is_connected:
            await self.client.disconnect()
        if device_id:
            process = await asyncio.create_subprocess_exec(
                "bluetoothctl",
                "remove",
                device_id,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            output, _ = await process.communicate()
            if process.returncode != 0:
                return {
                    "ok": False,
                    "error": "gateway_error",
                    "detail": output.decode("utf-8", "replace"),
                }
        try:
            self.device_state_path.unlink()
        except FileNotFoundError:
            pass
        return {"ok": True}

    async def control_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            request = await _read_json(reader)
            if request.get("cmd") == "clear_bond":
                response = await self.clear_bond()
            else:
                response = await asyncio.to_thread(self.processor.control_response, request)
            await _write_json(writer, response)
        except Exception as exc:
            logging.warning("control request failed error=%s", exc)
            try:
                await _write_json(writer, {"ok": False, "error": "protocol_error"})
            except Exception:
                pass
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except (BrokenPipeError, ConnectionResetError):
                # Status clients may time out and close while a backend check
                # is still completing. Their disconnect must not escape as an
                # unhandled asyncio task exception.
                pass

    async def start_control_server(self) -> None:
        path = Path(self.config["control_socket"])
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            if not path.is_socket():
                raise RuntimeError(f"refusing to replace non-socket: {path}")
            path.unlink()
        self.control_server = await asyncio.start_unix_server(self.control_client, path=str(path))
        os.chmod(path, 0o660)
        logging.info("control ready path=%s", path)

    async def run(self) -> None:
        await self.start_control_server()
        schedule = [float(value) for value in self.config["reconnect_schedule_seconds"]]
        attempt = 0
        try:
            while not self.stop_event.is_set():
                try:
                    device = await self.find_ring()
                    if device is None:
                        raise RuntimeError("ring_not_found")
                    await self.run_connection(device)
                    attempt = 0
                except Exception as exc:
                    self.processor.set_connection(connected=False, device_id=self.device_id)
                    with self.processor.lock:
                        self.processor.status["last_error"] = str(exc) or "gateway_error"
                    logging.warning("BLE gateway cycle failed error=%s", exc)
                if self.stop_event.is_set():
                    break
                base = schedule[min(attempt, len(schedule) - 1)]
                attempt += 1
                delay = max(0.1, base * random.uniform(0.9, 1.1))
                try:
                    await asyncio.wait_for(self.stop_event.wait(), timeout=delay)
                except asyncio.TimeoutError:
                    pass
        finally:
            if self.control_server is not None:
                self.control_server.close()
                await self.control_server.wait_closed()
            try:
                Path(self.config["control_socket"]).unlink()
            except FileNotFoundError:
                pass


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    return parser.parse_args()


async def async_main() -> None:
    args = parse_args()
    gateway = BleGateway(load_config(args.config))
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(signum, gateway.stop_event.set)
    await gateway.run()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    asyncio.run(async_main())


if __name__ == "__main__":
    main()
