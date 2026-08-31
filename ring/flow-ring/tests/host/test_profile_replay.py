#!/usr/bin/env python3
import json
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
REPLAY = ROOT / "tools" / "ring-data" / "replay.py"
PROFILE = ROOT / "profiles" / "gesture_profile_v5.json"
PROFILE_V6 = ROOT / "profiles" / "gesture_profile_v6.json"
ALL_INPUTS = sorted((ROOT / "data" / "ring-gestures").glob("*/samples.csv"))
INPUTS = [path for path in ALL_INPUTS if "-V6" not in path.parent.name]
SEALED_V6_INPUTS = [path for path in ALL_INPUTS if "VALIDATION-V6" in path.parent.name]


def run_replay(fixed_point: bool, profile=PROFILE, inputs=INPUTS) -> dict:
    with tempfile.TemporaryDirectory() as temp_dir:
        report = Path(temp_dir) / "report.json"
        command = [
            sys.executable,
            str(REPLAY),
            *map(str, inputs),
            "--profile",
            str(profile),
            "--split",
            "validation",
            "--report",
            str(report),
        ]
        if fixed_point:
            command.append("--fixed-point")
        subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
        return json.loads(report.read_text(encoding="utf-8"))


def summary(report: dict) -> dict:
    return {
        "trial_count": report["trial_count"],
        "overall_accuracy": report["overall_accuracy"],
        "recall": report["recall"],
        "unknown_rejection_rate": report["unknown_rejection_rate"],
        "confusion_matrix": report["confusion_matrix"],
    }


floating = run_replay(False)
fixed = run_replay(True)
sealed_v6 = run_replay(False, PROFILE_V6, SEALED_V6_INPUTS)
sealed_v6_fixed = run_replay(True, PROFILE_V6, SEALED_V6_INPUTS)

assert floating["trial_count"] == 198
assert floating["overall_accuracy"] >= 0.95
assert all(value >= 0.88 for value in floating["recall"].values())
assert floating["unknown_rejection_rate"] == 1.0
assert summary(floating) == summary(fixed)
assert sealed_v6["trial_count"] == 40
assert sealed_v6["recall"]["flick_up"] == 1.0
assert sealed_v6["recall"]["swipe_side"] == 1.0
assert sealed_v6["unknown_rejection_rate"] == 0.75
assert summary(sealed_v6) == summary(sealed_v6_fixed)

print(
    "profile v5 replay PASS: "
    f"trials={floating['trial_count']} "
    f"accuracy={floating['overall_accuracy']:.1%} "
    f"unknown_rejection={floating['unknown_rejection_rate']:.1%} "
    "float_q10_match=yes"
)
print(
    "profile v6 sealed replay RECORDED (not accepted): "
    f"trials={sealed_v6['trial_count']} "
    f"accuracy={sealed_v6['overall_accuracy']:.1%} "
    f"unknown_rejection={sealed_v6['unknown_rejection_rate']:.1%} "
    "float_q10_match=yes"
)
