#!/usr/bin/env python3
"""Flow Ring Gate 3 BLE gateway for RK3588/Linux."""
import asyncio
import json
import logging
import signal
import subprocess
import time
from pathlib import Path

from bleak import BleakClient, BleakScanner
import cbor2

SERVICE_UUID = "464c4f57-0002-4f57-8101-000000000001"
EVENT_UUID = "464c4f57-0002-4f57-8101-000000000002"
ACK_UUID = "464c4f57-0002-4f57-8101-000000000003"
STATUS_UUID = "464c4f57-0002-4f57-8101-000000000004"

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "gateway.json"


def load_config():
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    config.setdefault("audio_map", {})
    config.setdefault("device_name_prefix", "FLOW-RING")
    config.setdefault("reconnect_seconds", 2)
    config.setdefault("player_command", [])
    return config


class Gateway:
    def __init__(self, config):
        self.config = config
        self.stop_event = asyncio.Event()
        self.last_event = None
        self.client = None

    async def find_ring(self):
        devices = await BleakScanner.discover(timeout=8.0, return_adv=True)
        prefix = self.config["device_name_prefix"]
        for device, advertisement in devices.values():
            name = advertisement.local_name or device.name or ""
            uuids = [value.lower() for value in (advertisement.service_uuids or [])]
            if name.startswith(prefix) or SERVICE_UUID in uuids:
                return device
        return None

    def play_audio(self, audio_key):
        command = self.config.get("player_command", [])
        if not command or not audio_key:
            return
        values = [str(item).replace("{audio_key}", audio_key) for item in command]
        try:
            subprocess.Popen(values, start_new_session=True)
        except OSError:
            logging.exception("audio launch failed key=%s", audio_key)

    def make_ack(self, event, accepted=True, audio_key=None, error=None):
        payload = {
            "v": 1,
            "kind": "gesture_ack",
            "boot_id": event["boot_id"],
            "event_id": event["event_id"],
            "status": "accepted" if accepted else "rejected",
            "audio_key": audio_key,
            "error": error,
        }
        return cbor2.dumps(payload)

    async def on_event(self, _sender, data):
        try:
            event = cbor2.loads(bytes(data))
            if event.get("v") != 1 or event.get("kind") != "gesture_event":
                raise ValueError("unsupported event")
            key = f"{event.get('gesture')}"
            audio_key = self.config["audio_map"].get(key)
            duplicate = self.last_event == (event.get("boot_id"), event.get("event_id"))
            if duplicate:
                logging.info("duplicate event boot_id=%s event_id=%s", *self.last_event)
            else:
                self.last_event = (event.get("boot_id"), event.get("event_id"))
                self.play_audio(audio_key)
            await self.client.write_gatt_char(ACK_UUID, self.make_ack(event, True, audio_key), response=True)
            logging.info("event gesture=%s event_id=%s confidence=%s battery=%s audio_key=%s ack=accepted", event.get("gesture"), event.get("event_id"), event.get("confidence_q8"), event.get("battery_pct"), audio_key)
        except Exception:
            logging.exception("event handling failed")

    async def run_once(self):
        device = await self.find_ring()
        if device is None:
            logging.warning("ring not found")
            return
        logging.info("connecting address=%s name=%s", device.address, device.name)
        async with BleakClient(
            device,
            pair_before_connect=False,
            disconnected_callback=lambda _: logging.warning("ring disconnected"),
        ) as client:
            self.client = client
            await client.start_notify(EVENT_UUID, self.on_event)
            logging.info("connected and subscribed device=%s", device.name)
            while client.is_connected and not self.stop_event.is_set():
                await asyncio.sleep(1)
            self.client = None

    async def run(self):
        while not self.stop_event.is_set():
            try:
                await self.run_once()
            except Exception:
                logging.exception("gateway cycle failed")
            if not self.stop_event.is_set():
                await asyncio.sleep(float(self.config["reconnect_seconds"]))

    def stop(self):
        self.stop_event.set()


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    gateway = Gateway(load_config())
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(signum, gateway.stop)
    await gateway.run()


if __name__ == "__main__":
    asyncio.run(main())
