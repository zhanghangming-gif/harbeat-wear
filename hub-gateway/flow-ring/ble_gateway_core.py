"""Transport-independent BLE event processing for the Flow Ring gateway."""

from collections import OrderedDict
import logging
import threading
import time

from audio_client import AudioClient, AudioEngineError
from ble_protocol import RingEvent, encode_ack
from state_store import BANKS, BankStore


class BleEventProcessor:
    def __init__(self, config: dict, audio: AudioClient | None = None):
        self.config = config
        self.audio = audio or AudioClient(
            config["audio_socket"], float(config.get("audio_timeout_seconds", 0.25))
        )
        self.store = BankStore(config["state_path"])
        self.bank = self.store.load()
        self.lock = threading.Lock()
        self.event_cache: OrderedDict[tuple[str, str, int], str | None] = OrderedDict()
        self.status = {
            "connected": False,
            "paired": False,
            "transport": "ble",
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

    def set_connection(self, *, connected: bool, paired: bool = False, device_id: str | None = None) -> None:
        with self.lock:
            self.status["connected"] = connected
            self.status["paired"] = paired if connected else False
            if device_id is not None:
                self.status["device_id"] = device_id
            if not connected:
                self.status["last_error"] = "disconnected"
            elif self.status["last_error"] == "disconnected":
                # A successful reconnect resolves the transport error. Keep
                # unrelated configuration/audio errors until their owning
                # subsystem reports recovery.
                self.status["last_error"] = None

    def update_ring_status(self, payload: dict) -> None:
        with self.lock:
            for key in ("firmware_version", "gesture_profile_version", "battery_pct"):
                if key in payload:
                    self.status[key] = payload[key]
            if "last_error" in payload:
                reported_error = payload["last_error"]
                if self.status["connected"] and reported_error == "disconnected":
                    # The status characteristic can retain the previous link's
                    # disconnect reason until the next gesture. The active BLE
                    # connection is authoritative for this transport error.
                    reported_error = None
                self.status["last_error"] = reported_error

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

    def _remember(self, key: tuple[str, str, int], audio_key: str | None) -> None:
        self.event_cache[key] = audio_key
        self.event_cache.move_to_end(key)
        while len(self.event_cache) > int(self.config.get("dedupe_cache_size", 128)):
            self.event_cache.popitem(last=False)

    def handle_event(
        self,
        device_id: str,
        event: RingEvent,
        *,
        received_at_ns: int | None = None,
    ) -> bytes:
        key = (device_id, event.boot_id, event.event_id)
        if key in self.event_cache:
            audio_key = self.event_cache[key]
            logging.info("duplicate device_id=%s boot_id=%s event_id=%s", *key)
            return encode_ack(event, accepted=True, audio_key=audio_key, error="duplicate")

        with self.lock:
            bank = self.bank
        audio_key = self.config["banks"][bank][event.gesture]
        started_ns = received_at_ns if received_at_ns is not None else time.monotonic_ns()
        accepted = False
        error = None
        try:
            # The trigger response is the authoritative readiness check. A
            # separate ring_status request in this hot path adds one complete
            # Unix-socket round trip before every sound.
            self.audio.trigger_effect(audio_key)
            accepted = True
        except AudioEngineError as exc:
            error = exc.code

        with self.lock:
            self.status.update(
                {
                    "boot_id": event.boot_id,
                    "battery_pct": event.battery_pct,
                    "bank": bank,
                    "last_gesture": event.gesture,
                    "last_audio_key": audio_key if accepted else None,
                    "last_event_at_ms": int(time.time() * 1000),
                    "last_error": error,
                    "ring_audio_ready": accepted,
                }
            )
        self._remember(key, audio_key if accepted else None)
        logging.info(
            "device_id=%s boot_id=%s event_id=%s gesture=%s audio_key=%s bank=%s "
            "receive_to_audio_ms=%.3f ack_status=%s",
            device_id,
            event.boot_id,
            event.event_id,
            event.gesture,
            audio_key,
            bank,
            (time.monotonic_ns() - started_ns) / 1_000_000.0,
            "accepted" if accepted else "rejected",
        )
        return encode_ack(event, accepted=accepted, audio_key=audio_key if accepted else None, error=error)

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
        return {"ok": False, "error": "unknown_command"}
