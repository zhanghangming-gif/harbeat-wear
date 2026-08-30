"""Parsing and formatting for the temporary Flow Ring USB transport."""

from dataclasses import dataclass
import re


GESTURES = ("punch_forward", "flick_up", "swipe_side", "wrist_roll")

_FIELD_RE = re.compile(r"\b([a-z][a-z0-9_]*)=([A-Za-z0-9_.-]+)")


@dataclass(frozen=True)
class UsbEvent:
    gesture: str
    event_id: int
    confidence_q8: int
    battery_pct: int
    boot_id: str | None = None
    gesture_profile_version: int | None = None


def parse_usb_event(line: str) -> UsbEvent | None:
    if re.search(r"\bUSB_EVENT\b", line) is None:
        return None
    fields = dict(_FIELD_RE.findall(line))
    required = {"gesture", "event_id", "confidence_q8", "battery_pct"}
    if not required.issubset(fields):
        raise ValueError("missing_event_field")
    try:
        event_id = int(fields["event_id"])
        confidence_q8 = int(fields["confidence_q8"])
        battery_pct = int(fields["battery_pct"])
        profile = (
            int(fields["gesture_profile_version"])
            if "gesture_profile_version" in fields
            else None
        )
    except ValueError as exc:
        raise ValueError("invalid_numeric_field") from exc
    event = UsbEvent(
        gesture=fields["gesture"],
        event_id=event_id,
        confidence_q8=confidence_q8,
        battery_pct=battery_pct,
        boot_id=fields.get("boot_id"),
        gesture_profile_version=profile,
    )
    if event.gesture not in GESTURES:
        raise ValueError("unsupported_gesture")
    if not 0 < event.event_id <= 0xFFFFFFFF:
        raise ValueError("invalid_event_id")
    if not 0 <= event.confidence_q8 <= 255:
        raise ValueError("invalid_confidence")
    if not 0 <= event.battery_pct <= 100:
        raise ValueError("invalid_battery")
    if event.boot_id is not None and re.fullmatch(r"[0-9a-fA-F]{16}", event.boot_id) is None:
        raise ValueError("invalid_boot_id")
    if event.gesture_profile_version is not None and not 0 < event.gesture_profile_version <= 255:
        raise ValueError("invalid_profile_version")
    return event


def ack_line(
    event_id: int,
    *,
    accepted: bool,
    audio_key: str | None = None,
    error: str | None = None,
) -> str:
    status = "accepted" if accepted else "rejected"
    fields = [f"ACK event_id={event_id}", f"status={status}"]
    if audio_key:
        fields.append(f"audio_key={audio_key}")
    if error:
        fields.append(f"error={error}")
    return " ".join(fields) + "\n"
