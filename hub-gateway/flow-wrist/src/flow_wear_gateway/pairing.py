from __future__ import annotations

import random
from dataclasses import dataclass

from flow_wear_gateway.protocol.ble_v1 import FLOW_SERVICE_UUID


@dataclass(frozen=True)
class PairingCandidate:
    object_path: str
    name: str
    address: str
    rssi: int
    service_uuids: tuple[str, ...]


def select_candidate(candidates: list[PairingCandidate]) -> PairingCandidate | None:
    eligible = [
        item
        for item in candidates
        if item.name.startswith("FLOW-WRIST-")
        and FLOW_SERVICE_UUID in {value.lower() for value in item.service_uuids}
    ]
    return max(eligible, key=lambda item: item.rssi, default=None)


def reconnect_delay(attempt: int, *, jitter: bool = True) -> float:
    bases = (1.0, 2.0, 4.0, 8.0, 15.0)
    value = bases[min(max(attempt, 0), len(bases) - 1)]
    return value * random.uniform(0.8, 1.2) if jitter else value


class BluetoothUnavailable(RuntimeError):
    """Raised when BlueZ has no usable controller."""

