import json
import math
from pathlib import Path


GESTURES = ("punch_forward", "flick_up", "swipe_side", "wrist_roll")
CLASSIFIER_FEATURES = (
    "accel_peak_x", "accel_peak_y", "accel_peak_z",
    "accel_energy_x", "accel_energy_y", "accel_energy_z",
    "gyro_peak_x", "gyro_peak_y", "gyro_peak_z",
    "gyro_angle_x", "gyro_angle_y", "gyro_angle_z",
    "linear_impact", "total_accel_energy",
)


def load_profile(path):
    with Path(path).open(encoding="utf-8") as source:
        return json.load(source)


def _low_pass(values, alpha):
    filtered = []
    current = values[0]
    for value in values:
        current += alpha * (value - current)
        filtered.append(current)
    return filtered


def extract_features(rows, profile):
    if len(rows) < profile["minimum_samples"]:
        raise ValueError(f"trial has only {len(rows)} samples")

    baseline_count = min(profile["baseline_samples"], len(rows))
    timestamps = [int(row["timestamp_us"]) for row in rows]
    accel = [[float(row[f"accel_{axis}_mg"]) for row in rows] for axis in "xyz"]
    gyro = [[float(row[f"gyro_{axis}_mdps"]) for row in rows] for axis in "xyz"]
    accel_base = [sum(axis[:baseline_count]) / baseline_count for axis in accel]
    gyro_base = [sum(axis[:baseline_count]) / baseline_count for axis in gyro]
    alpha = profile["low_pass_alpha"]
    accel_filtered = [_low_pass([value - accel_base[i] for value in axis], alpha) for i, axis in enumerate(accel)]
    gyro_filtered = [_low_pass([value - gyro_base[i] for value in axis], alpha) for i, axis in enumerate(gyro)]

    features = {
        "duration_ms": (timestamps[-1] - timestamps[0]) / 1000.0,
    }
    accel_norm_peak = 0.0
    gyro_norm_peak = 0.0
    for sample in range(len(rows)):
        accel_norm_peak = max(
            accel_norm_peak,
            math.sqrt(sum(accel_filtered[axis][sample] ** 2 for axis in range(3))),
        )
        gyro_norm_peak = max(
            gyro_norm_peak,
            math.sqrt(sum(gyro_filtered[axis][sample] ** 2 for axis in range(3))),
        )
    features["accel_norm_peak"] = accel_norm_peak
    features["gyro_norm_peak"] = gyro_norm_peak
    for index, axis in enumerate("xyz"):
        features[f"accel_peak_{axis}"] = max(abs(value) for value in accel_filtered[index])
        features[f"accel_pos_peak_{axis}"] = max(accel_filtered[index])
        features[f"accel_energy_{axis}"] = sum(value * value for value in accel_filtered[index]) / len(rows)
        features[f"gyro_peak_{axis}"] = max(abs(value) for value in gyro_filtered[index])
        angle = 0.0
        signed_angle = 0.0
        for sample_index in range(1, len(rows)):
            dt_s = (timestamps[sample_index] - timestamps[sample_index - 1]) / 1_000_000.0
            rate_dps = gyro_filtered[index][sample_index] / 1000.0
            angle += abs(rate_dps) * dt_s
            signed_angle += rate_dps * dt_s
        features[f"gyro_angle_{axis}"] = angle
        features[f"gyro_signed_angle_{axis}"] = signed_angle

    features["linear_impact"] = max(
        math.sqrt(sum(accel_filtered[axis][sample] ** 2 for axis in range(3)))
        for sample in range(len(rows))
    )
    features["total_accel_energy"] = sum(
        features[f"accel_energy_{axis}"] for axis in "xyz"
    )
    end_start = int(0.8 * len(rows))
    accel_total_energy = sum(
        sum(value * value for value in axis) for axis in accel_filtered
    )
    accel_end_energy = sum(
        sum(value * value for value in axis[end_start:]) for axis in accel_filtered
    )
    features["accel_end_energy_share"] = accel_end_energy / max(accel_total_energy, 1e-9)
    groups = (
        ("accel_peak", "accel_peak_share"),
        ("accel_energy", "accel_energy_share"),
        ("gyro_peak", "gyro_peak_share"),
        ("gyro_angle", "gyro_angle_share"),
    )
    for source, target in groups:
        total = sum(features[f"{source}_{axis}"] for axis in "xyz")
        for axis in "xyz":
            features[f"{target}_{axis}"] = features[f"{source}_{axis}"] / max(total, 1e-9)
    for axis in "xyz":
        features[f"gyro_direction_{axis}"] = (
            features[f"gyro_signed_angle_{axis}"] / max(features[f"gyro_angle_{axis}"], 1e-9)
        )
    return features


