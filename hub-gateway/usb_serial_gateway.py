#!/usr/bin/env python3
"""RK-only USB Flow Ring gateway with Audio Engine business ACKs."""

import argparse
from collections import OrderedDict
import json
import logging
import os
from pathlib import Path
import socket
import struct
import threading
import time

import serial

from audio_client import AudioClient, AudioEngineError
from protocol import UsbEvent, ack_line, parse_usb_event
from state_store import BANKS, BankStore


ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG = ROOT / "gateway.json"


def load_config(path: Path) -> dict:
    config = json.loads(path.read_text(encoding="utf-8"))
    required = {"serial_port", "audio_socket", "control_socket", "state_path", "banks"}
    missing = sorted(required - config.keys())
    if missing:
        raise ValueError(f"missing config keys: {', '.join(missing)}")
    gestures = {"punch_forward", "flick_up", "swipe_side", "wrist_roll"}
    for bank in BANKS:
        mapping = config["banks"].get(bank)
        if not isinstance(mapping, dict) or set(mapping) != gestures:
            raise ValueError(f"invalid {bank} mapping")
    return config


def _recv_exact(conn: socket.socket, count: int) -> bytes:
    data = b""
    while len(data) < count:
        chunk = conn.recv(count - len(data))
        if not chunk:
            raise ConnectionError("control client disconnected")
        data += chunk
    return data


