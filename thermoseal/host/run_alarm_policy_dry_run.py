"""Build and run the proposed-alarm-policy dry run, and record the PC verdict
for the TSW1 freshness fixtures, in one evidence directory.

Evidence label: host/synthetic. Nothing here is a board measurement.

Outputs (in --output):
  alarm_policy_key_events.csv   distilled rows an integrator must check
  alarm_policy_summary.json  pass/fail, build identity, counts, limitations
  tsw1_fixture_verdicts.csv  fresh vs duplicate verdict per fixture
  build_log.txt              exact compile/run commands and their output

The detector result and the PC authentication verdict are recorded in separate
files on purpose: a detected fault never implies an authentication failure, and
a verifier verdict never implies anything about the detector.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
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


def find_cc() -> str:
    for name in ("gcc", "clang", "cc"):
        found = shutil.which(name)
        if found:
            return found
    raise RuntimeError("no host C compiler (gcc/clang/cc) on PATH")


def compile_and_run(cc: str, out_dir: Path, log: list[str]) -> tuple[str, int]:
    exe = out_dir / ("alarm-policy-check.exe" if sys.platform == "win32" else "alarm-policy-check")
    cmd = [cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
           "-I", str(FIRMWARE),
           str(FIRMWARE / "fault_detection.c"),
           str(FIRMWARE / "alarm_policy.c"),
           str(FIRMWARE / "fault_monitor.c"),
           str(HERE / "tests" / "test_alarm_policy.c"),
           "-o", str(exe)]
    log.append("$ " + " ".join(cmd))
    build = subprocess.run(cmd, capture_output=True, text=True)
    log.append(build.stdout)
    log.append(build.stderr)
    if build.returncode != 0:
        raise RuntimeError(f"build failed with exit {build.returncode}")

    log.append(f"$ {exe} --csv")
    run = subprocess.run([str(exe), "--csv"], capture_output=True, text=True)
    log.append(run.stdout)
    log.append(run.stderr)
    (out_dir / "alarm_policy_samples.csv").write_text(run.stdout, encoding="utf-8")
    # Keep the evidence directory source-free: the executable and its debug
    # database are build artefacts, not evidence.
    for leftover in (exe, exe.with_suffix(".pdb")):
        try:
            leftover.unlink()
        except OSError:
            pass
    return run.stdout, run.returncode


def tsw1_verdicts(out_dir: Path, log: list[str]) -> list[dict]:
    """Verify the fixture set twice: fresh session must accept, replay must not.

    The freshness database is deliberately transient: it is per-run verifier
    state, not evidence, and must never be committed."""
    with tempfile.TemporaryDirectory(prefix="thermoseal-freshness-") as tmp:
        db = Path(tmp) / "freshness.sqlite"
        return _tsw1_verdicts(out_dir, log, db)


def _tsw1_verdicts(out_dir: Path, log: list[str], db: Path) -> list[dict]:
    rows: list[dict] = []
    order = ["normal", "jitter", "different_unit", "recovery"]
    for name in order:
        path = FIXTURES / (name + ".bin")
        frame = path.read_bytes()
        record = {"fixture": name, "sha256": hashlib.sha256(frame).hexdigest()}
        try:
            report = verify(frame, bytes(range(32)), 1, db, synthetic=True)
            record.update(first_attempt="ACCEPT",
                          verifier_flags="|".join(report["flags"]),
                          verifier_sequence=report["sequence"])
            log.append(f"TSW1 {name}: first attempt ACCEPT "
                       f"(sequence={report['sequence']}, flags={'|'.join(report['flags'])})")
        except ValueError as exc:
            record.update(first_attempt="REJECT", verifier_flags="", verifier_sequence="",
                          error=str(exc))
            log.append(f"TSW1 {name}: first attempt REJECT ({exc})")
        try:
            verify(frame, bytes(range(32)), 1, db, synthetic=True)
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
    "stuck_threshold", "stuck_persists",
}


def key_events_csv(stdout: str, path: Path) -> int:
    """Distil the per-observation table to the rows an integrator must check:
    every declared expectation plus the first/last planned-pause tick."""
    rows = [ln.split(",") for ln in stdout.splitlines()
            if ln and not ln.startswith(("case,", "RESULT")) and ln.count(",") >= 12]
    selected: list[list[str]] = []
    idle_seen = 0
    idle_total = sum(1 for r in rows if len(r) > 2 and r[2] == "idle_tick")
    for r in rows:
        event = r[2]
        if event == "idle_tick":
            idle_seen += 1
            if idle_seen not in (1, idle_total):
                continue
            r = r[:11] + ["planned_pause_bounds"] + r[12:]
        elif event.startswith("recovery_ramp"):
            # keep the boundary rows only: first high, last high, first in-range
            if r[1] not in ("275", "25275", "25525"):
                continue
        elif event == "stuck_persists":
            # one representative row each side of the threshold is enough
            if r[1] != "47750":
                continue
        elif event not in KEY_EVENTS:
            continue
        selected.append(r)
    header = ("scenario,timestamp_ms,event,observed_flags_hex,severity,"
              "temperature_mC,rate_mC_per_s,reference_present,sample_received,"
              "timestamp_valid,alarm_latched,expected,verdict")
    lines = [header]
    for r in selected:
        r[3] = f"0x{int(r[3]):02X}"
        lines.append(",".join(r))
    (path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(selected)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True,
                        help="new directory for this evidence run")
    parser.add_argument("--force", action="store_true",
                        help="replace an existing evidence directory")
    args = parser.parse_args()
    out = args.output.resolve()
    if args.force and out.exists():
        import shutil as _shutil
        _shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=False)

    log: list[str] = []
    cc = find_cc()
    log.append(f"compiler: {cc}")
    log.append(subprocess.run([cc, "--version"], capture_output=True, text=True)
               .stdout.splitlines()[0])
    log.append(f"python: {sys.version.splitlines()[0]}")
    log.append("origin: synthetic (virtual clock + synthetic temperatures)")

    stdout, rc = compile_and_run(cc, out, log)
    summary_line = next((ln for ln in stdout.splitlines() if ln.startswith("RESULT:")), "RESULT: (missing)")
    detector_pass = rc == 0 and summary_line.startswith("RESULT: PASS")
    key_rows = key_events_csv(stdout, out / "alarm_policy_key_events.csv")

    verdicts = tsw1_verdicts(out, log)
    verifier_pass = all(v["first_attempt"] == "ACCEPT" for v in verdicts) and \
        all(v["second_attempt"] == "REJECT" for v in verdicts)

    header = ("fixture,sha256,first_attempt,verifier_flags,verifier_sequence,"
              "second_attempt,second_error")
    lines = [header]
    for v in verdicts:
        lines.append(",".join(str(v.get(k, "")) for k in (
            "fixture", "sha256", "first_attempt", "verifier_flags",
            "verifier_sequence", "second_attempt")))
        lines[-1] += "," + str(v.get("second_error", "")).replace(",", ";")
    (out / "tsw1_fixture_verdicts.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")

    rows = [ln for ln in stdout.splitlines() if ln and not ln.startswith("case,")]
    data_rows = [ln for ln in rows if ln.count(",") >= 11 and not ln.startswith("RESULT")]
    cases = sorted({ln.split(",", 1)[0] for ln in data_rows})

    summary = {
        "origin": "host/synthetic",
        "classification": "PROPOSED ALARM POLICY DRY RUN; SYNTHETIC CLOCK AND "
                          "SYNTHETIC TEMPERATURES; NOT A BOARD MEASUREMENT",
        "detector_result_and_pc_verdict_recorded_separately": True,
        "alarm_policy_result": "PASS" if detector_pass else "FAIL",
        "alarm_policy_rows": len(data_rows),
        "alarm_policy_key_events": key_rows,
        "alarm_policy_cases": cases,
        "tsw1_verifier_result": "PASS" if verifier_pass else "FAIL",
        "tsw1_fixtures": verdicts,
        "compiler": log[1],
        "limitations": [
            "Synthetic temperatures and a synthetic monotonic clock; no ADC, AFE or thermistor.",
            "Policy is PROPOSED and not approved; not wired into capture.c or gateway.c.",
            "TSW1 v1 is unchanged; the verifier is the existing host/verifier.py.",
            "Board behaviour, timing and analog accuracy remain unverified.",
        ],
    }
    (out / "alarm_policy_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    (out / "build_log.txt").write_text("\n".join(log) + "\n", encoding="utf-8")

    print(json.dumps({"alarm_policy_result": summary["alarm_policy_result"],
                      "tsw1_verifier_result": summary["tsw1_verifier_result"],
                      "rows": len(data_rows), "output": str(out)}, indent=2))
    return 0 if (detector_pass and verifier_pass) else 1


if __name__ == "__main__":
    raise SystemExit(main())
