from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from flow_wear_gateway.model import MusicState


@dataclass(frozen=True)
class PersistedState:
    device_id: str = ""
    identity_address: str = ""
    current: MusicState | None = None
    ble_version: int = 1
    engine_version: int = 1
    gateway_version: str = "0.1.0a1"
    last_sync_utc: str = ""

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "PersistedState":
        if value.get("schema_version") != 1:
            raise ValueError("unsupported state schema")
        current_value = value.get("current")
        return cls(
            device_id=str(value.get("device_id", "")),
            identity_address=str(value.get("identity_address", "")),
            current=None if current_value is None else MusicState.from_dict(current_value),
            ble_version=int(value.get("ble_version", 1)),
            engine_version=int(value.get("engine_version", 1)),
            gateway_version=str(value.get("gateway_version", "0.1.0a1")),
            last_sync_utc=str(value.get("last_sync_utc", "")),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "device_id": self.device_id,
            "identity_address": self.identity_address,
            "current": None if self.current is None else self.current.to_dict(),
            "ble_version": self.ble_version,
            "engine_version": self.engine_version,
            "gateway_version": self.gateway_version,
            "last_sync_utc": self.last_sync_utc,
        }


class AtomicStateStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> PersistedState:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return PersistedState()
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"state file is invalid: {exc}") from exc
        if not isinstance(raw, dict):
            raise ValueError("state file is not an object")
        return PersistedState.from_dict(raw)

    def save(self, state: PersistedState) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=f".{self.path.name}.", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as output:
                json.dump(state.to_dict(), output, ensure_ascii=False, indent=2)
                output.write("\n")
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary, self.path)
            try:
                directory = os.open(self.path.parent, os.O_RDONLY)
            except (OSError, PermissionError):
                # Windows cannot open a directory this way. RK3588/Linux takes
                # the fsync path below so rename durability is preserved there.
                directory = None
            if directory is not None:
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
        finally:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass
