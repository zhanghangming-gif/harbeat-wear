from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _path(name: str, default: str) -> Path:
    return Path(os.environ.get(name, default)).expanduser()


@dataclass(frozen=True)
class Settings:
    adapter_path: str = "/org/bluez/hci0"
    engine_socket: Path = Path("/run/flow-wear/engine.sock")
    state_file: Path = Path("/var/lib/flow-wear/gateway/state.json")
    control_socket: Path = Path("/run/flow-wear/gateway-control.sock")
    log_file: Path = Path("/var/log/flow-wear/gateway.jsonl")
    pair_window_seconds: int = 120
    gatt_timeout_seconds: float = 5.0
    engine_ack_timeout_seconds: float = 0.4
    max_ipc_line_bytes: int = 16384
    no_ble: bool = False

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            adapter_path=os.environ.get("FLOW_WEAR_ADAPTER", "/org/bluez/hci0"),
            engine_socket=_path("FLOW_WEAR_ENGINE_SOCKET", "/run/flow-wear/engine.sock"),
            state_file=_path("FLOW_WEAR_STATE_FILE", "/var/lib/flow-wear/gateway/state.json"),
            control_socket=_path("FLOW_WEAR_CONTROL_SOCKET", "/run/flow-wear/gateway-control.sock"),
            log_file=_path("FLOW_WEAR_LOG_FILE", "/var/log/flow-wear/gateway.jsonl"),
            pair_window_seconds=int(os.environ.get("FLOW_WEAR_PAIR_WINDOW_SECONDS", "120")),
            gatt_timeout_seconds=float(os.environ.get("FLOW_WEAR_GATT_TIMEOUT_SECONDS", "5")),
            engine_ack_timeout_seconds=float(os.environ.get("FLOW_WEAR_ENGINE_ACK_SECONDS", "0.4")),
            max_ipc_line_bytes=int(os.environ.get("FLOW_WEAR_MAX_IPC_LINE", "16384")),
            no_ble=os.environ.get("FLOW_WEAR_NO_BLE", "0").lower() in {"1", "true", "yes"},
        )

