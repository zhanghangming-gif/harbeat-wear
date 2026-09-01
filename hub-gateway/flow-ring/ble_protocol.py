"""Flow Ring BLE v1 CBOR validation and ACK encoding."""

from dataclasses import dataclass
import re

import cbor2


GESTURES = ("punch_forward", "flick_up", "swipe_side", "wrist_roll")
ERROR_CODES = {
    "protocol_error",
    "duplicate",
    "audio_not_ready",
    "audio_missing",
    "gateway_error",
    "unpaired",
}


@dataclass(frozen=True)
class RingEvent:
    boot_id: str
    event_id: int
    gesture: str
    confidence_q8: int
    battery_pct: int
    uptime_ms: int


def decode_event(data: bytes) -> RingEvent:
    try:
        payload = cbor2.loads(data)
    except (ValueError, TypeError, cbor2.CBORDecodeError) as exc:
        raise ValueError("protocol_error") from exc
    if not isinstance(payload, dict):
        raise ValueError("protocol_error")
    required = {
        "v",
        "kind",
        "boot_id",
        "event_id",
        "gesture",
        "confidence_q8",
        "battery_pct",
        "uptime_ms",
    }
    if not required.issubset(payload):
        raise ValueError("protocol_error")
    event = RingEvent(
        boot_id=payload["boot_id"],
        event_id=payload["event_id"],
        gesture=payload["gesture"],
        confidence_q8=payload["confidence_q8"],
        battery_pct=payload["battery_pct"],
        uptime_ms=payload["uptime_ms"],
    )
    if payload["v"] != 1 or payload["kind"] != "gesture_event":
        raise ValueError("protocol_error")
    if not isinstance(event.boot_id, str) or re.fullmatch(r"[0-9a-fA-F]{16}", event.boot_id) is None:
        raise ValueError("protocol_error")
    if type(event.event_id) is not int or not 0 < event.event_id <= 0xFFFFFFFF:
        raise ValueError("protocol_error")
    if event.gesture not in GESTURES:
        raise ValueError("protocol_error")
    if type(event.confidence_q8) is not int or not 0 <= event.confidence_q8 <= 255:
        raise ValueError("protocol_error")
    if type(event.battery_pct) is not int or not 0 <= event.battery_pct <= 100:
        raise ValueError("protocol_error")
    if type(event.uptime_ms) is not int or event.uptime_ms < 0:
        raise ValueError("protocol_error")
    return event


def encode_ack(
    event: RingEvent,
    *,
    accepted: bool,
    audio_key: str | None = None,
    error: str | None = None,
) -> bytes:
    if error is not None and error not in ERROR_CODES:
        error = "gateway_error"
    return cbor2.dumps(
        {
            "v": 1,
            "kind": "gesture_ack",
            "boot_id": event.boot_id,
            "event_id": event.event_id,
            "status": "accepted" if accepted else "rejected",
            "audio_key": audio_key,
            "error": error,
        }
    )


def decode_status(data: bytes) -> dict:
    try:
        payload = cbor2.loads(data)
    except (ValueError, TypeError, cbor2.CBORDecodeError) as exc:
        raise ValueError("protocol_error") from exc
    if not isinstance(payload, dict) or payload.get("v") != 1 or payload.get("kind") != "ring_status":
        raise ValueError("protocol_error")
    return payload
