"""Capture clock for deterministic rehearsal and raw CSV validation."""
from datetime import datetime, timedelta, timezone

FIXTURE_START = datetime(2026, 12, 3, 6, tzinfo=timezone.utc)


def sample_time(start, index, interval_us):
    if start.utcoffset() is None:
        raise ValueError("window start requires a UTC offset")
    instant = start.astimezone(timezone.utc) + timedelta(microseconds=index * interval_us)
    return instant.isoformat(timespec="microseconds").replace("+00:00", "Z")


def validate_time(row, previous, run, index, interval_us):
    value = row["timestamp_utc"].strip()
    instant = datetime.fromisoformat(value.removesuffix("Z") + "+00:00" if value.endswith("Z") else value)
    if instant.utcoffset() is None:
        raise ValueError(f"missing timestamp offset in {run}")
    if run in previous:
        last_index, last_time = previous[run]
        if index != last_index + 1 or instant - last_time != timedelta(microseconds=interval_us):
            raise ValueError(f"timestamp or sample ordering disagrees with interval in {run}")
    previous[run] = index, instant
