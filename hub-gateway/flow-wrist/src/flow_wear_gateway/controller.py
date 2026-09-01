from __future__ import annotations

import asyncio
import secrets
from collections.abc import Awaitable, Callable
from typing import Protocol

from flow_wear_gateway.model import (
    EngineEvent,
    EngineSubmission,
    MusicState,
    Phase,
    Snapshot,
    WristCommand,
)


class EnginePort(Protocol):
    async def submit(self, command: WristCommand) -> EngineSubmission: ...


SnapshotHandler = Callable[[Snapshot], Awaitable[None]]


class GatewayController:
    """Command lifecycle and the sole authority for Wrist snapshots."""

    def __init__(
        self,
        engine: EnginePort,
        current: MusicState,
        *,
        session_id: str | None = None,
        snapshot_handler: SnapshotHandler | None = None,
    ) -> None:
        self.engine = engine
        self.current = current
        self.session_id = session_id or secrets.token_hex(8)
        self.snapshot_handler = snapshot_handler
        self.revision = 0
        self.ready = True
        self.locked = False
        self.target: MusicState | None = None
        self.eta_ms = 0
        self.active_request_id: str | None = None
        self.active_command_id = 0
        self._latest_by_command: dict[int, Snapshot] = {}
        self._lock = asyncio.Lock()

    def initial_snapshot(self) -> Snapshot:
        return self._new_snapshot(0, Phase.IDLE, locked=False)

    async def handle_command(self, command: WristCommand) -> Snapshot:
        async with self._lock:
            previous = self._latest_by_command.get(command.command_id)
            if previous is not None:
                return previous
            if not self.ready:
                snapshot = self._new_snapshot(
                    command.command_id, Phase.REJECTED, locked=False, error="engine_error"
                )
                self._latest_by_command[command.command_id] = snapshot
                return snapshot
            if self.locked:
                snapshot = self._new_snapshot(
                    command.command_id,
                    Phase.REJECTED,
                    locked=True,
                    target=self.target,
                    eta_ms=self.eta_ms,
                    error="busy",
                )
                self._latest_by_command[command.command_id] = snapshot
                return snapshot
            try:
                result = await self.engine.submit(command)
            except (ConnectionError, OSError, TimeoutError, asyncio.TimeoutError):
                self.ready = False
                snapshot = self._new_snapshot(
                    command.command_id, Phase.REJECTED, locked=False, error="engine_error"
                )
                self._latest_by_command[command.command_id] = snapshot
                return snapshot
            if not result.accepted:
                snapshot = self._new_snapshot(
                    command.command_id,
                    Phase.REJECTED,
                    locked=False,
                    error=result.error or "engine_error",
                )
                self._latest_by_command[command.command_id] = snapshot
                return snapshot
            if result.target is None:
                raise ValueError("accepted engine response has no target")
            self.locked = True
            self.target = result.target
            self.eta_ms = result.eta_ms
            self.active_request_id = result.request_id
            self.active_command_id = command.command_id
            snapshot = self._new_snapshot(
                command.command_id,
                Phase.ACCEPTED,
                locked=True,
                target=self.target,
                eta_ms=self.eta_ms,
            )
            self._latest_by_command[command.command_id] = snapshot
            return snapshot

    async def handle_engine_event(self, event: EngineEvent) -> Snapshot | None:
        async with self._lock:
            if event.request_id != self.active_request_id or not self.locked:
                return None
            if event.phase in {Phase.PREPARING, Phase.TRANSITIONING}:
                if event.eta_ms > self.eta_ms:
                    return None
                self.eta_ms = event.eta_ms
                snapshot = self._new_snapshot(
                    self.active_command_id,
                    event.phase,
                    locked=True,
                    target=self.target,
                    eta_ms=self.eta_ms,
                )
            elif event.phase == Phase.COMPLETED and event.current is not None:
                self.current = event.current
                self.locked = False
                self.eta_ms = 0
                snapshot = self._new_snapshot(
                    self.active_command_id,
                    Phase.COMPLETED,
                    locked=False,
                    target=event.current,
                )
                self.active_request_id = None
                self.target = None
            elif event.phase in {Phase.REJECTED, Phase.ERROR}:
                self.locked = False
                self.eta_ms = 0
                snapshot = self._new_snapshot(
                    self.active_command_id,
                    event.phase,
                    locked=False,
                    target=self.target,
                    error=event.error or "engine_error",
                )
                self.active_request_id = None
                self.target = None
            else:
                return None
            self._latest_by_command[self.active_command_id] = snapshot
        if self.snapshot_handler is not None:
            await self.snapshot_handler(snapshot)
        return snapshot

    def mark_engine_offline(self) -> None:
        self.ready = False

    def reconcile(self, current: MusicState) -> Snapshot:
        self.current = current
        self.ready = True
        self.locked = False
        self.target = None
        self.eta_ms = 0
        self.active_request_id = None
        self.active_command_id = 0
        return self._new_snapshot(0, Phase.IDLE, locked=False)

    def status(self) -> dict[str, object]:
        return {
            "session_id": self.session_id,
            "revision": self.revision,
            "engine_ready": self.ready,
            "locked": self.locked,
            "current": self.current.to_dict(),
            "target": None if self.target is None else self.target.to_dict(),
            "eta_ms": self.eta_ms,
            "active_command_id": self.active_command_id,
        }

    def _new_snapshot(
        self,
        ack_id: int,
        phase: Phase,
        *,
        locked: bool,
        target: MusicState | None = None,
        eta_ms: int = 0,
        error: str = "",
    ) -> Snapshot:
        self.revision += 1
        return Snapshot(
            session_id=self.session_id,
            revision=self.revision,
            ack_id=ack_id,
            phase=phase,
            locked=locked,
            eta_ms=eta_ms,
            current=self.current,
            target=target,
            error=error,
        )

