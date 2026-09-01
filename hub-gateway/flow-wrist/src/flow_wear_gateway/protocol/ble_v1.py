from __future__ import annotations

from typing import Any

import cbor2

from flow_wear_gateway.model import Snapshot, WristCommand

FLOW_SERVICE_UUID = "464c4f57-0001-4f57-8101-000000000001"
COMMAND_UUID = "464c4f57-0001-4f57-8101-000000000002"
HUB_STATE_UUID = "464c4f57-0001-4f57-8101-000000000003"
CATALOG_UUID = "464c4f57-0001-4f57-8101-000000000004"
MAX_COMMAND_BYTES = 192
MAX_STATE_BYTES = 512

CATALOG: dict[str, Any] = {
    "v": 1,
    "kind": "catalog",
    "energy_min": 1,
    "energy_max": 5,
    "styles": [
        {"id": "hiphop", "label": "HIPHOP", "order": 1},
        {"id": "breaking", "label": "BREAKING", "order": 2},
        {"id": "funk", "label": "FUNK", "order": 3},
        {"id": "locking", "label": "LOCKING", "order": 4},
    ],
}


def decode_command(payload: bytes) -> WristCommand:
    if not 1 <= len(payload) <= MAX_COMMAND_BYTES:
        raise ValueError("command size out of range")
    try:
        value = cbor2.loads(payload)
    except Exception as exc:
        raise ValueError("invalid command cbor") from exc
    if not isinstance(value, dict) or value.get("kind") != "command":
        raise ValueError("invalid command envelope")
    if set(value) != {"v", "kind", "id", "op", "value"}:
        raise ValueError("invalid command fields")
    return WristCommand(value["v"], value["id"], value["op"], value["value"])


def encode_snapshot(snapshot: Snapshot) -> bytes:
    payload = cbor2.dumps(snapshot.to_dict())
    if len(payload) > MAX_STATE_BYTES:
        raise ValueError("snapshot exceeds 512 bytes")
    return payload


def encode_catalog() -> bytes:
    payload = cbor2.dumps(CATALOG)
    if len(payload) > MAX_STATE_BYTES:
        raise ValueError("catalog exceeds 512 bytes")
    return payload

