import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from gesture_model import GESTURES, classify, load_profile


DEFAULT_PROFILE = Path(__file__).resolve().parents[2] / "profiles" / "gesture_profile_v4.json"


def parse_args():
    parser = argparse.ArgumentParser(description="Replay labeled Flow Ring IMU trials")
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    parser.add_argument("--split", choices=("tuning", "validation", "all"), default="validation")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--fixed-point", action="store_true", help="Replay the generated Q10 v3 decision parameters")
    return parser.parse_args()


def load_trials(paths, split):
    trials = defaultdict(list)
    for path in paths:
        with path.open(newline="", encoding="utf-8") as source:
            for row in csv.DictReader(source):
                if split != "all" and row["dataset_split"] != split:
                    continue
                trials[(row["session_id"], row["trial_id"])].append(row)
    return trials


def main():
    args = parse_args()
    profile = load_profile(args.profile)
    if args.fixed_point:
        profile["fixed_point_replay"] = True
    trials = load_trials(args.inputs, args.split)
    matrix = defaultdict(lambda: defaultdict(int))
    details = []

    for (_, trial_id), rows in sorted(trials.items()):
        expected = rows[0]["expected_gesture"]
        predicted, confidence, scores, features = classify(rows, profile)
        matrix[expected][predicted] += 1
        details.append(
            {
                "trial_id": trial_id,
                "expected": expected,
                "predicted": predicted,
                "confidence_q8": confidence,
                "scores": scores,
                "features": features,
            }
        )

    labels = [*GESTURES, "unknown"]
    total = sum(sum(row.values()) for row in matrix.values())
    correct = sum(matrix[label][label] for label in labels)
    recalls = {}
    for label in GESTURES:
        count = sum(matrix[label].values())
        recalls[label] = matrix[label][label] / count if count else None
    unknown_count = sum(matrix["unknown"].values())
    rejection_rate = matrix["unknown"]["unknown"] / unknown_count if unknown_count else None
    report = {
        "profile_version": profile["gesture_profile_version"],
        "profile_status": profile["status"],
        "fixed_point_replay": args.fixed_point,
        "split": args.split,
        "trial_count": total,
        "overall_accuracy": correct / total if total else None,
        "recall": recalls,
        "unknown_rejection_rate": rejection_rate,
        "confusion_matrix": {expected: dict(predicted) for expected, predicted in matrix.items()},
        "details": details,
    }
    rendered = json.dumps(report, indent=2, ensure_ascii=True)
    print(rendered)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
