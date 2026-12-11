"""Convert verified capture records into identity.py's labeled feature CSV."""

import argparse
import csv
from pathlib import Path

from .database import DatabaseManager

FIELDS = (
    "sensor", "session", "run_id", "split", "origin", "condition", "quality",
    "baseline_ohm", "gain_ohm_per_mw", "tau_s",
)


def export_rows(db, labels, origin):
    rows, sessions, seen_runs = [], {}, set()
    for label in labels:
        run_id, split, condition = (label[key].strip() for key in ("run_id", "split", "condition"))
        if not run_id or run_id in seen_runs or split not in ("enroll", "test") or not condition:
            raise ValueError("Each labeled run needs a unique run ID, an enroll/test split and a condition")
        seen_runs.add(run_id)
        frames = [
            frame for frame in db.query_frames(run_id=run_id, include_synthetic=origin == "synthetic")
            if bool(frame["synthetic"]) == (origin == "synthetic")
        ]
        if not frames:
            raise ValueError(f"No authenticated {origin} frames for run {run_id}")
        for frame in frames:
            sensor, session = frame["sensor_id"], frame["session_id"]
            if origin == "board" and (run_id == "UNASSIGNED" or sensor == "UNKNOWN"):
                raise ValueError(f"Record explicit capture metadata for board run {run_id}")
            if sessions.setdefault(session, split) != split:
                raise ValueError(f"Session {session} appears in both enrollment and evaluation")
            features = tuple(frame[key] for key in ("baseline_mohm", "gain_mohm_per_mw", "tau_ms"))
            valid = bool(frame["is_valid_measurement"]) and all(value > 0 for value in features)
            window_id = f"{run_id}/{frame['device_id']}/{frame['boot_id']}/{frame['seq']}"
            values = tuple(value / 1000 for value in features) if valid else ("", "", "")
            rows.append((sensor, session, window_id, split, origin, condition,
                         "valid" if valid else "invalid", *values))
    if not rows:
        raise ValueError("The label CSV contains no runs")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--labels", type=Path, required=True, help="CSV with run_id, split and condition")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--origin", choices=("board", "synthetic"), default="board")
    args = parser.parse_args()
    try:
        if not args.db.is_file():
            raise ValueError(f"Capture database does not exist: {args.db}")
        with args.labels.open(encoding="utf-8-sig", newline="") as labels, DatabaseManager(args.db) as db:
            rows = export_rows(db, csv.DictReader(labels), args.origin)
        with args.output.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(FIELDS)
            writer.writerows(rows)
    except (OSError, KeyError, ValueError) as exc:
        parser.exit(1, f"Identity export stopped: {exc}\n")


if __name__ == "__main__":
    main()
