"""Generate clearly labeled synthetic rehearsal artifacts for the ThermoSeal authentication handoff."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HOST_DIR = Path(__file__).resolve().parent
THERMOSEAL_ROOT = HOST_DIR.parent
WORKSPACE_ROOT = THERMOSEAL_ROOT.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))
if str(HOST_DIR) not in sys.path:
    sys.path.insert(0, str(HOST_DIR))

from capture_time import FIXTURE_START, sample_time
import enroll_profile  # noqa: E402
from verification.protocol import PUBLIC_FIXTURE_KEY  # noqa: E402
from verification.simulator import TSW1Simulator  # noqa: E402
from verification.tests.test_auth_handoff import (  # noqa: E402
    SYNTHETIC_TEST_KEY,
    SYNTHETIC_TEST_KEY_HEX,
    _compile_handoff_capture,
    _run_handoff_capture,
)


def generate_rehearsal_artifacts(output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "TEST_DATA_README.txt").write_text(
        "SYNTHETIC TEST DATA ONLY — DO NOT TREAT AS REAL NTC MEASUREMENTS OR PRODUCTION KEYS.\n"
        "All fixtures, CSV rows, keys, and profiles in this directory are synthetic laptop rehearsal artifacts.\n",
        encoding="utf-8",
    )
    key_path = output_dir / "synthetic_test_bench_key.bin"
    key_path.write_bytes(SYNTHETIC_TEST_KEY)

    with tempfile.TemporaryDirectory(prefix="ts-rehearse-") as td:
        exe = _compile_handoff_capture(Path(td))

        # Test 1 & 2 fixtures: Fresh signed frame (Secure capture with enrollment=NULL -> TS_UNENROLLED)
        fresh_pairs = TSW1Simulator.synthesize_drive_adc_pairs(10000.0, 400.0, 4.0, seed=8200)
        fresh_frame = _run_handoff_capture(
            exe, fresh_pairs, device=1, boot=1, challenge=101,
            key_hex=SYNTHETIC_TEST_KEY_HEX, ts_enr=None, uart_framed=False,
        )
        fresh_uart = _run_handoff_capture(
            exe, fresh_pairs, device=1, boot=1, challenge=101,
            key_hex=SYNTHETIC_TEST_KEY_HEX, ts_enr=None, uart_framed=True,
        )
        (output_dir / "synthetic_fresh_unenrolled.bin").write_bytes(fresh_frame)
        (output_dir / "synthetic_fresh_unenrolled_uart.bin").write_bytes(fresh_uart)

        with TSW1Simulator(key=PUBLIC_FIXTURE_KEY) as sim:
            ts_syn_frame = sim.build_signed_frame(
                device=1, boot=1, seq=1, challenge=101,
                pairs=fresh_pairs, synthetic=True, enrollment=None,
            )
            (output_dir / "synthetic_ts_flagged_unenrolled.bin").write_bytes(ts_syn_frame)

        # Test 3: Synthetic capture CSV (2 synthetic sensors for identity.py + matching/mismatching windows)
        windows_spec = [
            ("SYN-NTC-01-E1", "syn-enroll-S1", "enroll", "SYN-NTC-01", "room_synthetic", 9860.0, 345.0, 3.3, 9100),
            ("SYN-NTC-01-E2", "syn-enroll-S1", "enroll", "SYN-NTC-01", "room_synthetic", 9860.0, 345.0, 3.3, 9101),
            ("SYN-NTC-01-E3", "syn-enroll-S2", "enroll", "SYN-NTC-01", "room_synthetic", 9860.0, 345.0, 3.3, 9110),
            ("SYN-NTC-01-E4", "syn-enroll-S2", "enroll", "SYN-NTC-01", "room_synthetic", 9860.0, 345.0, 3.3, 9111),
            ("SYN-NTC-02-E1", "syn-enroll-S1", "enroll", "SYN-NTC-02", "room_synthetic", 10150.0, 385.0, 4.6, 9200),
            ("SYN-NTC-02-E2", "syn-enroll-S2", "enroll", "SYN-NTC-02", "room_synthetic", 10150.0, 385.0, 4.6, 9210),
            ("SYN-TEST-MATCH", "syn-test-S3", "test", "SYN-NTC-01", "room_synthetic", 9860.0, 345.0, 3.3, 9300),
            ("SYN-TEST-MISMATCH", "syn-test-S3", "test", "SYN-NTC-02", "room_synthetic", 10150.0, 385.0, 4.6, 9310),
        ]

        cap_csv = output_dir / "synthetic_capture_windows.csv"
        with cap_csv.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow([
                "origin", "run_id", "session", "split", "sensor_id",
                "condition", "timestamp_utc", "sample_index", "interval_us", "drive_code", "adc_code",
            ])
            for run_id, sess, split, sensor, cond, base, gain, tau, seed in windows_spec:
                pairs = TSW1Simulator.synthesize_drive_adc_pairs(base, gain, tau, seed=seed, jitter=0.5)
                for idx, (drv, adc) in enumerate(pairs):
                    writer.writerow([
                        "synthetic", run_id, sess, split, sensor, cond,
                        sample_time(FIXTURE_START, idx, 500000), idx, 500000, drv, adc,
                    ])

        # Write standalone matching and mismatching window CSVs
        for run_id, fname, base, gain, tau, seed, boot, chal, out_bin in [
            ("SYN-TEST-MATCH", "synthetic_matching_window.csv", 9860.0, 345.0, 3.3, 9300, 2, 201, "synthetic_matching_window.bin"),
            ("SYN-TEST-MISMATCH", "synthetic_mismatch_window.csv", 10150.0, 385.0, 4.6, 9310, 3, 202, "synthetic_mismatch_window.bin"),
        ]:
            pairs = TSW1Simulator.synthesize_drive_adc_pairs(base, gain, tau, seed=seed, jitter=0.5)
            w_csv = output_dir / fname
            with w_csv.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow([
                    "origin", "run_id", "session", "split", "sensor_id",
                    "condition", "timestamp_utc", "sample_index", "interval_us", "drive_code", "adc_code",
                ])
                for idx, (drv, adc) in enumerate(pairs):
                    writer.writerow([
                        "synthetic", run_id, "syn-test-S3", "test",
                        "SYN-NTC-01" if run_id == "SYN-TEST-MATCH" else "SYN-NTC-02",
                        "room_synthetic", sample_time(FIXTURE_START, idx, 500000), idx, 500000, drv, adc,
                    ])

        # Extract features and build validated synthetic_enrollment_profile.json
        feat_csv = output_dir / "synthetic_identity_features.csv"
        profile_json = output_dir / "synthetic_enrollment_profile.json"
        subprocess.run([
            sys.executable, "-B", str(HOST_DIR / "enroll_profile.py"),
            "build-profile", str(cap_csv), "--raw",
            "--sensor", "SYN-NTC-01",
            "--spread-floors", "15.0", "25.0", "0.35",
            "--distance-limit", "3.5",
            "--allowance", "0.5",
            "--alarm-limit", "3.0",
            "--out-identity-csv", str(feat_csv),
            "--out-json", str(profile_json),
        ], check=True)

        profile = json.loads(profile_json.read_text(encoding="utf-8"))
        match_pairs = TSW1Simulator.synthesize_drive_adc_pairs(9860.0, 345.0, 3.3, seed=9300, jitter=0.5)
        mismatch_pairs = TSW1Simulator.synthesize_drive_adc_pairs(10150.0, 385.0, 4.6, seed=9310, jitter=0.5)
        (output_dir / "synthetic_matching_window.bin").write_bytes(
            _run_handoff_capture(
                exe, match_pairs, device=1, boot=2, challenge=201,
                key_hex=SYNTHETIC_TEST_KEY_HEX, ts_enr=profile["ts_enrollment"], uart_framed=False,
            )
        )
        (output_dir / "synthetic_mismatch_window.bin").write_bytes(
            _run_handoff_capture(
                exe, mismatch_pairs, device=1, boot=3, challenge=202,
                key_hex=SYNTHETIC_TEST_KEY_HEX, ts_enr=profile["ts_enrollment"], uart_framed=False,
            )
        )

    files = sorted(p for p in output_dir.iterdir() if p.name != "manifest.json" and p.is_file())
    manifest = {
        "test_data": True,
        "origin": "synthetic",
        "note": "SYNTHETIC TEST DATA ONLY for laptop authentication and enrollment handoff rehearsal.",
        "sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=THERMOSEAL_ROOT / "evidence" / "synthetic" / "handoff-rehearsal",
    )
    args = parser.parse_args()
    generate_rehearsal_artifacts(args.output)
    print(f"Generated synthetic rehearsal artifacts in {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
