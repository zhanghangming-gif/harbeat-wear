import asyncio
import sys

import pytest

from flow_wear_gateway.cypher_adapter import CypherEngineAdapter
from flow_wear_gateway.engine_client import EngineClient
from flow_wear_gateway.model import Phase, WristCommand
from flow_wear_gateway.music_catalog import MusicCatalog, Track


class FakeCypher:
    def __init__(self) -> None:
        self.song_id = 1
        self.transitions: list[int | str] = []

    async def state(self):
        return {"ok": True, "current_song_id": self.song_id, "in_transition": False}

    async def validate(self, song_id):
        return True

    async def transition(self, song_id, fade_seconds):
        self.transitions.append(song_id)
        self.song_id = song_id
        return {"ok": True}


@pytest.mark.skipif(sys.platform == "win32", reason="AF_UNIX asyncio server is unavailable")
async def test_gateway_to_cypher_adapter_contract(tmp_path) -> None:
    catalog = MusicCatalog([Track(1, 3, "hiphop", 96), Track(2, 5, "hiphop", 108)])
    cypher = FakeCypher()
    adapter = CypherEngineAdapter(tmp_path / "engine.sock", catalog, cypher, transition_seconds=0.1)
    await adapter.start()
    events = []

    async def on_event(event) -> None:
        events.append(event)

    client = EngineClient(tmp_path / "engine.sock", ack_timeout=1, event_handler=on_event)
    try:
        await client.connect()
        assert (await client.get_state()).energy == 3
        result = await client.submit(WristCommand(1, 42, "set_energy", 5))
        assert result.accepted and result.target is not None and result.target.energy == 5
        await asyncio.sleep(0.1)
        assert cypher.transitions == [2]
        assert events[-1].phase == Phase.COMPLETED
    finally:
        await client.close()
        await adapter.close()

