#!/usr/bin/env python3
import json
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
REPLAY = ROOT / "tools" / "ring-data" / "replay.py"
PROFILE = ROOT / "profiles" / "gesture_profile_v4.json"
INPUTS = sorted((ROOT / "data" / "ring-gestures").glob("*/samples.csv"))


def run_replay(fixed_point: bool) -> dict:
    with tempfile.TemporaryDirectory() as temp_dir:
        report = Path(temp_dir) / "report.json"
        command = [
            sys.executable,
            str(REPLAY),
            *map(str, INPUTS),
            "--profile",
            str(PROFILE),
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

assert floating["trial_count"] == 198
assert floating["overall_accuracy"] >= 0.92
assert all(value >= 0.88 for value in floating["recall"].values())
assert floating["unknown_rejection_rate"] < 0.98, (
    "Update the Gate 2 report when the strict rejection target is reached"
)
assert summary(floating) == summary(fixed)

print(
    "profile v4 replay PASS: "
    f"trials={floating['trial_count']} "
    f"accuracy={floating['overall_accuracy']:.1%} "
    f"unknown_rejection={floating['unknown_rejection_rate']:.1%} "
    "float_q10_match=yes"
)
