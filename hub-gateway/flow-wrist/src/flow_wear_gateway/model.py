from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

STYLES = ("hiphop", "breaking", "funk", "locking")
PHASES = ("idle", "accepted", "preparing", "transitioning", "completed", "rejected", "error")
ERRORS = ("", "busy", "unsupported", "no_candidate", "engine_error", "protocol_error")


class Phase(str, Enum):
    IDLE = "idle"
    ACCEPTED = "accepted"
    PREPARING = "preparing"
    TRANSITIONING = "transitioning"
    COMPLETED = "completed"
    REJECTED = "rejected"
    ERROR = "error"


@dataclass(frozen=True)
class MusicState:
    energy: int
    style: str
    bpm: int

    def __post_init__(self) -> None:
        if isinstance(self.energy, bool) or not isinstance(self.energy, int) or not 1 <= self.energy <= 5:
            raise ValueError(f"energy out of range: {self.energy}")
        if self.style not in STYLES:
            raise ValueError(f"unsupported style: {self.style}")
        if isinstance(self.bpm, bool) or not isinstance(self.bpm, int) or not 1 <= self.bpm <= 300:
            raise ValueError(f"bpm out of range: {self.bpm}")

    @classmethod
    def from_dict(cls, value: Any) -> "MusicState":
        if not isinstance(value, dict):
            raise ValueError("music state must be an object")
        return cls(value.get("energy"), value.get("style"), value.get("bpm"))

    def to_dict(self) -> dict[str, object]:
        return {"energy": self.energy, "style": self.style, "bpm": self.bpm}


@dataclass(frozen=True)
class WristCommand:
    version: int
    command_id: int
    operation: str
    value: int | str

    def __post_init__(self) -> None:
        if self.version != 1:
            raise ValueError("unsupported command version")
        if (
            isinstance(self.command_id, bool)
            or not isinstance(self.command_id, int)
            or not 1 <= self.command_id <= 0xFFFFFFFF
        ):
            raise ValueError("invalid command id")
        if self.operation == "set_energy":
            if isinstance(self.value, bool) or not isinstance(self.value, int) or not 1 <= self.value <= 5:
                raise ValueError("set_energy requires an integer from 1 to 5")
        elif self.operation == "set_style":
            if not isinstance(self.value, str) or self.value not in STYLES:
                raise ValueError("set_style requires a style id")
        else:
            raise ValueError(f"unsupported operation: {self.operation}")


@dataclass(frozen=True)
class Snapshot:
    session_id: str
    revision: int
    ack_id: int
    phase: Phase
    locked: bool
    eta_ms: int
    current: MusicState
    target: MusicState | None = None
    error: str = ""

    def __post_init__(self) -> None:
        if len(self.session_id) != 16 or any(ch not in "0123456789abcdef" for ch in self.session_id):
            raise ValueError("invalid session id")
        if self.revision < 1:
            raise ValueError("revision must be positive")
        if not 0 <= self.ack_id <= 0xFFFFFFFF:
            raise ValueError("invalid ack id")
        if self.eta_ms < 0:
            raise ValueError("eta must not be negative")
        if self.error not in ERRORS:
            raise ValueError(f"unsupported error: {self.error}")

    def to_dict(self) -> dict[str, object]:
        return {
            "v": 1,
            "kind": "snapshot",
            "session_id": self.session_id,
            "revision": self.revision,
            "ack_id": self.ack_id,
            "phase": self.phase.value,
            "locked": self.locked,
            "eta_ms": self.eta_ms,
            "current": self.current.to_dict(),
            "target": None if self.target is None else self.target.to_dict(),
            "error": self.error or None,
        }


@dataclass(frozen=True)
class EngineSubmission:
    request_id: str
    accepted: bool
    target: MusicState | None = None
    eta_ms: int = 0
    error: str = ""


@dataclass(frozen=True)
class EngineEvent:
    request_id: str
    phase: Phase
    eta_ms: int = 0
    current: MusicState | None = None
    error: str = ""

