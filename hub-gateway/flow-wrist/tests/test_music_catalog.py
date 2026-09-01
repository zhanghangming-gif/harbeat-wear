from flow_wear_gateway.model import WristCommand
from flow_wear_gateway.music_catalog import MusicCatalog, Track


def catalog() -> MusicCatalog:
    return MusicCatalog([
        Track(1, 3, "hiphop", 96), Track(2, 5, "hiphop", 108),
        Track(3, 5, "funk", 110), Track(4, 3, "breaking", 100),
    ])


def test_energy_prefers_current_style() -> None:
    selected = catalog().select(WristCommand(1, 42, "set_energy", 5), 1)
    assert selected is not None and selected.song_id == 2


def test_style_prefers_nearest_energy() -> None:
    selected = catalog().select(WristCommand(1, 43, "set_style", "breaking"), 2)
    assert selected is not None and selected.song_id == 4


def test_no_matching_candidate_is_explicit() -> None:
    assert catalog().select(WristCommand(1, 44, "set_style", "locking"), 1) is None

