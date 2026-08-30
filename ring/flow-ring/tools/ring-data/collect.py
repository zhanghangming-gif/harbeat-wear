import argparse
import csv
import json
import math
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import serial


FIELDNAMES = [
    "timestamp_us",
    "accel_x_mg",
    "accel_y_mg",
    "accel_z_mg",
    "gyro_x_mdps",
    "gyro_y_mdps",
    "gyro_z_mdps",
    "touch_state",
    "expected_gesture",
    "performer_id",
    "session_id",
    "board_orientation",
    "firmware_version",
    "gesture_profile_version",
    "dataset_split",
    "trial_id",
    "intensity",
    "context",
]

GESTURES = ("punch_forward", "flick_up", "swipe_side", "wrist_roll", "unknown")


def parse_args():
    parser = argparse.ArgumentParser(description="Collect touch-gated Flow Ring IMU trials")
    parser.add_argument("--port", default="COM3")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--label", choices=GESTURES, required=True)
    parser.add_argument("--repetitions", type=int, default=10)
    parser.add_argument("--performer-id", required=True)
    parser.add_argument("--session-id", default=datetime.now().strftime("%Y%m%d-%H%M%S"))
    parser.add_argument("--orientation", required=True)
    parser.add_argument("--firmware-version", default="0.1.0")
    parser.add_argument("--profile-version", type=int, default=1)
    parser.add_argument("--split", choices=("tuning", "validation"), default="tuning")
    parser.add_argument("--intensity", choices=("light", "medium", "heavy", "none"), default="medium")
    parser.add_argument("--context", choices=("standing", "moving", "beat", "dancing", "interference"), default="standing")
    parser.add_argument("--output-root", type=Path, default=Path(r"D:\work\harbeat\data\ring-gestures"))
    parser.add_argument("--trial-timeout", type=float, default=30.0)
    parser.add_argument(
        "--max-errors",
        type=int,
        default=5,
        help="retry failed/timeout captures up to this many times before stopping",
    )
    return parser.parse_args()


def read_trial(port, timeout):
    deadline = time.monotonic() + timeout
    header = None
    frames = []
    while time.monotonic() < deadline:
        raw = port.readline()
        if not raw:
            continue
        line = raw.decode("ascii", errors="replace").strip()
        if "FLOW_RAW_BEGIN," in line:
            line = line[line.index("FLOW_RAW_BEGIN,"):]
            parts = line.split(",")
            if len(parts) != 5:
                continue
            header = {
                "schema": int(parts[1]),
                "capture_id": int(parts[2]),
                "declared_count": int(parts[3]),
                "sample_rate_hz": int(parts[4]),
            }
            frames = []
        elif "FLOW_RAW_NATIVE," in line:
            line = line[line.index("FLOW_RAW_NATIVE,"):]
            if header is None:
                header = {
                    "schema": 1,
                    "capture_id": None,
                    "declared_count": None,
                    "sample_rate_hz": 208,
                }
                frames = []
            parts = line.split(",")
            if len(parts) == 15:
                values = [int(value) for value in parts[1:]]
                timestamp_us = values[0]
                native = values[1:13]
                touch_state = values[13]
                accel_mg = []
                gyro_mdps = []
                for index in range(0, 6, 2):
                    micro_mps2 = native[index] * 1_000_000 + native[index + 1]
                    accel_mg.append(round(micro_mps2 * 1000 / 9_806_650))
                for index in range(6, 12, 2):
                    micro_rads = native[index] * 1_000_000 + native[index + 1]
                    gyro_mdps.append(round(micro_rads * 180_000 / (math.pi * 1_000_000)))
                frames.append([timestamp_us, *accel_mg, *gyro_mdps, touch_state])
        elif header is not None and "FLOW_RAW," in line:
            line = line[line.index("FLOW_RAW,"):]
            parts = line.split(",")
            if len(parts) == 9:
                frames.append([int(value) for value in parts[1:]])
        elif header is not None and "FLOW_RAW_END," in line:
            line = line[line.index("FLOW_RAW_END,"):]
            parts = line.split(",")
            if len(parts) != 4:
                continue
            end_capture_id = int(parts[1])
            if header["capture_id"] is not None and end_capture_id != header["capture_id"]:
                continue
            header["capture_id"] = end_capture_id
            if header["declared_count"] is None:
                header["declared_count"] = int(parts[2])
            header["actual_count"] = int(parts[2])
            header["truncated"] = int(parts[3])
            if header["declared_count"] != len(frames) or header["actual_count"] != len(frames):
                raise RuntimeError(f"capture count mismatch: {header}, received={len(frames)}")
            if len(frames) < 20:
                raise RuntimeError(f"capture too short: received only {len(frames)} frames")
            return header, frames
    raise TimeoutError("no complete FLOW_RAW block received")


def append_trial(csv_path, args, trial_id, frames):
    exists = csv_path.exists()
    with csv_path.open("a", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=FIELDNAMES)
        if not exists:
            writer.writeheader()
        for frame in frames:
            row = dict(zip(FIELDNAMES[:8], frame))
            row.update(
                expected_gesture=args.label,
                performer_id=args.performer_id,
                session_id=args.session_id,
                board_orientation=args.orientation,
                firmware_version=args.firmware_version,
                gesture_profile_version=args.profile_version,
                dataset_split=args.split,
                trial_id=trial_id,
                intensity=args.intensity,
                context=args.context,
            )
            writer.writerow(row)


def main():
    args = parse_args()
    session_dir = args.output_root / args.session_id
    session_dir.mkdir(parents=True, exist_ok=True)
    csv_path = session_dir / "samples.csv"
    manifest_path = session_dir / "manifest.jsonl"

    with serial.Serial(args.port, args.baud, timeout=0.25, dsrdtr=False) as port:
        port.dtr = True
        port.reset_input_buffer()
        print(f"SESSION {args.session_id} label={args.label} split={args.split}", flush=True)
        repetition = 1
        errors = 0
        while repetition <= args.repetitions:
            print(
                f"READY {repetition}/{args.repetitions}: hold USER, perform {args.label}, then release",
                flush=True,
            )
            try:
                header, frames = read_trial(port, args.trial_timeout)
            except (TimeoutError, RuntimeError) as error:
                errors += 1
                print(
                    f"RETRY repetition={repetition} error={errors}/{args.max_errors}: {error}",
                    file=sys.stderr,
                    flush=True,
                )
                if errors >= args.max_errors:
                    print("STOPPED: too many capture errors", file=sys.stderr, flush=True)
                    return 2
                port.reset_input_buffer()
                continue

            trial_id = f"{args.session_id}-{args.label}-{int(time.time() * 1000)}"
            append_trial(csv_path, args, trial_id, frames)
            record = {
                "trial_id": trial_id,
                "captured_at": datetime.now(timezone.utc).isoformat(),
                "label": args.label,
                "performer_id": args.performer_id,
                "session_id": args.session_id,
                "orientation": args.orientation,
                "firmware_version": args.firmware_version,
                "gesture_profile_version": args.profile_version,
                "dataset_split": args.split,
                "intensity": args.intensity,
                "context": args.context,
                **header,
            }
            with manifest_path.open("a", encoding="utf-8") as manifest:
                manifest.write(json.dumps(record, ensure_ascii=True) + "\n")
            print(
                f"SAVED {repetition}/{args.repetitions} samples={len(frames)} truncated={header['truncated']}",
                flush=True,
            )
            repetition += 1

    print(f"COMPLETE {csv_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
