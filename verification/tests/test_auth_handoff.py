"""End-to-end authentication handoff & first-sensor enrollment tests."""

from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from verification.config import ProtocolConfig, SecurityConfig, THERMOSEAL_ROOT
from verification.database import DatabaseManager
from verification.protocol import PUBLIC_FIXTURE_KEY, TSW1Protocol, canonical_verify
from verification.serial_receiver import SerialFrameReceiver
from verification.simulator import TSW1Simulator
from verification.verifier import (
    AUTH_FAILURE,
    FRESHNESS_FAILURE,
    QUALITY_FAILURE,
    REPLAY_FAILURE,
    TSW1Verifier,
    VerificationContext,
)

HOST_DIR = THERMOSEAL_ROOT / "host"
if str(HOST_DIR) not in sys.path:
    sys.path.insert(0, str(HOST_DIR))

from capture_time import FIXTURE_START, sample_time
import enroll_profile  # noqa: E402
import identity  # noqa: E402


SYNTHETIC_TEST_KEY_HEX = (
    "101112131415161718191a1b1c1d1e1f"
    "202122232425262728292a2b2c2d2e2f"
)
SYNTHETIC_TEST_KEY = bytes.fromhex(SYNTHETIC_TEST_KEY_HEX)


def _compile_handoff_capture(work_dir: Path) -> Path:
    cc = shutil.which("gcc") or shutil.which("clang") or shutil.which("cc")
    if not cc:
        raise RuntimeError("a native C11 compiler (gcc or clang) must be on PATH")
    exe = work_dir / ("handoff-capture.exe" if os.name == "nt" else "handoff-capture")
    sources = [
        THERMOSEAL_ROOT / "firmware" / "window.c",
        THERMOSEAL_ROOT / "firmware" / "capture.c",
        THERMOSEAL_ROOT / "firmware" / "hmac_sha256.c",
        THERMOSEAL_ROOT / "firmware" / "gateway.c",
        THERMOSEAL_ROOT / "ra6e2_trustzone" / "non_secure" / "uart_frame.c",
        THERMOSEAL_ROOT / "host" / "handoff_capture.c",
    ]
    cmd = [cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", *map(str, sources), "-lm", "-o", str(exe)]
    env = os.environ.copy()
    env["PATH"] = str(Path(cc).parent) + os.pathsep + env.get("PATH", "")
    subprocess.run(cmd, env=env, check=True)
    return exe


def _run_handoff_capture(
    exe: Path,
    pairs: list[tuple[int, int]],
    *,
    device: int = 1,
    boot: int = 1,
    challenge: int = 101,
    interval_us: int = 500000,
    key_hex: str = SYNTHETIC_TEST_KEY_HEX,
    ts_enr: dict | None = None,
    uart_framed: bool = True,
) -> bytes:
    lines = [f"{device} {boot} {challenge} {interval_us} {len(pairs)} {1 if ts_enr else 0}", key_hex]
    if ts_enr is not None:
        lines.append(
            " ".join(
                str(x)
                for x in (
                    *ts_enr["center"],
                    *ts_enr["spread"],
                    ts_enr["distance_limit"],
                    ts_enr["allowance"],
                    ts_enr["alarm_limit"],
                )
            )
        )
    lines.extend(f"{d} {a}" for d, a in pairs)
    args = [str(exe)] + (["--uart-framed"] if uart_framed else [])
    proc = subprocess.run(
        args,
        input=("\n".join(lines) + "\n").encode("ascii"),
        capture_output=True,
        check=True,
    )
    return proc.stdout


class AuthHandoffTests(unittest.TestCase):
    """Verifies Secure capture -> TSW1 -> PC verifier and synthetic enrollment handoff."""

    def test_capture_clock_rollover_and_invalid_rows(self):
        from datetime import datetime
        from capture_time import validate_time

        start = datetime.fromisoformat("2026-12-03T06:00:59.500+00:00")
        times = [sample_time(start, i, 500000) for i in range(3)]
        self.assertEqual([v.split("T")[1] for v in times],
                         ["06:00:59.500000Z", "06:01:00.000000Z", "06:01:00.500000Z"])
        previous = {}
        for index, value in enumerate(times):
            validate_time({"timestamp_utc": value}, previous, "run", index, 500000)
        for bad in ("06:01:60Z", "06:01:00.500000Z", "06:01:02Z", "06:01:01"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_time({"timestamp_utc": "2026-12-03T" + bad}, previous, "run", 3, 500000)

    def test_secure_capture_unenrolled_handoff_and_duplicate_rejection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            exe = _compile_handoff_capture(tmp)
            pairs = TSW1Simulator.synthesize_drive_adc_pairs(10000.0, 400.0, 4.0, seed=8200)
            uart_packet = _run_handoff_capture(exe, pairs, device=1, boot=1, challenge=101, uart_framed=True)

            proto = TSW1Protocol(ProtocolConfig())
            extracted = proto.extract_frames_from_buffer(bytearray(uart_packet))
            self.assertEqual(len(extracted), 1)
            frame, kind = extracted[0]
            self.assertEqual(kind, "binary_length_prefixed")

            with DatabaseManager(tmp / "handoff.db") as db:
                fresh = tmp / "freshness.sqlite"
                verifier = TSW1Verifier(db, fresh, SecurityConfig(synthetic_mode=False), proto, rehearsal=True)

                res_ok = verifier.verify_bytes(
                    frame,
                    expected_device=1,
                    key=SYNTHETIC_TEST_KEY,
                    synthetic=False,
                    context=VerificationContext(
                        run_id="HANDOFF-TEST",
                        sensor_id="SYN-TEST-01",
                        socket_id="BENCH-S1",
                        event_type="NORMAL",
                        expected_challenge=101,
                    ),
                )
                self.assertTrue(res_ok.synthetic)
                self.assertTrue(res_ok.accepted)
                self.assertEqual(res_ok.authentication_status, "AUTHENTICATED")
                self.assertTrue(res_ok.unenrolled)
                self.assertIn("unenrolled", res_ok.flags)
                self.assertNotIn("poor_fit", res_ok.flags)
                self.assertNotIn("identity_mismatch", res_ok.flags)

                # Duplicate submission must be rejected without advancing freshness
                res_dup = verifier.verify_bytes(
                    frame,
                    expected_device=1,
                    key=SYNTHETIC_TEST_KEY,
                    synthetic=False,
                    context=VerificationContext(
                        run_id="HANDOFF-TEST",
                        sensor_id="SYN-TEST-01",
                        socket_id="BENCH-S1",
                        event_type="E2",
                        expected_outcome="REJECT",
                    ),
                )
                self.assertFalse(res_dup.accepted)
                self.assertEqual(res_dup.rejection_category, REPLAY_FAILURE)
                self.assertIn("stale boot or sequence", res_dup.rejection_reason or "")

                # Tampered byte must fail HMAC verification
                tampered = bytearray(frame)
                tampered[5] ^= 0x01
                res_bad = verifier.verify_bytes(
                    bytes(tampered),
                    expected_device=1,
                    key=SYNTHETIC_TEST_KEY,
                    synthetic=False,
                )
                self.assertFalse(res_bad.accepted)
                self.assertEqual(res_bad.rejection_category, AUTH_FAILURE)

                # Canonical verifier.py directly also accepts TS_UNENROLLED fresh and rejects duplicate
                fresh2 = tmp / "canonical_fresh.sqlite"
                report = canonical_verify(frame, SYNTHETIC_TEST_KEY, 1, fresh2, synthetic=False)
                self.assertIn("unenrolled", report["flags"])
                with self.assertRaisesRegex(ValueError, "stale boot or sequence"):
                    canonical_verify(frame, SYNTHETIC_TEST_KEY, 1, fresh2, synthetic=False)

    def test_synthetic_fixture_unenrolled_via_simulator(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            with TSW1Simulator(key=PUBLIC_FIXTURE_KEY) as sim, DatabaseManager(tmp / "sim.db") as db:
                pairs = sim.synthesize_drive_adc_pairs(10000.0, 400.0, 4.0, seed=8200)
                frame = sim.build_signed_frame(
                    device=1,
                    boot=1,
                    seq=1,
                    challenge=77,
                    pairs=pairs,
                    synthetic=True,
                    enrollment=None,
                )
                verifier = TSW1Verifier(db, tmp / "fresh.sqlite", SecurityConfig(synthetic_mode=True))
                res = verifier.verify_bytes(frame, expected_device=1, synthetic=True)
                self.assertTrue(res.accepted)
                self.assertTrue(res.unenrolled)
                self.assertIn("unenrolled", res.flags)
                self.assertIn("synthetic", res.flags)

                dup = verifier.verify_bytes(frame, expected_device=1, synthetic=True)
                self.assertFalse(dup.accepted)
                self.assertEqual(dup.rejection_category, REPLAY_FAILURE)

    def test_enrollment_profile_generation_and_match_vs_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            exe = _compile_handoff_capture(tmp)
            cap_csv = tmp / "synth_capture.csv"

            # Build synthetic raw capture CSV with 2 sensors (to exercise identity.py)
            # plus 1-sensor bench mode check.
            windows_spec = [
                ("SYN-R01", "syn-enroll-S1", "enroll", "SYN-NTC-01", "room", 9860.0, 345.0, 3.3, 9100),
                ("SYN-R02", "syn-enroll-S1", "enroll", "SYN-NTC-01", "room", 9860.0, 345.0, 3.3, 9101),
                ("SYN-R03", "syn-enroll-S2", "enroll", "SYN-NTC-01", "room", 9860.0, 345.0, 3.3, 9110),
                ("SYN-R04", "syn-enroll-S2", "enroll", "SYN-NTC-01", "room", 9860.0, 345.0, 3.3, 9111),
                ("SYN-R05", "syn-enroll-S1", "enroll", "SYN-NTC-02", "room", 10150.0, 385.0, 4.6, 9200),
                ("SYN-R06", "syn-enroll-S2", "enroll", "SYN-NTC-02", "room", 10150.0, 385.0, 4.6, 9210),
                ("SYN-T01", "syn-test-S3", "test", "SYN-NTC-01", "room", 9860.0, 345.0, 3.3, 9300),
                ("SYN-T02", "syn-test-S3", "test", "SYN-NTC-02", "room", 10150.0, 385.0, 4.6, 9310),
            ]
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

            feat_rows = enroll_profile.extract_features_from_capture_csv(cap_csv)
            self.assertEqual(len(feat_rows), len(windows_spec))

            # Unchanged production identity.py rejects 1-sensor dataset
            one_sensor_rows = [r for r in feat_rows if r["sensor"] == "SYN-NTC-01"]
            with self.assertRaisesRegex(ValueError, "at least two enrolled sensors"):
                identity.evaluate(one_sensor_rows, 3.5, (15.0, 25.0, 0.35))

            # Build profile using multi-sensor identity.py path
            profile = enroll_profile.build_profile_from_feature_rows(
                feat_rows,
                sensor_id="SYN-NTC-01",
                floors=(15.0, 25.0, 0.35),
                distance_limit=3.5,
                allowance=0.5,
                alarm_limit=3.0,
                single_sensor_bench=False,
            )
            self.assertTrue(profile["test_data"])
            self.assertEqual(profile["feature_order"], ["baseline_ohm", "gain_ohm_per_mw", "tau_s"])

            # Single-sensor bench mode yields identical ts_enrollment for SYN-NTC-01
            bench_profile = enroll_profile.build_profile_from_feature_rows(
                one_sensor_rows,
                sensor_id="SYN-NTC-01",
                floors=(15.0, 25.0, 0.35),
                distance_limit=3.5,
                allowance=0.5,
                alarm_limit=3.0,
                single_sensor_bench=True,
            )
            self.assertEqual(profile["ts_enrollment"], bench_profile["ts_enrollment"])

            # Check matching and mismatching windows via C window.c + enroll_profile
            match_res = enroll_profile.check_window_against_profile(
                profile, capture_csv=cap_csv, run_id="SYN-T01"
            )
            mismatch_res = enroll_profile.check_window_against_profile(
                profile, capture_csv=cap_csv, run_id="SYN-T02"
            )
            self.assertEqual(match_res["verdict"], "MATCH")
            self.assertEqual(mismatch_res["verdict"], "MISMATCH")

            # Verify both through Secure capture (handoff_capture) -> PC verifier
            match_pairs = TSW1Simulator.synthesize_drive_adc_pairs(9860.0, 345.0, 3.3, seed=9300, jitter=0.5)
            mismatch_pairs = TSW1Simulator.synthesize_drive_adc_pairs(10150.0, 385.0, 4.6, seed=9310, jitter=0.5)
            f_match = _run_handoff_capture(
                exe, match_pairs, device=1, boot=2, challenge=201,
                ts_enr=profile["ts_enrollment"], uart_framed=False,
            )
            f_mismatch = _run_handoff_capture(
                exe, mismatch_pairs, device=1, boot=3, challenge=202,
                ts_enr=profile["ts_enrollment"], uart_framed=False,
            )

            with DatabaseManager(tmp / "enr.db") as db:
                verifier = TSW1Verifier(db, tmp / "enr_fresh.sqlite", SecurityConfig(synthetic_mode=False), rehearsal=True)
                r_match = verifier.verify_bytes(f_match, expected_device=1, key=SYNTHETIC_TEST_KEY, synthetic=False)
                self.assertTrue(r_match.accepted)
                self.assertFalse(r_match.unenrolled)
                self.assertFalse(r_match.id_mismatch)

                r_mismatch = verifier.verify_bytes(f_mismatch, expected_device=1, key=SYNTHETIC_TEST_KEY, synthetic=False)
                self.assertFalse(r_mismatch.accepted)
                self.assertEqual(r_mismatch.authentication_status, "AUTHENTICATED")
                self.assertEqual(r_mismatch.rejection_category, QUALITY_FAILURE)
                self.assertFalse(r_mismatch.unenrolled)
                self.assertTrue(r_mismatch.id_mismatch)
                self.assertIn("identity_mismatch", r_mismatch.flags)

    def test_verdict_1_message_freshness_fresh_stale_and_replayed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            exe = _compile_handoff_capture(tmp)
            pairs = TSW1Simulator.synthesize_drive_adc_pairs(10000.0, 400.0, 4.0, seed=8200)
            fresh_b2 = _run_handoff_capture(
                exe, pairs, device=1, boot=2, challenge=201, uart_framed=False
            )
            stale_b1 = _run_handoff_capture(
                exe, pairs, device=1, boot=1, challenge=101, uart_framed=False
            )

            with DatabaseManager(tmp / "freshness_test.db") as db:
                verifier = TSW1Verifier(
                    db, tmp / "freshness_hwm.sqlite", SecurityConfig(synthetic_mode=False), rehearsal=True
                )
                r_fresh = verifier.verify_bytes(
                    fresh_b2,
                    expected_device=1,
                    key=SYNTHETIC_TEST_KEY,
                    synthetic=False,
                    context=VerificationContext(run_id="V1-FRESH", expected_challenge=201),
                )
                self.assertTrue(r_fresh.accepted)
                self.assertEqual(r_fresh.authentication_status, "AUTHENTICATED")

                r_replay = verifier.verify_bytes(
                    fresh_b2,
                    expected_device=1,
                    key=SYNTHETIC_TEST_KEY,
                    synthetic=False,
                    context=VerificationContext(
                        run_id="V1-REPLAY", event_type="E2", expected_outcome="REJECT"
                    ),
                )
                self.assertFalse(r_replay.accepted)
                self.assertEqual(r_replay.rejection_category, REPLAY_FAILURE)
                self.assertIn("stale boot or sequence", r_replay.rejection_reason or "")

                r_stale = verifier.verify_bytes(
                    stale_b1,
                    expected_device=1,
                    key=SYNTHETIC_TEST_KEY,
                    synthetic=False,
                    context=VerificationContext(
                        run_id="V1-STALE", event_type="E2", expected_outcome="REJECT"
                    ),
                )
                self.assertFalse(r_stale.accepted)
                self.assertEqual(r_stale.rejection_category, FRESHNESS_FAILURE)
                self.assertIn("stale boot or sequence", r_stale.rejection_reason or "")

    def test_verdict_2_unenrolled_status_not_accepted_as_enrolled(self) -> None:
        rehearsal = THERMOSEAL_ROOT / "evidence" / "synthetic" / "handoff-rehearsal"
        frame = (rehearsal / "synthetic_fresh_unenrolled.bin").read_bytes()
        key = (rehearsal / "synthetic_test_bench_key.bin").read_bytes()

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            report = canonical_verify(frame, key, 1, tmp / "canon.sqlite", synthetic=False)
            self.assertIn("unenrolled", report["flags"])
            self.assertNotIn("identity_mismatch", report["flags"])

            with DatabaseManager(tmp / "unenr.db") as db:
                verifier = TSW1Verifier(db, tmp / "fresh.sqlite", SecurityConfig(synthetic_mode=False), rehearsal=True)
                res = verifier.verify_bytes(
                    frame,
                    expected_device=1,
                    key=key,
                    synthetic=False,
                    context=VerificationContext(run_id="V2-UNENROLLED", expected_challenge=101),
                )
                self.assertTrue(res.accepted)
                self.assertEqual(res.authentication_status, "AUTHENTICATED")
                self.assertTrue(res.unenrolled)
                self.assertIn("unenrolled", res.flags)

    def test_verdict_3_matching_profile_clean_window_csv(self) -> None:
        rehearsal = THERMOSEAL_ROOT / "evidence" / "synthetic" / "handoff-rehearsal"
        profile = json.loads((rehearsal / "synthetic_enrollment_profile.json").read_text(encoding="utf-8"))
        match_csv = rehearsal / "synthetic_matching_window.csv"
        match_bin = (rehearsal / "synthetic_matching_window.bin").read_bytes()
        key = (rehearsal / "synthetic_test_bench_key.bin").read_bytes()

        res = enroll_profile.check_window_against_profile(
            profile, capture_csv=match_csv, run_id="SYN-TEST-MATCH"
        )
        self.assertEqual(res["verdict"], "MATCH")
        self.assertFalse(res["c_ts_analyze"]["unenrolled"])
        self.assertFalse(res["c_ts_analyze"]["id_mismatch"])

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            with DatabaseManager(tmp / "match.db") as db:
                verifier = TSW1Verifier(db, tmp / "fresh.sqlite", SecurityConfig(synthetic_mode=False), rehearsal=True)
                v_res = verifier.verify_bytes(match_bin, expected_device=1, key=key, synthetic=False)
                self.assertTrue(v_res.accepted)
                self.assertFalse(v_res.unenrolled)
                self.assertFalse(v_res.id_mismatch)

    def test_verdict_4_mismatched_profile_sensor_schema_and_invalid_csv(self) -> None:
        rehearsal = THERMOSEAL_ROOT / "evidence" / "synthetic" / "handoff-rehearsal"
        profile = json.loads((rehearsal / "synthetic_enrollment_profile.json").read_text(encoding="utf-8"))
        match_csv = rehearsal / "synthetic_matching_window.csv"
        mismatch_csv = rehearsal / "synthetic_mismatch_window.csv"
        mismatch_bin = (rehearsal / "synthetic_mismatch_window.bin").read_bytes()
        key = (rehearsal / "synthetic_test_bench_key.bin").read_bytes()

        # 4a. Distinct sensor / profile mismatch
        res = enroll_profile.check_window_against_profile(
            profile, capture_csv=mismatch_csv, run_id="SYN-TEST-MISMATCH"
        )
        self.assertEqual(res["verdict"], "MISMATCH")
        self.assertTrue(res["c_ts_analyze"]["id_mismatch"])

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            with DatabaseManager(tmp / "mismatch.db") as db:
                verifier = TSW1Verifier(db, tmp / "fresh.sqlite", SecurityConfig(synthetic_mode=False), rehearsal=True)
                v_res = verifier.verify_bytes(mismatch_bin, expected_device=1, key=key, synthetic=False)
                self.assertFalse(v_res.accepted)
                self.assertEqual(v_res.authentication_status, "AUTHENTICATED")
                self.assertEqual(v_res.rejection_category, QUALITY_FAILURE)
                self.assertTrue(v_res.id_mismatch)

            # 4b. Reordered feature_order, wrong units, and bad profile_version must fail validation
            bad_order = dict(profile, feature_order=["tau_s", "baseline_ohm", "gain_ohm_per_mw"])
            with self.assertRaisesRegex(ValueError, "feature_order mismatch"):
                enroll_profile.check_window_against_profile(
                    bad_order, capture_csv=match_csv, run_id="SYN-TEST-MATCH"
                )
            bad_units = dict(profile, units=["mohm", "mohm_per_mw", "ms"])
            with self.assertRaisesRegex(ValueError, "units mismatch"):
                enroll_profile.check_window_against_profile(
                    bad_units, capture_csv=match_csv, run_id="SYN-TEST-MATCH"
                )
            bad_ver = dict(profile, profile_version=99)
            with self.assertRaisesRegex(ValueError, "unsupported profile_version"):
                enroll_profile.check_window_against_profile(
                    bad_ver, capture_csv=match_csv, run_id="SYN-TEST-MATCH"
                )

            # 4c. Dropout window returns INVALID instead of crashing
            dropout_csv = tmp / "dropout.csv"
            pairs = TSW1Simulator.synthesize_drive_adc_pairs(
                9860.0, 345.0, 3.3, seed=9300, dropout_index=10
            )
            with dropout_csv.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow([
                    "origin", "run_id", "session", "split", "sensor_id",
                    "condition", "timestamp_utc", "sample_index", "interval_us", "drive_code", "adc_code",
                ])
                for idx, (drv, adc) in enumerate(pairs):
                    writer.writerow([
                        "synthetic", "SYN-DROP", "syn-test-S3", "test", "SYN-NTC-01",
                        "room_synthetic", sample_time(FIXTURE_START, idx, 500000), idx, 500000, drv, adc,
                    ])
            drop_res = enroll_profile.check_window_against_profile(
                profile, capture_csv=dropout_csv, run_id="SYN-DROP"
            )
            self.assertEqual(drop_res["verdict"], "INVALID")
            self.assertTrue(drop_res["c_ts_analyze"]["dropout"])

            # 4d. Out-of-range 12-bit code in CSV raises ValueError
            bad_csv = tmp / "bad_range.csv"
            with dropout_csv.open(newline="", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            rows[0]["adc_code"] = "5000"
            with bad_csv.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaisesRegex(ValueError, "out of range"):
                enroll_profile.extract_features_from_capture_csv(bad_csv)


if __name__ == "__main__":
    unittest.main()
