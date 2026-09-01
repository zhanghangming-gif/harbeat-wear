import asyncio
import sys

import pytest

from flow_wear_gateway.engine_client import EngineClient
from flow_wear_gateway.fake_engine import FakeEngineServer
from flow_wear_gateway.model import MusicState, Phase, WristCommand
from flow_wear_gateway.protocol.engine_ipc_v1 import decode_line, encode_line


def test_ndjson_rejects_oversized_line() -> None:
    message = {"v": 1, "kind": "x", "body": "x" * 17000}
    try:
        encode_line(message)
    except ValueError as exc:
        assert "line limit" in str(exc)
    else:
        raise AssertionError("oversized line accepted")


def test_ndjson_requires_newline() -> None:
    try:
        decode_line(b'{"v":1,"kind":"hello"}')
    except ValueError as exc:
        assert "framing" in str(exc)
    else:
        raise AssertionError("line without newline accepted")


@pytest.mark.skipif(sys.platform == "win32", reason="AF_UNIX asyncio server is unavailable")
async def test_client_handshake_state_and_transition(tmp_path) -> None:
    socket_path = tmp_path / "engine.sock"
    server = FakeEngineServer(socket_path, transition_seconds=0.2)
    await server.start()
    events = []

    async def on_event(event) -> None:
        events.append(event)

    client = EngineClient(socket_path, ack_timeout=1.0, event_handler=on_event)
    try:
        await client.connect()
        assert await client.get_state() == MusicState(3, "hiphop", 96)
        accepted = await client.submit(WristCommand(1, 42, "set_energy", 5))
        assert accepted.accepted is True
        assert accepted.target.energy == 5  # type: ignore[union-attr]
        await asyncio.sleep(0.3)
        assert events[-1].phase == Phase.COMPLETED
        assert server.request_count == 1
    finally:
        await client.close()
        await server.close()
