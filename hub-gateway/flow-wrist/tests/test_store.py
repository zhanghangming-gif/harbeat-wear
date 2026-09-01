import json

import pytest

from flow_wear_gateway.model import MusicState
from flow_wear_gateway.store import AtomicStateStore, PersistedState


def test_state_round_trip(tmp_path) -> None:
    path = tmp_path / "gateway" / "state.json"
    store = AtomicStateStore(path)
    expected = PersistedState(
        device_id="wrist-1",
        identity_address="AA:BB:CC:DD:EE:FF",
        current=MusicState(4, "funk", 104),
    )
    store.save(expected)
    assert store.load() == expected
    assert json.loads(path.read_text())["schema_version"] == 1


def test_corrupt_state_is_not_silently_accepted(tmp_path) -> None:
    path = tmp_path / "state.json"
    path.write_text("not json")
    with pytest.raises(ValueError, match="state file is invalid"):
        AtomicStateStore(path).load()

