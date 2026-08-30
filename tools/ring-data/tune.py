import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

from gesture_model import CLASSIFIER_FEATURES, GESTURES, extract_features, load_profile


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PROFILE = REPOSITORY_ROOT / "ring" / "flow-ring" / "profiles" / "gesture_profile_v1.json"


def trials(paths, split):
    grouped = defaultdict(list)
    for path in paths:
        with path.open(newline="", encoding="utf-8-sig") as source:
            for row in csv.DictReader(source):
                if row["dataset_split"] == split:
                    grouped[(row["session_id"], row["trial_id"])].append(row)
    return grouped


def mean(values):
    return sum(values) / len(values)


def std(values):
    result = math.sqrt(sum((value - mean(values)) ** 2 for value in values) / max(1, len(values) - 1))
    return result if result > 1e-9 else 1.0


def main():
    parser = argparse.ArgumentParser(description="Fit a lightweight Gate 2 gesture profile")
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--base-profile", type=Path, default=DEFAULT_PROFILE)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    base = load_profile(args.base_profile)
    grouped = trials(args.inputs, "tuning")
    vectors = []
    by_label = defaultdict(list)
    for rows in grouped.values():
        label = rows[0]["expected_gesture"]
        features = extract_features(rows, base)
        vector = [features[name] for name in CLASSIFIER_FEATURES]
        vectors.append(vector)
        by_label[label].append(vector)
    missing = [gesture for gesture in GESTURES if not by_label[gesture]]
    if missing:
        raise SystemExit(f"missing tuning labels: {', '.join(missing)}")
    scales = {name: std([vector[index] for vector in vectors]) for index, name in enumerate(CLASSIFIER_FEATURES)}
    centroids = {}
    for gesture in GESTURES:
        centroids[gesture] = [mean([vector[index] for vector in by_label[gesture]]) for index in range(len(CLASSIFIER_FEATURES))]

    # Select the distance cutoff and class-separation margin from tuning trials.
    distances = []
    gaps = []
    for rows in grouped.values():
        label = rows[0]["expected_gesture"]
        features = extract_features(rows, base)
        d = {gesture: sum(((features[name] - centroids[gesture][i]) / scales[name]) ** 2 for i, name in enumerate(CLASSIFIER_FEATURES)) for gesture in GESTURES}
        ordered = sorted(d.values())
        nearest = min(d, key=d.get)
        distances.append((label, min(d.values()), label == nearest, ordered[1] - ordered[0]))
    candidate_max = sorted({max(0.01, item[1]) for item in distances})
    candidate_margin = sorted({0.0, *[max(0.0, item[3]) for item in distances]})
    best = None
    for max_distance_candidate in candidate_max:
        for margin_candidate in candidate_margin:
            recalls = {gesture: [item for item in distances if item[0] == gesture] for gesture in GESTURES}
            gesture_score = 0.0
            for gesture, items in recalls.items():
                accepted = sum(item[2] and item[1] <= max_distance_candidate and item[3] >= margin_candidate for item in items)
                gesture_score += accepted / len(items)
            unknown_items = [item for item in distances if item[0] == "unknown"]
            rejected = sum(item[1] > max_distance_candidate or item[3] < margin_candidate for item in unknown_items)
            unknown_score = rejected / len(unknown_items) if unknown_items else 0.0
            objective = (gesture_score / len(GESTURES)) * 0.7 + unknown_score * 0.3
            if best is None or objective > best[0]:
                best = (objective, max_distance_candidate, margin_candidate)
    _, max_distance, distance_margin = best
    profile = dict(base)
    profile.update({
        "status": "tuning_candidate",
        "classifier": "nearest_centroid",
        "classifier_features": list(CLASSIFIER_FEATURES),
        "scales": scales,
        "centroids": centroids,
        "max_distance": max_distance,
        "distance_margin": distance_margin,
        "training_trials": len(grouped),
    })
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(profile, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    print(f"WROTE {args.output} training_trials={len(grouped)} max_distance={max_distance:.3f} distance_margin={distance_margin:.3f}")


if __name__ == "__main__":
    main()
