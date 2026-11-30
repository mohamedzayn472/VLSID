"""Offline evaluation of session-separated enrollment and held-out feature records."""
import argparse
import csv
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

FEATURES = ("baseline_ohm", "gain_ohm_per_mw", "tau_s")


def eer(genuine, impostor):
    # Invalid windows stay rejected at every finite threshold.
    events = defaultdict(lambda: [0, 0])
    for side, scores in enumerate((genuine, impostor)):
        for score in scores:
            if math.isfinite(score):
                events[score][side] += 1
    accepted_genuine = accepted_impostor = 0
    last_far, last_frr = 0.0, 1.0
    for score in sorted(events):
        g, i = events[score]
        accepted_genuine += g
        accepted_impostor += i
        far = accepted_impostor / len(impostor)
        frr = 1 - accepted_genuine / len(genuine)
        if far >= frr:
            fraction = (last_frr - last_far) / (far - frr + last_frr - last_far)
            return last_far + fraction * (far - last_far)
        last_far, last_frr = far, frr
    return None


def evaluate(rows, threshold, floors):
    if not math.isfinite(threshold) or threshold <= 0 or len(floors) != 3 or any(
            not math.isfinite(x) or x <= 0 for x in floors):
        raise ValueError("positive finite threshold and three positive spread floors required")
    groups, queries, splits, seen, origins = defaultdict(list), [], {}, set(), set()
    for row in rows:
        sensor, session, run = (row[k].strip() for k in ("sensor", "session", "run_id"))
        split, origin, condition, quality = (row[k].strip() for k in ("split", "origin", "condition", "quality"))
        if (not all([sensor, session, run, condition]) or run in seen or origin not in {"board", "synthetic"}
                or quality not in {"valid", "invalid"} or split not in {"enroll", "test"}):
            raise ValueError("invalid or duplicate record")
        seen.add(run)
        origins.add(origin)
        if splits.setdefault(session, split) != split:
            raise ValueError("one acquisition session appears on both sides of the split")
        if quality == "valid":
            f = tuple(float(row[k]) for k in FEATURES)
            if any(not math.isfinite(v) or v <= 0 for v in f):
                raise ValueError("invalid feature value")
        else:
            f = None
        if split == "enroll":
            if f is not None:
                groups[sensor].append(f)
        else:
            queries.append((sensor, condition, f))
    if len(origins) != 1 or len(groups) < 2 or not queries:
        raise ValueError("use one origin, at least two enrolled sensors and at least one held-out run")
    templates = {}
    for sensor, observations in groups.items():
        if len(observations) < 2:
            raise ValueError("each sensor needs at least two valid enrollment windows")
        columns = list(zip(*observations))
        templates[sensor] = (list(map(statistics.mean, columns)),
                             [max(statistics.stdev(col), floor) for col, floor in zip(columns, floors)])
    by_condition = defaultdict(lambda: dict(genuine=0, impostor=0, false_accept=0, false_reject=0,
                                             invalid_windows=0))
    scores = defaultdict(lambda: ([], []))
    for sensor, condition, f in queries:
        if sensor not in templates:
            raise ValueError("held-out sensor has no usable enrollment")
        counts = by_condition[condition]
        counts["invalid_windows"] += int(f is None)
        for claimed, (center, spread) in templates.items():
            distance = math.inf if f is None else math.sqrt(sum(
                ((v-m)/s)**2 for v, m, s in zip(f, center, spread)))
            accepted = distance <= threshold
            genuine = claimed == sensor
            scores[condition][0 if genuine else 1].append(distance)
            counts["genuine" if genuine else "impostor"] += 1
            counts["false_accept"] += int(accepted and not genuine)
            counts["false_reject"] += int(not accepted and genuine)
    for condition, counts in by_condition.items():
        counts["far"] = counts["false_accept"] / counts["impostor"]
        counts["frr"] = counts["false_reject"] / counts["genuine"]
        counts["eer_interpolated"] = eer(*scores[condition])
    return dict(origin=origins.pop(), threshold=threshold, spread_floors=floors, templates=templates,
                held_out_windows=len(queries), conditions=dict(by_condition))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--threshold", type=float, required=True)
    parser.add_argument("--spread-floors", type=float, nargs=3, required=True)
    args = parser.parse_args()
    try:
        with args.csv.open(newline="", encoding="utf-8-sig") as f:
            result = evaluate(csv.DictReader(f), args.threshold, args.spread_floors)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, KeyError, ValueError) as e:
        parser.exit(1, f"Unable to evaluate: {e}\n")
