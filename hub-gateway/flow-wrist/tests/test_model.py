import pytest

from flow_wear_gateway.model import MusicState, WristCommand


def test_music_state_rejects_unknown_style() -> None:
    with pytest.raises(ValueError, match="unsupported style"):
        MusicState(3, "house", 120)


def test_wrist_command_validates_operation_value_pair() -> None:
    assert WristCommand(1, 42, "set_energy", 5).command_id == 42
    with pytest.raises(ValueError, match="set_style requires"):
        WristCommand(1, 43, "set_style", 5)


def test_bool_is_not_accepted_as_energy() -> None:
    with pytest.raises(ValueError, match="set_energy requires"):
        WristCommand(1, 44, "set_energy", True)

