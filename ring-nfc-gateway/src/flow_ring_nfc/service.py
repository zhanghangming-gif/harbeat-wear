from __future__ import annotations

import argparse
import glob
import json
import logging
import os
import secrets
import socket
import struct
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import serial

from flow_ring_nfc.protocol import parse_reader_record, validate_ring_id
from flow_ring_nfc.registry import RingRegistry
from flow_ring_nfc.ring_client import RingGatewayClient


@dataclass
class PendingEnrollment:
    ring_id: str
    display_name: str
    ble_identity_address: str
    expires_at: float


def load_config(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or value.get("schema_version") != 1:
        raise ValueError("unsupported config schema")
    return value


def _recv_exact(conn: socket.socket, size: int) -> bytes:
    data = bytearray()
    while len(data) < size:
        chunk = conn.recv(size - len(data))
        if not chunk:
            raise ConnectionError("client disconnected")
        data.extend(chunk)
    return bytes(data)


def _recv_json(conn: socket.socket) -> dict[str, Any]:
    length = struct.unpack(">I", _recv_exact(conn, 4))[0]
    if not 0 < length <= 65536:
        raise ValueError("invalid frame length")
    value = json.loads(_recv_exact(conn, length).decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError("request must be an object")
    return value


def _send_json(conn: socket.socket, value: dict[str, Any]) -> None:
    body = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    conn.sendall(struct.pack(">I", len(body)) + body)


class NfcGateway:
    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config
        self.registry = RingRegistry(Path(config["registry_path"]))
        self.ring_client = RingGatewayClient(
            Path(config["ring_gateway_socket"]), float(config.get("ring_gateway_timeout_seconds", 1))
        )
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.pending: PendingEnrollment | None = None
        self.last_uid = ""
        self.last_uid_at = 0.0
        self.status: dict[str, Any] = {
            "reader_connected": False,
            "reader_port": None,
            "registered_rings": len(self.registry.list()),
            "pending_enrollment": None,
            "last_scan": None,
            "last_error": None,
        }

    def _expire_enrollment(self) -> None:
        with self.lock:
            if self.pending is not None and self.pending.expires_at <= time.monotonic():
                self.pending = None
                self.status["pending_enrollment"] = None

    def _live_ring_status(self) -> dict[str, Any]:
        try:
            return self.ring_client.status()
        except (OSError, ValueError, ConnectionError, TimeoutError) as exc:
            return {"ok": False, "available": False, "error": type(exc).__name__}

    def _append_event(self, event: dict[str, Any]) -> None:
        path = Path(self.config["event_log_path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as output:
            output.write(json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n")

    def handle_uid(self, tag_uid: str, *, raw_hex: str, encoding: str) -> dict[str, Any] | None:
        now = time.monotonic()
        debounce = float(self.config.get("same_tag_debounce_seconds", 2.0))
        with self.lock:
            if tag_uid == self.last_uid and now - self.last_uid_at < debounce:
                return None
            self.last_uid = tag_uid
            self.last_uid_at = now
            if self.pending is not None and self.pending.expires_at <= now:
                self.pending = None
                self.status["pending_enrollment"] = None
            pending = self.pending

        enrollment = None
        if pending is not None:
            try:
                record = self.registry.enroll(
                    pending.ring_id,
                    tag_uid,
                    display_name=pending.display_name,
                    ble_identity_address=pending.ble_identity_address,
                )
                enrollment = "completed"
                with self.lock:
                    self.pending = None
                    self.status["pending_enrollment"] = None
                    self.status["registered_rings"] = len(self.registry.list())
            except ValueError as exc:
                enrollment = str(exc)
                record = self.registry.by_uid(tag_uid)
        else:
            record = self.registry.by_uid(tag_uid)

        live = self._live_ring_status() if record and record.enabled else None
        event = {
            "v": 1,
            "kind": "ring_present",
            "event_id": secrets.token_hex(8),
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "tag_uid": tag_uid,
            "known": record is not None,
            "ring_id": None if record is None else record.ring_id,
            "reader": {"encoding": encoding, "raw_hex": raw_hex},
            "ring": None if record is None else {"registered": record.to_dict(), "live": live},
            "enrollment": enrollment,
        }
        self._append_event(event)
        with self.lock:
            self.status["last_scan"] = event
            self.status["last_error"] = None if record else "unknown_tag"
        logging.info(
            "RING_PRESENT ring_id=%s tag_uid=%s known=%s enrollment=%s",
            event["ring_id"],
            tag_uid,
            event["known"],
            enrollment,
        )
        return event

    def control_response(self, request: dict[str, Any]) -> dict[str, Any]:
        self._expire_enrollment()
        command = request.get("cmd")
        if command == "status":
            with self.lock:
                return {"ok": True, **self.status}
        if command == "list_rings":
            return {"ok": True, "rings": [record.to_dict() for record in self.registry.list()]}
        if command == "get_ring":
            try:
                record = self.registry.get(str(request.get("ring_id", "")))
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}
            if record is None:
                return {"ok": False, "error": "ring_not_found"}
            return {
                "ok": True,
                "ring": record.to_dict(),
                "live": self._live_ring_status() if record.enabled else None,
            }
        if command == "arm_enrollment":
            with self.lock:
                if self.pending is not None:
                    return {
                        "ok": False,
                        "error": "enrollment_already_armed",
                        "ring_id": self.pending.ring_id,
                    }
            try:
                ring_id = validate_ring_id(str(request.get("ring_id", "")))
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}
            timeout = min(max(int(request.get("timeout_seconds", 60)), 5), 300)
            pending = PendingEnrollment(
                ring_id,
                str(request.get("display_name", "")) or ring_id,
                str(request.get("ble_identity_address", "")),
                time.monotonic() + timeout,
            )
            with self.lock:
                self.pending = pending
                self.status["pending_enrollment"] = {
                    "ring_id": ring_id,
                    "timeout_seconds": timeout,
                }
            return {"ok": True, "ring_id": ring_id, "timeout_seconds": timeout}
        if command == "cancel_enrollment":
            with self.lock:
                self.pending = None
                self.status["pending_enrollment"] = None
            return {"ok": True}
        return {"ok": False, "error": "unknown_command"}

    def _control_client(self, conn: socket.socket) -> None:
        with conn:
            try:
                _send_json(conn, self.control_response(_recv_json(conn)))
            except Exception as exc:
                logging.warning("control request failed: %s", exc)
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
            server.settimeout(1)
            while not self.stop_event.is_set():
                try:
                    conn, _ = server.accept()
                except socket.timeout:
                    continue
                threading.Thread(target=self._control_client, args=(conn,), daemon=True).start()
        path.unlink(missing_ok=True)

    def _find_reader(self) -> str:
        matches = sorted(glob.glob(str(self.config["reader_port"])))
        if not matches:
            raise FileNotFoundError(str(self.config["reader_port"]))
        return matches[0]

    def serial_loop(self) -> None:
        baud = int(self.config.get("baud_rate", 115200))
        reconnect = float(self.config.get("reconnect_seconds", 0.5))
        waiting_log_seconds = float(self.config.get("waiting_log_seconds", 30.0))
        last_waiting_log = 0.0
        while not self.stop_event.is_set():
            try:
                port = self._find_reader()
                with serial.Serial(port, baud, timeout=0.5) as stream:
                    with self.lock:
                        self.status.update(reader_connected=True, reader_port=port, last_error=None)
                    logging.info("NFC_READER_CONNECTED port=%s", port)
                    last_waiting_log = 0.0
                    while not self.stop_event.is_set():
                        raw = stream.read_until(b"\n", 128)
                        if not raw:
                            continue
                        try:
                            record = parse_reader_record(
                                raw,
                                plain_numeric_encoding=str(
                                    self.config.get("plain_numeric_encoding", "decimal")
                                ),
                            )
                            self.handle_uid(
                                record.tag_uid, raw_hex=record.raw_hex, encoding=record.encoding
                            )
                        except ValueError as exc:
                            logging.warning("NFC_READER_RECORD_REJECTED error=%s raw=%s", exc, raw.hex())
            except (serial.SerialException, OSError) as exc:
                with self.lock:
                    self.status.update(reader_connected=False, reader_port=None, last_error="reader_disconnected")
                now = time.monotonic()
                if last_waiting_log == 0.0 or now - last_waiting_log >= waiting_log_seconds:
                    logging.warning("NFC_READER_WAITING error=%s", exc)
                    last_waiting_log = now
                self.stop_event.wait(reconnect)

    def run(self) -> None:
        threading.Thread(target=self.control_loop, name="nfc-control", daemon=True).start()
        self.serial_loop()


def main() -> None:
    parser = argparse.ArgumentParser(description="Flow Ring NFC gateway")
    parser.add_argument("--config", type=Path, default=Path("/etc/flow-ring-nfc/gateway.json"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    gateway = NfcGateway(load_config(args.config))
    try:
        gateway.run()
    except KeyboardInterrupt:
        gateway.stop_event.set()


if __name__ == "__main__":
    main()
