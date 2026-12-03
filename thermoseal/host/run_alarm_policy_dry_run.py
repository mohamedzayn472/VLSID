"""Build and run the proposed-alarm-policy dry run, and record the PC verdict
for the TSW1 freshness fixtures, in one evidence directory.

Evidence label: host/synthetic. Nothing here is a board measurement.

Outputs (in --output):
  alarm_policy_samples.csv      one header + one row per observation (strict CSV)
  alarm_policy_key_events.csv   distilled rows an integrator must check
  tsw1_fixture_verdicts.csv     fresh vs duplicate verdict per fixture
  alarm_policy_summary.json     pass/fail, build identity, counts, limitations
  build_log.txt                 exact compile/run commands and their output

Every CSV is validated by csv.DictReader before this script exits, and a
validation failure fails the run.

The detector result and the PC authentication verdict are recorded in separate
files on purpose: a detected fault never implies an authentication failure, and
a verifier verdict never implies anything about the detector.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FIRMWARE = ROOT / "firmware"
FIXTURES = ROOT / "evidence" / "synthetic" / "preflight-20261130"

sys.path.insert(0, str(HERE))
from verifier import verify  # noqa: E402

SAMPLES_HEADER = [
    "case", "timestamp_ms", "event", "fault_flags", "severity",
    "temperature_mC", "rate_mC_per_s", "reference_present", "sample_received",
    "timestamp_valid", "latched", "expected", "verdict",
]
KEY_HEADER = [
    "scenario", "timestamp_ms", "event", "observed_flags_hex", "severity",
    "temperature_mC", "rate_mC_per_s", "reference_present", "sample_received",
    "timestamp_valid", "alarm_latched", "expected", "verdict",
]
TSW1_HEADER = [
    "fixture", "sha256", "first_attempt", "verifier_flags", "verifier_sequence",
    "second_attempt", "second_error",
]


def find_cc() -> str:
    import shutil
    for name in ("gcc", "clang", "cc"):
        found = shutil.which(name)
        if found:
            return found
    raise RuntimeError("no host C compiler (gcc/clang/cc) on PATH")


def compile_and_run(cc: str, out_dir: Path, log: list[str]) -> tuple[str, str, int]:
    """Return (csv_stdout, summary_text, exit_status).

    The test binary separates the streams: with --csv, stdout is pure CSV and
    the RESULT/PASS summary goes to stderr. This script never mixes them.
    """
    exe = out_dir / ("alarm-policy-check.exe" if sys.platform == "win32" else "alarm-policy-check")
    cmd = [cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
           "-I", str(FIRMWARE),
           str(FIRMWARE / "fault_detection.c"),
           str(FIRMWARE / "alarm_policy.c"),
           str(FIRMWARE / "fault_monitor.c"),
           str(HERE / "tests" / "test_alarm_policy.c"),
           "-o", str(exe)]
    log.append("Build test_alarm_policy.c with fault_detection.c, alarm_policy.c and fault_monitor.c (-std=c11 -O2 -Wall -Wextra -Werror)")
    env = os.environ.copy()
    env["PATH"] = str(Path(cc).parent) + os.pathsep + env["PATH"]
    build = subprocess.run(cmd, capture_output=True, text=True, env=env)
    log.append(build.stdout)
    log.append(build.stderr)
    if build.returncode != 0:
        raise RuntimeError(f"build failed with exit {build.returncode}: {build.stderr}")

    log.append("Run alarm-policy-check --csv")
    run = subprocess.run([str(exe), "--csv"], capture_output=True, text=True, env=env)
    log.append("--- stderr (summary) ---")
    log.append(run.stderr)
    log.append("--- stdout (CSV) ---")
    log.append(run.stdout)
    (out_dir / "alarm_policy_samples.csv").write_text(run.stdout, encoding="utf-8")

    for leftover in (exe, exe.with_suffix(".pdb")):
        try:
            leftover.unlink()
        except OSError:
            pass
    return run.stdout, run.stderr, run.returncode


def read_samples(csv_text: str) -> list[dict]:
    """Parse the observation table strictly. Any trailer line makes this fail."""
    reader = csv.DictReader(io.StringIO(csv_text))
    if reader.fieldnames != SAMPLES_HEADER:
        raise AssertionError(f"unexpected samples header: {reader.fieldnames}")
    rows = list(reader)
    for row in rows:
        if None in row or any(v is None for v in row.values()):
            raise AssertionError(f"ragged row: {row}")
    return rows


def tsw1_verdicts(log: list[str]) -> list[dict]:
    """Verify the fixture set twice: fresh session must accept, replay must not.

    The freshness database is deliberately transient: it is per-run verifier
    state, not evidence, and must never be committed."""
    with tempfile.TemporaryDirectory(prefix="thermoseal-freshness-") as tmp:
        return _tsw1_verdicts(log, Path(tmp) / "freshness.sqlite")


def _tsw1_verdicts(log: list[str], db: Path) -> list[dict]:
    rows: list[dict] = []
    for name in ("normal", "jitter", "different_unit", "recovery", "unenrolled"):
        path = FIXTURES / (name + ".bin")
        session = db
        if name == "unenrolled":
            path = ROOT / "evidence/synthetic_fault_detection/unenrolled.bin"
            session = db.with_name("first-boot.sqlite")
        frame = path.read_bytes()
        record = {"fixture": name, "sha256": hashlib.sha256(frame).hexdigest(),
                  "verifier_flags": "", "verifier_sequence": "", "second_error": ""}
        try:
            report = verify(frame, bytes(range(32)), 1, session, synthetic=True)
            if name == "unenrolled" and "unenrolled" not in report["flags"]:
                raise AssertionError("expected first-boot unenrolled flag")
            record.update(first_attempt="ACCEPT",
                          verifier_flags="|".join(report["flags"]),
                          verifier_sequence=report["sequence"])
            log.append(f"TSW1 {name}: first attempt ACCEPT "
                       f"(sequence={report['sequence']}, flags={'|'.join(report['flags'])})")
        except ValueError as exc:
            if name == "unenrolled" and "unenrolled" not in report["flags"]:
                raise AssertionError("expected first-boot unenrolled flag")
            record.update(first_attempt="REJECT", second_error="")
            log.append(f"TSW1 {name}: first attempt REJECT ({exc})")
        try:
            verify(frame, bytes(range(32)), 1, session, synthetic=True)
            record["second_attempt"] = "ACCEPT"
            log.append(f"TSW1 {name}: duplicate replay ACCEPT (UNEXPECTED)")
        except ValueError as exc:
            record["second_attempt"] = "REJECT"
            record["second_error"] = str(exc)
            log.append(f"TSW1 {name}: duplicate replay REJECT ({exc})")
        rows.append(record)
    return rows


KEY_EVENTS = {
    "timeout_first", "timeout_second", "rearmed", "steady_latched",
    "two_timeouts", "latch_held", "released", "operator_clear", "range_high",
    "rate_warning_while_latched", "rate_warning_while_clear", "summary",
    "stuck_threshold", "stuck_persists", "in_range_clean", "in_range",
    "denied_clear", "clean_sequence", "rate_edge_3_intermittent",
    "warning_categories", "rate_status", "drift_status", "intermittent_status",
    "drift_disabled", "recovery_count",
    "sample_during_pause", "second_sample_during_pause",
    "sample_after_resume", "post_resume_timeout", "pre_timeout",
}

# Events kept only once per scenario, to keep the distilled table short.
DEDUP_EVENTS = {
    "in_range", "in_range_clean", "recovery_count", "clean_sequence",
    "rate_warning_while_clear", "rate_warning_while_latched", "drift_disabled",
    "warning_categories", "summary", "released", "operator_clear",
    "two_timeouts", "sample_during_pause", "second_sample_during_pause",
    "sample_after_resume", "post_resume_timeout", "pre_timeout",
    "rate_edge_3_intermittent", "denied_clear", "rate_status",
    "drift_status", "intermittent_status",
}

# Per-scenario caps for events that legitimately repeat.
MAX_PER_EVENT = {
    "clean_sample": 2,
    "clean_run": 2,
    "idle_tick": 2,
}


def key_events_csv(rows: list[dict], path: Path) -> int:
    """Distil the per-observation table to the rows an integrator must check."""
    selected: list[dict] = []
    seen_dedup: set[tuple[str, str]] = set()
    counts: dict[tuple[str, str], int] = {}
    idle_total = sum(1 for r in rows if r["event"] == "idle_tick")
    idle_seen = 0

    for row in rows:
        case, event = row["case"], row["event"]
        key = (case, event)

        if event == "idle_tick":
            idle_seen += 1
            if idle_seen not in (1, idle_total):
                continue
            row = dict(row, expected="planned_pause_bounds")
        elif event.startswith("recovery_ramp"):
            if row["timestamp_ms"] not in ("275", "25275", "25525"):
                continue
        elif event == "stuck_persists":
            if row["timestamp_ms"] != "47750":
                continue
        elif event in DEDUP_EVENTS:
            if key in seen_dedup:
                continue
            seen_dedup.add(key)
        elif event in MAX_PER_EVENT:
            counts[key] = counts.get(key, 0) + 1
            if counts[key] > MAX_PER_EVENT[event]:
                continue
        elif event not in KEY_EVENTS:
            continue
        selected.append(row)

    out = [KEY_HEADER]
    for row in selected:
        record = {
            "scenario": row["case"], "timestamp_ms": row["timestamp_ms"],
            "event": row["event"],
            "observed_flags_hex": f"0x{int(row['fault_flags']):02X}",
            "severity": row["severity"],
            "temperature_mC": row["temperature_mC"],
            "rate_mC_per_s": row["rate_mC_per_s"],
            "reference_present": row["reference_present"],
            "sample_received": row["sample_received"],
            "timestamp_valid": row["timestamp_valid"],
            "alarm_latched": row["latched"],
            "expected": row["expected"], "verdict": row["verdict"],
        }
        out.append([record[h] for h in KEY_HEADER])

    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(out)
    path.write_text(buf.getvalue(), encoding="utf-8")
    return len(out) - 1


def validate_csv(path: Path, expected_header: list[str], min_rows: int) -> dict:
    """Strict validation: every line must parse, header must match exactly."""
    text = path.read_text(encoding="utf-8")
    if "\r" in text:
        raise AssertionError(f"{path.name}: unexpected carriage return")
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames != expected_header:
        raise AssertionError(f"{path.name}: header {reader.fieldnames} != {expected_header}")
    rows = list(reader)
    if len(rows) < min_rows:
        raise AssertionError(f"{path.name}: only {len(rows)} rows, expected >= {min_rows}")
    for i, row in enumerate(rows, start=2):
        if None in row:
            raise AssertionError(f"{path.name}: trailing fields on line {i}: {row[None]}")
        if any(v is None or v == "" for k, v in row.items() if k != "second_error"):
            raise AssertionError(f"{path.name}: empty required field on line {i}")
    return {"file": path.name, "rows": len(rows), "header": reader.fieldnames}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True,
                        help="new directory for this evidence run")
    parser.add_argument("--force", action="store_true",
                        help="replace an existing evidence directory")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=args.force)

    log: list[str] = []
    cc = find_cc()
    log.append(f"compiler: {Path(cc).name}")
    log.append(subprocess.run([cc, "--version"], capture_output=True, text=True)
               .stdout.splitlines()[0])
    log.append(f"python: {sys.version.splitlines()[0]}")
    log.append("origin: host/synthetic (virtual clock + synthetic temperatures)")

    csv_text, summary_text, rc = compile_and_run(cc, out, log)
    summary_line = next((ln for ln in summary_text.splitlines()
                         if ln.startswith("RESULT:")), "RESULT: (missing)")
    detector_pass = rc == 0 and summary_line.startswith("RESULT: PASS")
    rows = read_samples(csv_text)
    key_rows = key_events_csv(rows, out / "alarm_policy_key_events.csv")

    verdicts = tsw1_verdicts(log)
    verifier_pass = all(v["first_attempt"] == "ACCEPT" for v in verdicts) and \
        all(v["second_attempt"] == "REJECT" for v in verdicts)

    tsw1_path = out / "tsw1_fixture_verdicts.csv"
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(TSW1_HEADER)
    for v in verdicts:
        writer.writerow([v.get(h, "") for h in TSW1_HEADER])
    tsw1_path.write_text(buf.getvalue(), encoding="utf-8")

    validations = [
        validate_csv(out / "alarm_policy_samples.csv", SAMPLES_HEADER, 600),
        validate_csv(out / "alarm_policy_key_events.csv", KEY_HEADER, 15),
        validate_csv(tsw1_path, TSW1_HEADER, 4),
    ]

    cases = sorted({r["case"] for r in rows})
    failures = sum(1 for r in rows if r["verdict"] != "PASS")
    warning_states = {}
    for r in rows:
        if r["event"] in ("rate_status", "drift_status", "intermittent_status"):
            name, _, state = r["expected"].partition("=")
            warning_states[name.lower()] = state

    summary = {
        "origin": "host/synthetic",
        "classification": "PROPOSED ALARM POLICY DRY RUN; SYNTHETIC CLOCK AND "
                          "SYNTHETIC TEMPERATURES; NOT A BOARD MEASUREMENT",
        "base_commit": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT.parent,
            capture_output=True, text=True).stdout.strip(),
        "working_tree_dirty": bool(subprocess.run(
            ["git", "status", "--porcelain"], cwd=ROOT.parent,
            capture_output=True, text=True).stdout.strip()),
        "detector_result_and_pc_verdict_recorded_separately": True,
        "alarm_policy_result": "PASS" if detector_pass else "FAIL",
        "alarm_policy_summary_line": summary_line,
        "alarm_policy_rows": len(rows),
        "alarm_policy_failures": failures,
        "alarm_policy_key_events": key_rows,
        "alarm_policy_cases": cases,
        "warning_categories": warning_states or
            {"note": "see case intermittent_warning event warning_categories"},
        "pause_arrival_test": next(
            (r["verdict"] for r in rows if r["event"] == "sample_during_pause"),
            "MISSING"),
        "timeout_observability_limitation":
            "TSW1 v1 carries no fault status. The PC can see stalled sequence "
            "numbers but cannot independently distinguish a detector timeout "
            "from any other cause of missing messages. An out-of-band "
            "diagnostic channel remains an unresolved decision.",
        "board_or_thermistor_used": False,
        "csv_validation": validations,
        "tsw1_verifier_result": "PASS" if verifier_pass else "FAIL",
        "tsw1_fixtures": verdicts,
        "compiler": log[1],
        "limitations": [
            "Synthetic temperatures and a synthetic monotonic clock; no ADC, AFE or thermistor.",
            "Policy is PROPOSED and not approved; not wired into capture.c or gateway.c.",
            "TSW1 v1 is unchanged; the verifier is the existing host/verifier.py.",
            "The PC can observe stalled sequence numbers but cannot independently "
            "distinguish a detector timeout from other causes of missing messages.",
            "Board behaviour, timing and analog accuracy remain unverified.",
        ],
    }
    (out / "alarm_policy_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    (out / "build_log.txt").write_text("\n".join(log) + "\n", encoding="utf-8")

    print(json.dumps({"alarm_policy_result": summary["alarm_policy_result"],
                      "tsw1_verifier_result": summary["tsw1_verifier_result"],
                      "rows": len(rows), "failures": failures,
                      "csv_validation": "PASS", "output": str(out)}, indent=2))
    return 0 if (detector_pass and verifier_pass) else 1


if __name__ == "__main__":
    raise SystemExit(main())
