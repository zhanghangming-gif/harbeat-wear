#!/usr/bin/env python3
"""Generate deterministic development-only Ring one-shot audio fixtures."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import soundfile as sf


SAMPLE_RATE = 44100


def _time(duration: float) -> np.ndarray:
    return np.arange(int(SAMPLE_RATE * duration), dtype=np.float64) / SAMPLE_RATE


def _normalize(mono: np.ndarray, peak: float = 0.82) -> np.ndarray:
    maximum = float(np.max(np.abs(mono)) or 1.0)
    return (mono * (peak / maximum)).astype(np.float32)


def snare_impact() -> np.ndarray:
    t = _time(0.28)
    rng = np.random.default_rng(1001)
    noise = rng.standard_normal(len(t)) * np.exp(-t * 22.0)
    body = np.sin(2 * np.pi * (190.0 - 90.0 * t) * t) * np.exp(-t * 16.0)
    return _normalize(0.72 * noise + 0.55 * body)


def air_horn() -> np.ndarray:
    t = _time(0.75)
    env = np.minimum(t / 0.025, 1.0) * np.exp(-2.0 * np.maximum(t - 0.12, 0.0))
    signal = sum(
        weight * (2.0 * ((t * frequency) - np.floor(0.5 + t * frequency)))
        for frequency, weight in ((110.0, 0.55), (165.0, 0.35), (220.0, 0.2))
    )
    return _normalize(signal * env)


def beat_stutter() -> np.ndarray:
    t = _time(0.55)
    signal = np.zeros_like(t)
    for start in (0.0, 0.12, 0.24, 0.36):
        offset = np.maximum(t - start, 0.0)
        hit = np.sin(2 * np.pi * (150.0 - 80.0 * offset) * offset)
        hit *= np.exp(-offset * 35.0) * (t >= start)
        signal += hit
    return _normalize(signal)


def bass_drop() -> np.ndarray:
    t = _time(0.9)
    frequency = 130.0 * np.exp(-2.4 * t) + 42.0
    phase = np.cumsum(frequency) * (2 * np.pi / SAMPLE_RATE)
    signal = (np.sin(phase) + 0.28 * np.sin(2.0 * phase)) * np.exp(-1.8 * t)
    return _normalize(signal, 0.88)


def whoosh() -> np.ndarray:
    t = _time(0.48)
    rng = np.random.default_rng(2002)
    noise = rng.standard_normal(len(t))
    smoothed = np.zeros_like(noise)
    state = 0.0
    for index, value in enumerate(noise):
        progress = index / max(len(noise) - 1, 1)
        alpha = 0.985 - 0.82 * progress
        state = alpha * state + (1.0 - alpha) * value
        smoothed[index] = value - state
    envelope = np.sin(np.pi * np.minimum(t / t[-1], 1.0)) ** 0.7
    return _normalize(smoothed * envelope)


def scratch() -> np.ndarray:
    t = _time(0.58)
    rng = np.random.default_rng(3003)
    direction = np.sign(np.sin(2 * np.pi * 7.5 * t))
    frequency = 260.0 + 170.0 * np.sin(2 * np.pi * 5.5 * t)
    phase = np.cumsum(frequency * direction) * (2 * np.pi / SAMPLE_RATE)
    noise = 0.32 * rng.standard_normal(len(t))
    return _normalize((np.sin(phase) + noise) * np.exp(-2.2 * t))


def spinback() -> np.ndarray:
    t = _time(0.68)
    frequency = 1400.0 * np.exp(-5.2 * t) + 35.0
    phase = np.cumsum(frequency) * (2 * np.pi / SAMPLE_RATE)
    envelope = np.minimum(t / 0.006, 1.0) * np.exp(-1.8 * t)
    return _normalize((0.75 * np.sin(phase) + 0.2 * np.sign(np.sin(phase / 2))) * envelope)


EFFECTS = {
    "snare_impact": ("snare_crack.wav", snare_impact),
    "air_horn": ("air_horn.wav", air_horn),
    "beat_stutter": ("beat_juggle_stutter.wav", beat_stutter),
    "bass_drop": ("bass_drop.wav", bass_drop),
    "whoosh": ("whoosh.wav", whoosh),
    "scratch": ("scratch.wav", scratch),
    "spinback": ("spinback.wav", spinback),
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    records = {}
    for effect, (filename, builder) in EFFECTS.items():
        path = args.output / filename
        if path.exists() and not args.force:
            raise SystemExit(f"refusing to overwrite {path}; pass --force explicitly")
        mono = builder()
        stereo = np.column_stack([mono, mono])
        sf.write(path, stereo, SAMPLE_RATE, subtype="PCM_16")
        records[effect] = {
            "file": filename,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "sample_rate_hz": SAMPLE_RATE,
            "channels": 2,
            "duration_ms": round(1000.0 * len(mono) / SAMPLE_RATE, 3),
            "source": "procedurally generated development fixture",
            "license": "project-generated; replace before production release",
        }
        print(f"generated {effect}: {path}")
    manifest = {
        "schema_version": 1,
        "development_fixtures": True,
        "effects": records,
    }
    (args.output / "ring-effects-manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