def _ramp(value, low, high):
    if high <= low:
        return 0.0
    return max(0.0, min(1.0, (value - low) / (high - low)))


def score(features, rule):
    positive_weight = 0.0
    result = 0.0
    for term in rule["terms"]:
        contribution = _ramp(features[term["feature"]], term["low"], term["high"])
        weight = float(term["weight"])
        if weight > 0:
            positive_weight += weight
        result += weight * contribution
    if positive_weight == 0:
        return 0
    return max(0, min(255, round(255.0 * result / positive_weight)))


def _c_div(value, divisor):
    """Integer division with C99 truncation toward zero."""
    if value >= 0:
        return value // divisor
    return -((-value) // divisor)


def _classify_firmware_heuristic(rows, profile):
    """Replay the deployed v1 C heuristic in the units used by the firmware.

    The CSV format stores rounded mg and mdps, so this is equivalent to the
    device classifier within that capture quantization. It deliberately does
    not apply the low-pass/centroid feature pipeline.
    """
    minimum_samples = int(profile["minimum_samples"])
    rows = rows[: int(profile.get("maximum_samples", 256))]
    if len(rows) < minimum_samples:
        raise ValueError(f"trial has only {len(rows)} samples")

    timestamps = [int(row["timestamp_us"]) for row in rows]
    accel = [
        [round(float(row[f"accel_{axis}_mg"]) * 9806.65) for row in rows]
        for axis in "xyz"
    ]
    gyro = [
        [round(float(row[f"gyro_{axis}_mdps"]) * math.pi * 1_000_000 / 180_000) for row in rows]
        for axis in "xyz"
    ]
    baseline_count = min(int(profile["baseline_samples"]), len(rows))
    accel_base = [_c_div(sum(axis[:baseline_count]), baseline_count) for axis in accel]
    gyro_base = [_c_div(sum(axis[:baseline_count]), baseline_count) for axis in gyro]

    accel_peak = [0, 0, 0]
    gyro_peak = [0, 0, 0]
    linear_impact = 0
    gyro_angle_x_internal = 0
    for sample_index in range(len(rows)):
        accel_delta = [accel[axis][sample_index] - accel_base[axis] for axis in range(3)]
        gyro_delta = [gyro[axis][sample_index] - gyro_base[axis] for axis in range(3)]
        for axis in range(3):
            accel_peak[axis] = max(accel_peak[axis], abs(accel_delta[axis]))
            gyro_peak[axis] = max(gyro_peak[axis], abs(gyro_delta[axis]))
        linear_impact = max(linear_impact, math.isqrt(sum(value * value for value in accel_delta)))
        if sample_index:
            dt_us = timestamps[sample_index] - timestamps[sample_index - 1]
            gyro_angle_x_internal += abs(gyro_delta[0]) * dt_us // 1_000_000 // 1_000

    params = profile["score_parameters"]
    punch = accel_peak[0] // 1_000_000 * params["punch_accel_x_coarse"] + accel_peak[0] // 100_000
    flick = (
        accel_peak[2] // 1_000_000 * params["flick_accel_z"]
        + gyro_peak[1] // 1_000_000 * params["flick_gyro_y"]
    )
    swipe = (
        accel_peak[1] // 1_000_000 * params["swipe_accel_y"]
        - accel_peak[0] // 1_000_000 * params["swipe_accel_x_penalty"]
    )
    roll = (
        gyro_angle_x_internal // 1_000 * params["roll_gyro_angle_x"]
        - linear_impact // 1_000_000 * params["roll_impact_penalty"]
    )
    scores = dict(zip(GESTURES, (punch, flick, swipe, roll)))
    ordered = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    best_gesture, best_score = ordered[0]
    second_score = max(0, ordered[1][1])
    features = {
        **{f"firmware_accel_peak_{axis}_umps2": accel_peak[index] for index, axis in enumerate("xyz")},
        **{f"firmware_gyro_peak_{axis}_urads": gyro_peak[index] for index, axis in enumerate("xyz")},
        "firmware_gyro_angle_x_internal": gyro_angle_x_internal,
        "firmware_linear_impact_umps2": linear_impact,
        "sample_count": len(rows),
    }
    if (
        best_score < int(profile["minimum_score"])
        or best_score - second_score < int(profile["minimum_margin"])
    ):
        return "unknown", 0, scores, features
    confidence = min(255, (best_score - second_score) * 255 // best_score)
    return best_gesture, confidence, scores, features


def classify(rows, profile):
    if profile.get("classifier") == "firmware_heuristic_v1":
        return _classify_firmware_heuristic(rows, profile)
    features = extract_features(rows, profile)
    if profile.get("classifier") in (
        "directional_prototype_v3",
        "directional_prototype_v4",
        "directional_prototype_v5",
        "directional_prototype_v6",
    ):
        if profile.get("fixed_point_replay"):
            q = int(profile.get("fixed_point_q", 1024))
            values = []
            for name in profile["classifier_features"]:
                raw = round(features[name] * q)
                center = round(float(profile["feature_center"][name]) * q)
                scale = max(1, round(float(profile["feature_scale"][name]) * q))
                values.append(int((raw - center) * q / scale))
        else:
            values = [
                (features[name] - float(profile["feature_center"][name]))
                / max(float(profile["feature_scale"][name]), 1e-9)
                for name in profile["classifier_features"]
            ]
        ranked = []
        for prototype in profile["prototypes"]:
            targets = (
                [round(float(target) * q) for target in prototype["values"]]
                if profile.get("fixed_point_replay")
                else prototype["values"]
            )
            distance = sum((value - float(target)) ** 2 for value, target in zip(values, targets))
            ranked.append((distance, prototype["label"]))
        ranked.sort()
        best_distance, best_gesture = ranked[0]
        if best_gesture == "unknown":
            return "unknown", 0, {gesture: 0 for gesture in GESTURES}, features
        gate = profile.get("completeness_gates", {}).get(best_gesture)
        if gate:
            if gate.get("classifier") == "completion_prototype_v6":
                completion_ranked = []
                for prototype in gate["prototypes"]:
                    targets = (
                        [round(float(target) * q) for target in prototype["values"]]
                        if profile.get("fixed_point_replay")
                        else prototype["values"]
                    )
                    distance = sum(
                        (value - float(target)) ** 2
                        for value, target in zip(values, targets)
                    )
                    completion_ranked.append((distance, prototype["complete"]))
                if not min(completion_ranked)[1]:
                    return "unknown", 0, {gesture: 0 for gesture in GESTURES}, features
            elif features[gate["feature"]] < float(gate["threshold"]):
                return "unknown", 0, {gesture: 0 for gesture in GESTURES}, features
            if features["duration_ms"] < float(gate.get("minimum_duration_ms", 0.0)):
                return "unknown", 0, {gesture: 0 for gesture in GESTURES}, features
            maximum_feature = gate.get("maximum_feature")
            if (
                maximum_feature is not None
                and features[maximum_feature] > float(gate["maximum_threshold"])
            ):
                return "unknown", 0, {gesture: 0 for gesture in GESTURES}, features
            if features["accel_end_energy_share"] < float(
                gate.get("minimum_accel_end_energy_share", 0.0)
            ):
                return "unknown", 0, {gesture: 0 for gesture in GESTURES}, features
        second_distance = ranked[1][0]
        confidence = max(
            0,
            min(255, round(255.0 * (second_distance - best_distance) / max(second_distance, 1e-9))),
        )
        class_distances = {
            gesture: min(
                distance for distance, label in ranked if label == gesture
            )
            for gesture in GESTURES
        }
        scores = {
            gesture: round(255.0 / (1.0 + class_distances[gesture]))
            for gesture in GESTURES
        }
        return best_gesture, confidence, scores, features
    if profile.get("classifier") == "nearest_centroid":
        values = profile["classifier_features"]
        distances = {}
        for gesture in GESTURES:
            centroid = profile["centroids"][gesture]
            distance = 0.0
            for index, name in enumerate(values):
                scale = max(float(profile["scales"][name]), 1e-9)
                distance += ((features[name] - float(centroid[index])) / scale) ** 2
            distances[gesture] = distance
        ordered = sorted(distances.items(), key=lambda item: item[1])
        best_gesture, best_distance = ordered[0]
        second_distance = ordered[1][1]
        margin = float(profile.get("distance_margin", 1.0))
        if best_distance > float(profile.get("max_distance", 1e9)) or (second_distance - best_distance) < margin:
            return "unknown", 0, {gesture: 0 for gesture in GESTURES}, features
        confidence = max(0, min(255, round(255.0 * (second_distance - best_distance) / max(second_distance, 1e-9))))
        return best_gesture, confidence, {gesture: round(255.0 / (1.0 + distances[gesture])) for gesture in GESTURES}, features
    scores = {gesture: score(features, profile["rules"][gesture]) for gesture in GESTURES}
    ordered = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    best_gesture, best_score = ordered[0]
    second_score = ordered[1][1]
    threshold = profile["rules"][best_gesture]["threshold"]
    if best_score < threshold or best_score - second_score < profile["minimum_margin"]:
        return "unknown", best_score, scores, features
    return best_gesture, best_score, scores, features
