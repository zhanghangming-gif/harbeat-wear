from __future__ import annotations

import json
from typing import Any

from flow_wear_gateway.model import MusicState

MAX_LINE_BYTES = 16384
CAPABILITIES = ["set_energy", "set_style", "transition_progress"]


def encode_line(message: dict[str, Any], max_bytes: int = MAX_LINE_BYTES) -> bytes:
    body = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
    if len(body) > max_bytes:
        raise ValueError("engine message exceeds line limit")
    return body


def decode_line(line: bytes, max_bytes: int = MAX_LINE_BYTES) -> dict[str, Any]:
    if not line.endswith(b"\n") or not 1 < len(line) <= max_bytes:
        raise ValueError("invalid engine line framing")
    try:
        message = json.loads(line.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("invalid engine json") from exc
    if not isinstance(message, dict) or message.get("v") != 1 or not isinstance(message.get("kind"), str):
        raise ValueError("invalid engine envelope")
    return message


def hello_message() -> dict[str, Any]:
    return {"v": 1, "kind": "hello", "client": "hub-gateway", "capabilities": CAPABILITIES}


def validate_hello(message: dict[str, Any]) -> None:
    if message.get("kind") != "hello_ok" or message.get("server") != "music-engine":
        raise ValueError("engine handshake rejected")
    capabilities = message.get("capabilities")
    if not isinstance(capabilities, list) or not set(CAPABILITIES).issubset(capabilities):
        raise ValueError("engine capabilities missing")


def state_from_message(message: dict[str, Any]) -> MusicState:
    current = message.get("current")
    return MusicState.from_dict(current)