def _recv_json(conn: socket.socket) -> dict:
    length = struct.unpack(">I", _recv_exact(conn, 4))[0]
    if length <= 0 or length > 65536:
        raise ValueError("invalid control frame")
    payload = json.loads(_recv_exact(conn, length).decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("control request must be an object")
    return payload


def _send_json(conn: socket.socket, payload: dict) -> None:
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    conn.sendall(struct.pack(">I", len(body)) + body)


class UsbGateway:
    def __init__(self, config: dict, audio: AudioClient | None = None):
        self.config = config
        self.audio = audio or AudioClient(
            config["audio_socket"], float(config.get("audio_timeout_seconds", 0.25))
        )
        self.store = BankStore(config["state_path"])
        self.bank = self.store.load()
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.event_cache: OrderedDict[tuple[str, int], str] = OrderedDict()
        self.status = {
            "connected": False,
            "paired": False,
            "transport": "usb",
            "device_id": None,
            "boot_id": None,
            "firmware_version": None,
            "gesture_profile_version": None,
            "battery_pct": None,
            "bank": self.bank,
            "ring_audio_ready": False,
            "missing_effects": [],
            "last_gesture": None,
            "last_audio_key": None,
            "last_event_at_ms": None,
            "last_error": self.store.last_error,
        }

    @staticmethod
    def _event_key(event: UsbEvent) -> tuple[str, int]:
        return (event.boot_id or "legacy", event.event_id)

    def _remember(self, event: UsbEvent, reply: str) -> None:
        key = self._event_key(event)
        self.event_cache[key] = reply
        self.event_cache.move_to_end(key)
        while len(self.event_cache) > int(self.config.get("dedupe_cache_size", 128)):
            self.event_cache.popitem(last=False)

    def refresh_audio_status(self) -> None:
        try:
            response = self.audio.ring_status()
            with self.lock:
                self.status["ring_audio_ready"] = bool(response.get("ring_audio_ready"))
                self.status["missing_effects"] = list(response.get("missing_effects") or [])
                if not self.status["ring_audio_ready"]:
                    self.status["last_error"] = "audio_missing"
        except AudioEngineError as exc:
            with self.lock:
                self.status["ring_audio_ready"] = False
                self.status["last_error"] = exc.code

    def handle_event(self, event: UsbEvent) -> str:
        cached = self.event_cache.get(self._event_key(event))
        if cached is not None:
            logging.info("duplicate event_id=%s", event.event_id)
            return cached

        with self.lock:
            bank = self.bank
            audio_ready = self.status["ring_audio_ready"]
        audio_key = self.config["banks"][bank][event.gesture]
        started = time.monotonic()
        if not audio_ready:
            reply = ack_line(event.event_id, accepted=False, error="audio_missing")
            error = "audio_missing"
            accepted = False
        else:
            try:
                self.audio.trigger_effect(audio_key)
                reply = ack_line(event.event_id, accepted=True, audio_key=audio_key)
                error = None
                accepted = True
            except AudioEngineError as exc:
                reply = ack_line(event.event_id, accepted=False, error=exc.code)
                error = exc.code
                accepted = False

        elapsed_ms = (time.monotonic() - started) * 1000.0
        with self.lock:
            self.status.update(
                {
                    "battery_pct": event.battery_pct,
                    "boot_id": event.boot_id,
                    "gesture_profile_version": event.gesture_profile_version,
                    "bank": bank,
                    "last_gesture": event.gesture,
                    "last_audio_key": audio_key if accepted else None,
                    "last_event_at_ms": int(time.time() * 1000),
                    "last_error": error,
                }
            )
        self._remember(event, reply)
        logging.info(
            "event_id=%s gesture=%s bank=%s audio_key=%s accepted=%s "
            "receive_to_audio_ack_ms=%.3f",
            event.event_id,
            event.gesture,
            bank,
            audio_key,
            accepted,
            elapsed_ms,
        )
        return reply

    def control_response(self, request: dict) -> dict:
        command = request.get("cmd")
        if command == "status":
            self.refresh_audio_status()
            with self.lock:
                return {"ok": True, **self.status}
        if command == "set_bank":
            bank = request.get("bank")
            if bank not in BANKS:
                return {"ok": False, "error": "invalid_bank"}
            try:
                self.store.save(str(bank))
            except OSError as exc:
                return {"ok": False, "error": "config_write_failed", "detail": str(exc)}
            with self.lock:
                self.bank = str(bank)
                self.status["bank"] = self.bank
                self.status["last_error"] = None
            self.refresh_audio_status()
            with self.lock:
                return {
                    "ok": True,
                    "bank": self.bank,
                    "ring_audio_ready": self.status["ring_audio_ready"],
                    "missing_effects": self.status["missing_effects"],
                }
        if command == "clear_bond":
            return {"ok": False, "error": "unsupported_on_usb"}
        return {"ok": False, "error": "unknown_command"}

    def _control_client(self, conn: socket.socket) -> None:
        with conn:
            try:
                _send_json(conn, self.control_response(_recv_json(conn)))
            except Exception as exc:  # malformed local clients must not kill the gateway
                logging.warning("control request failed error=%s", exc)
                try:
                    _send_json(conn, {"ok": False, "error": "protocol_error"})
                except OSError:
                    pass

    def control_loop(self) -> None:
        path = Path(self.config["control_socket"])
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            if not path.is_socket():
                raise RuntimeError(f"refusing to replace non-socket: {path}")
            path.unlink()
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
            server.bind(str(path))
            os.chmod(path, 0o660)
            server.listen(8)
            server.settimeout(1.0)
            logging.info("control ready path=%s", path)
            while not self.stop_event.is_set():
                try:
                    conn, _ = server.accept()
                except socket.timeout:
                    continue
                threading.Thread(target=self._control_client, args=(conn,), daemon=True).start()
        try:
            path.unlink()
        except FileNotFoundError:
            pass

    def serial_loop(self) -> None:
        port = self.config["serial_port"]
        baud = int(self.config.get("baud_rate", 115200))
        reconnect = float(self.config.get("reconnect_seconds", 1.0))
        waiting_log_seconds = float(self.config.get("waiting_log_seconds", 30.0))
        repeats = int(self.config.get("ack_repetitions", 3))
        last_waiting_log = 0.0
        while not self.stop_event.is_set():
            try:
                with serial.Serial(port, baud, timeout=1) as stream:
                    self.event_cache.clear()
                    with self.lock:
                        self.status["connected"] = True
                        self.status["device_id"] = port
                        self.status["last_error"] = None
                    logging.info("USB_GATEWAY_CONNECTED port=%s", port)
                    last_waiting_log = 0.0
                    while not self.stop_event.is_set():
                        raw = stream.readline()
                        if not raw:
                            continue
                        line = raw.decode("utf-8", "ignore").rstrip()
                        logging.info("ring %s", line)
                        try:
                            event = parse_usb_event(line)
                        except ValueError as exc:
                            logging.warning("invalid USB event error=%s", exc)
                            continue
                        if event is None:
                            continue
                        reply = self.handle_event(event)
                        for _ in range(repeats):
                            stream.write(reply.encode("ascii"))
                            stream.flush()
                            if repeats > 1:
                                time.sleep(0.02)
                        logging.info("USB_GATEWAY_ACK %s", reply.strip())
            except (serial.SerialException, OSError) as exc:
                with self.lock:
                    self.status["connected"] = False
                    self.status["last_error"] = "serial_disconnected"
                now = time.monotonic()
                if last_waiting_log == 0.0 or now - last_waiting_log >= waiting_log_seconds:
                    logging.warning("USB_GATEWAY_WAITING port=%s error=%s", port, exc)
                    last_waiting_log = now
                self.stop_event.wait(reconnect)

    def run(self) -> None:
        threading.Thread(target=self.control_loop, name="ring-control", daemon=True).start()
        self.refresh_audio_status()
        self.serial_loop()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    gateway = UsbGateway(load_config(args.config))
    try:
        gateway.run()
    except KeyboardInterrupt:
        gateway.stop_event.set()


if __name__ == "__main__":
    main()
