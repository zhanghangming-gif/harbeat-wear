#!/usr/bin/env python3
"""Generate deterministic Flow Wear audio fixtures in Cypher's cache.

These tones validate real playback and crossfade plumbing. They are not a
replacement for the production dance-music catalog.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import soundfile as sf

TRACKS = {
    101: (84, 196.00),
    102: (90, 220.00),
    103: (96, 246.94),
    104: (102, 261.63),
    105: (108, 293.66),
    201: (104, 329.63),
    202: (100, 349.23),
    203: (102, 392.00),
}


def generate(cache: Path, duration: float, sample_rate: int = 44100) -> None:
    frames = int(duration * sample_rate)
    timeline = np.arange(frames, dtype=np.float64) / sample_rate
    for song_id, (bpm, frequency) in TRACKS.items():
        beat_phase = np.mod(timeline * bpm / 60.0, 1.0)
        beat = np.exp(-beat_phase * 22.0)
        carrier = np.sin(2 * np.pi * frequency * timeline)
        harmonic = 0.35 * np.sin(2 * np.pi * frequency * 1.5 * timeline)
        fade = np.minimum(1.0, np.minimum(timeline / 0.05, (duration - timeline) / 0.05))
        mono = (0.10 * carrier + 0.04 * harmonic + 0.08 * beat) * np.clip(fade, 0, 1)
        stereo = np.column_stack((mono, mono)).astype(np.float32)
        destination = cache / str(song_id) / "original.wav"
        destination.parent.mkdir(parents=True, exist_ok=True)
        sf.write(destination, stereo, sample_rate, subtype="PCM_16")
        print(f"generated song_id={song_id} bpm={bpm} path={destination}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path, default=Path.home() / "cypher" / "cache")
    parser.add_argument("--duration", type=float, default=40.0)
    args = parser.parse_args()
    generate(args.cache, args.duration)


if __name__ == "__main__":
    main()

