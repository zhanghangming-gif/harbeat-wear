#!/usr/bin/env python3
"""Install spoken gesture-name effects into the RK Audio Engine and Gateway."""

from __future__ import annotations

import json
import shutil
from pathlib import Path


ENGINE_PATH = Path("/home/cat/cypher/audio-engine/engine.py")
GATEWAY_CONFIG_PATH = Path("/home/cat/flow-ring-gateway/gateway.json")
SAMPLES_DIR = Path("/home/cat/cypher/samples")

EFFECT_FILES = {
    "gesture_punch_forward": "gesture_punch_forward.wav",
    "gesture_flick_up": "gesture_flick_up.wav",
    "gesture_swipe_side": "gesture_swipe_side.wav",
    "gesture_wrist_roll": "gesture_wrist_roll.wav",
}


def backup_once(path: Path) -> None:
    backup = path.with_name(path.name + ".before-gesture-names")
    if not backup.exists():
        shutil.copy2(path, backup)


def install_engine_effects() -> None:
    missing = [name for name in EFFECT_FILES.values() if not (SAMPLES_DIR / name).is_file()]
    if missing:
        raise SystemExit(f"missing gesture WAV files: {', '.join(missing)}")

    backup_once(ENGINE_PATH)
    source = ENGINE_PATH.read_text(encoding="utf-8-sig")
    if '"gesture_flick_up": "gesture_flick_up.wav"' not in source:
        anchor = '    "spinback": "spinback.wav",\n}'
        addition = """    "spinback": "spinback.wav",
    "gesture_punch_forward": "gesture_punch_forward.wav",
    "gesture_flick_up": "gesture_flick_up.wav",
    "gesture_swipe_side": "gesture_swipe_side.wav",
    "gesture_wrist_roll": "gesture_wrist_roll.wav",
}"""
        if anchor not in source:
            raise SystemExit("RING_EFFECT_FILES anchor not found")
        source = source.replace(anchor, addition, 1)

    if '"gesture_flick_up": 1.0' not in source:
        anchor = '    "spinback": 1.3,\n}'
        addition = """    "spinback": 1.3,
    "gesture_punch_forward": 1.0,
    "gesture_flick_up": 1.0,
    "gesture_swipe_side": 1.0,
    "gesture_wrist_roll": 1.0,
}"""
        if anchor not in source:
            raise SystemExit("RING_EFFECT_GAIN anchor not found")
        source = source.replace(anchor, addition, 1)

    compile(source, str(ENGINE_PATH), "exec")
    ENGINE_PATH.write_text(source, encoding="utf-8")


def install_gateway_mapping() -> None:
    backup_once(GATEWAY_CONFIG_PATH)
    config = json.loads(GATEWAY_CONFIG_PATH.read_text(encoding="utf-8"))
    mapping = {
        "punch_forward": "gesture_punch_forward",
        "flick_up": "gesture_flick_up",
        "swipe_side": "gesture_swipe_side",
        "wrist_roll": "gesture_wrist_roll",
    }
    config["banks"]["performance"] = mapping
    config["banks"]["dj"] = dict(mapping)
    GATEWAY_CONFIG_PATH.write_text(
        json.dumps(config, indent=2, ensure_ascii=True) + "\n", encoding="utf-8"
    )


def main() -> None:
    install_engine_effects()
    install_gateway_mapping()
    print("installed spoken gesture-name effects and gateway mappings")


if __name__ == "__main__":
    main()
