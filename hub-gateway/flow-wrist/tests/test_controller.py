import asyncio

from flow_wear_gateway.controller import GatewayController
from flow_wear_gateway.model import (
    EngineEvent,
    EngineSubmission,
    MusicState,
    Phase,
    WristCommand,
)


class FakePort:
    def __init__(self) -> None:
        self.calls = 0

    async def submit(self, command: WristCommand) -> EngineSubmission:
        self.calls += 1
        target = MusicState(
            int(command.value) if command.operation == "set_energy" else 3,
            str(command.value) if command.operation == "set_style" else "hiphop",
            102,
        )
        return EngineSubmission("gw-test", True, target, 12000)


async def test_duplicate_command_is_not_sent_to_engine_twice() -> None:
    engine = FakePort()
    controller = GatewayController(
        engine, MusicState(3, "hiphop", 96), session_id="0123456789abcdef"
    )
    command = WristCommand(1, 42, "set_energy", 5)
    first = await controller.handle_command(command)
    duplicate = await controller.handle_command(command)
    assert engine.calls == 1
    assert duplicate == first


async def test_locked_command_is_rejected_as_busy() -> None:
    engine = FakePort()
    controller = GatewayController(
        engine, MusicState(3, "hiphop", 96), session_id="0123456789abcdef"
    )
    await controller.handle_command(WristCommand(1, 42, "set_energy", 5))
    busy = await controller.handle_command(WristCommand(1, 43, "set_style", "funk"))
    assert busy.error == "busy"
    assert busy.locked is True
    assert engine.calls == 1


async def test_engine_completion_updates_current_before_unlock() -> None:
    engine = FakePort()
    controller = GatewayController(
        engine, MusicState(3, "hiphop", 96), session_id="0123456789abcdef"
    )
    await controller.handle_command(WristCommand(1, 42, "set_energy", 5))
    completed = await controller.handle_engine_event(
        EngineEvent("gw-test", Phase.COMPLETED, current=MusicState(5, "hiphop", 102))
    )
    assert completed is not None
    assert completed.current.energy == 5
    assert completed.locked is False


async def test_engine_timeout_does_not_claim_acceptance() -> None:
    class TimeoutPort:
        async def submit(self, command: WristCommand) -> EngineSubmission:
            await asyncio.sleep(0)
            raise asyncio.TimeoutError

    controller = GatewayController(
        TimeoutPort(), MusicState(3, "hiphop", 96), session_id="0123456789abcdef"
    )
    result = await controller.handle_command(WristCommand(1, 42, "set_energy", 5))
    assert result.phase == Phase.REJECTED
    assert result.error == "engine_error"

