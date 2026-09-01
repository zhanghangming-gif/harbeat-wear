from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from flow_wear_gateway.model import STYLES, MusicState, WristCommand


@dataclass(frozen=True)
class Track:
    song_id: int | str
    energy: int
    style: str
    bpm: int

    def __post_init__(self) -> None:
        MusicState(self.energy, self.style, self.bpm)
        if isinstance(self.song_id, bool) or not isinstance(self.song_id, (int, str)):
            raise ValueError("song_id must be an integer or string")
        if str(self.song_id).strip() == "":
            raise ValueError("song_id must not be empty")

    @property
    def music(self) -> MusicState:
        return MusicState(self.energy, self.style, self.bpm)


class MusicCatalog:
    def __init__(self, tracks: list[Track]) -> None:
        if len({str(track.song_id) for track in tracks}) != len(tracks):
            raise ValueError("duplicate song_id in catalog")
        self.tracks = tracks
        self.by_id = {str(track.song_id): track for track in tracks}

    @classmethod
    def load(cls, path: Path) -> "MusicCatalog":
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict) or value.get("schema_version") != 1:
            raise ValueError("invalid music catalog schema")
        raw_tracks = value.get("tracks")
        if not isinstance(raw_tracks, list):
            raise ValueError("catalog tracks must be an array")
        return cls([_track(item) for item in raw_tracks])

    def state_for_song(self, song_id: object) -> MusicState | None:
        track = self.by_id.get(str(song_id))
        return None if track is None else track.music

    def select(self, command: WristCommand, current_song_id: object) -> Track | None:
        candidates = [track for track in self.tracks if str(track.song_id) != str(current_song_id)]
        if command.operation == "set_energy":
            candidates = [track for track in candidates if track.energy == command.value]
            candidates.sort(key=lambda track: (track.style != self._current_style(current_song_id), track.bpm, str(track.song_id)))
        else:
            candidates = [track for track in candidates if track.style == command.value]
            current = self.by_id.get(str(current_song_id))
            energy = 3 if current is None else current.energy
            candidates.sort(key=lambda track: (abs(track.energy - energy), track.bpm, str(track.song_id)))
        return candidates[0] if candidates else None

    def _current_style(self, song_id: object) -> str:
        track = self.by_id.get(str(song_id))
        return "" if track is None else track.style


def _track(value: Any) -> Track:
    if not isinstance(value, dict):
        raise ValueError("catalog track must be an object")
    if value.get("style") not in STYLES:
        raise ValueError(f"unsupported style: {value.get('style')}")
    return Track(value.get("song_id"), value.get("energy"), value.get("style"), value.get("bpm"))

