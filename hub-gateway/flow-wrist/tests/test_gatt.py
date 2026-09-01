import asyncio
from collections.abc import Awaitable, Callable

import cbor2

from flow_wear_gateway.gatt import GattSession
from flow_wear_gateway.model import MusicState, Phase, Snapshot
from flow_wear_gateway.protocol.ble_v1 import (
    CATALOG_UUID,
    COMMAND_UUID,
    FLOW_SERVICE_UUID,
    HUB_STATE_UUID,
)


class RecordingGatt:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.payloads: list[bytes] = []

    async def require_encrypted(self) -> None:
        self.calls.append(("encrypted", ""))

    async def discover_service(self, uuid: str) -> None:
        self.calls.append(("discover", uuid))

    async def subscribe_indications(
        self, uuid: str, handler: Callable[[bytes], Awaitable[None]]
    ) -> None:
        self.calls.append(("subscribe", uuid))

    async def write_with_response(self, uuid: str, payload: bytes) -> None:
        self.calls.append(("write", uuid))
        self.payloads.append(payload)


async def test_gatt_initialization_order_is_frozen() -> None:
    port = RecordingGatt()

    async def command_handler(payload: bytes) -> Snapshot:
        raise AssertionError("not called")

    session = GattSession(port, command_handler)
    snapshot = Snapshot(
        "0123456789abcdef", 1, 0, Phase.IDLE, False, 0, MusicState(3, "hiphop", 96)
    )
    await session.initialize(snapshot)
    assert port.calls == [
        ("encrypted", ""),
        ("discover", FLOW_SERVICE_UUID),
        ("subscribe", COMMAND_UUID),
        ("write", CATALOG_UUID),
        ("write", HUB_STATE_UUID),
    ]
    assert session.ready is True


async def test_business_ack_is_written_before_concurrent_engine_progress() -> None:
    port = RecordingGatt()
    accepted = Snapshot(
        "0123456789abcdef",
        2,
        42,
        Phase.ACCEPTED,
        True,
        12000,
        MusicState(3, "hiphop", 96),
        MusicState(5, "hiphop", 108),
    )
    progress = Snapshot(
        "0123456789abcdef",
        3,
        42,
        Phase.PREPARING,
        True,
        11000,
        MusicState(3, "hiphop", 96),
        MusicState(5, "hiphop", 108),
    )
    handler_entered = asyncio.Event()
    release_handler = asyncio.Event()

    async def command_handler(payload: bytes) -> Snapshot:
        del payload
        handler_entered.set()
        await release_handler.wait()
        return accepted

    session = GattSession(port, command_handler)
    initial = Snapshot(
        "0123456789abcdef", 1, 0, Phase.IDLE, False, 0, MusicState(3, "hiphop", 96)
    )
    await session.initialize(initial)
    command_task = asyncio.create_task(session._on_command(b"command"))
    await handler_entered.wait()
    progress_task = asyncio.create_task(session.publish(progress))
    await asyncio.sleep(0)
    release_handler.set()
    await asyncio.gather(command_task, progress_task)

    decoded_payloads = [cbor2.loads(payload) for payload in port.payloads]
    state_payloads = [item for item in decoded_payloads if item.get("kind") == "snapshot"]
    assert [item["phase"] for item in state_payloads] == ["idle", "accepted", "preparing"]
