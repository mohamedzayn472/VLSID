"""Automated verification suite for ThermoSeal TSW1 verifier, transport, E1/E2 trials, and Pilot Gate."""

from __future__ import annotations

import subprocess
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from verification.config import (
    ProtocolConfig,
    SecurityConfig,
    SerialConfig,
    THERMOSEAL_ROOT,
    WORKSPACE_ROOT,
    get_default_user_cache_dir,
)
from verification.database import DatabaseManager
from verification.export_identity import export_rows
from verification.pilot_variance import PilotVarianceAnalyzer
from verification.protocol import PUBLIC_FIXTURE_KEY, TSW1Protocol, TransportError
from verification.serial_receiver import SerialFrameReceiver
from verification.simulator import DEFAULT_PILOT_SENSORS, TSW1Simulator
from verification.unattended_trials import TrialConfig, UnattendedTrialRunner
from verification.verifier import (
    AUTH_FAILURE,
    CHALLENGE_FAILURE,
    QUALITY_FAILURE,
    REPLAY_FAILURE,
    SECURITY_CONFIG_FAILURE,
    TSW1Verifier,
    VerificationContext,
)


NORMAL_BIN = THERMOSEAL_ROOT / "evidence" / "synthetic" / "preflight-20261130" / "normal.bin"


class VerificationSuiteTests(unittest.TestCase):
    """Covers canonical TSW1 verification, framing, E1/E2 attacks, Pilot Gate, and CLI entry."""

    def test_identity_and_challenge_are_bound_before_freshness(self) -> None:
        raw = NORMAL_BIN.read_bytes()
        with tempfile.TemporaryDirectory() as td, DatabaseManager(Path(td) / "trials.db") as db:
            fresh = Path(td) / "fresh.sqlite"
            verifier = TSW1Verifier(db, fresh)
            self.assertEqual(verifier.verify_bytes(raw).rejection_category, SECURITY_CONFIG_FAILURE)
            self.assertFalse(verifier.verify_bytes(raw, expected_device=2).accepted)
            self.assertEqual(
                verifier.verify_bytes(bytes(1) + raw[1:], expected_device=1).rejection_category,
                AUTH_FAILURE,
            )
            wrong_challenge = VerificationContext(expected_challenge=42)
            result = verifier.verify_bytes(raw, expected_device=1, context=wrong_challenge)
            self.assertEqual(result.rejection_category, CHALLENGE_FAILURE)
            self.assertFalse(fresh.exists())
            self.assertTrue(verifier.verify_bytes(raw, expected_device=1).accepted)

    def test_identity_rejected_rows_are_excluded_on_ingest_and_migration(self) -> None:
        raw = NORMAL_BIN.with_name("different_unit.bin").read_bytes()
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "trials.db"
            with DatabaseManager(path) as db:
                verifier = TSW1Verifier(db, Path(td) / "fresh.sqlite")
                result = verifier.verify_bytes(raw, expected_device=1)
                self.assertEqual(result.rejection_category, QUALITY_FAILURE)
                self.assertTrue(result.crypto_verified and result.capture_alarm)
                self.assertFalse(db.query_frames(valid_only=True))
            with closing(sqlite3.connect(path)) as conn, conn:
                conn.execute("UPDATE frames SET is_valid_measurement = 1")
                conn.execute("UPDATE schema_meta SET value = '2' WHERE key = 'schema_version'")
            with DatabaseManager(path) as db:
                self.assertFalse(db.query_frames(valid_only=True))
                self.assertEqual(len(db.query_frames()), 1)

    def test_schema_failure_rolls_back_legacy_rename_and_ddl(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "trials.db"
            with closing(sqlite3.connect(path)) as conn, conn:
                conn.execute("CREATE TABLE frames (sequence_number INTEGER)")
                conn.execute("INSERT INTO frames VALUES (17)")
            original = DatabaseManager._table_columns

            def fail_after_ddl(db, table):
                if table == "trial_runs":
                    raise sqlite3.OperationalError("simulated migration failure")
                return original(db, table)

            with patch.object(DatabaseManager, "_table_columns", fail_after_ddl):
                with self.assertRaisesRegex(sqlite3.OperationalError, "simulated migration failure"):
                    DatabaseManager(path)
            with closing(sqlite3.connect(path)) as conn, conn:
                self.assertEqual(conn.execute("SELECT * FROM frames").fetchall(), [(17,)])
                self.assertEqual(
                    conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall(),
                    [("frames",)],
                )

    def test_receiver_preserves_valid_frame_before_malformed_line(self) -> None:
        with tempfile.TemporaryDirectory() as td, DatabaseManager(Path(td) / "trials.db") as db:
            verifier = TSW1Verifier(db, Path(td) / "fresh.sqlite")
            receiver = SerialFrameReceiver(verifier)
            raw = NORMAL_BIN.read_bytes()
            chunk = verifier.protocol.encode_hex_line(raw).encode() + b"{invalid}\n"
            results = receiver.process_bytes_chunk(bytearray(), chunk, expected_device=1)
            self.assertEqual([r.accepted for r in results], [True, False])

    def test_identity_export_keeps_origin_and_scales_features(self) -> None:
        with tempfile.TemporaryDirectory() as td, DatabaseManager(Path(td) / "trials.db") as db:
            verifier = TSW1Verifier(db, Path(td) / "fresh.sqlite")
            context = VerificationContext(run_id="bench-window", sensor_id="N01", session_id="enroll-1")
            result = verifier.verify_bytes(NORMAL_BIN.read_bytes(), expected_device=1, context=context)
            self.assertTrue(result.accepted)
            label = {"run_id": "bench-window", "split": "enroll", "condition": "room"}
            with self.assertRaisesRegex(ValueError, "No authenticated board"):
                export_rows(db, [label], "board")
            row, = export_rows(db, [label], "synthetic")
            self.assertEqual(row[:7], ("N01", "enroll-1", "bench-window/1/1/1",
                                      "enroll", "synthetic", "room", "valid"))
            self.assertEqual(row[7:], (10000.291, 401.487, 4.0))

    def test_large_uart_file_preserves_all_records(self) -> None:
        with tempfile.TemporaryDirectory() as td, DatabaseManager(Path(td) / "large.db") as db:
            receiver = SerialFrameReceiver(TSW1Verifier(db, Path(td) / "fresh.sqlite"))
            frame = NORMAL_BIN.read_bytes()
            packet = receiver.protocol.encode_length_prefixed(frame)
            count = receiver.serial_config.max_buffer_bytes // len(packet) + 1
            capture = Path(td) / "run.uart"
            capture.write_bytes(packet * count)
            with patch.object(receiver, "process_frame_bytes") as process:
                receiver.receive_from_file(capture)
                self.assertEqual([call.args[0] for call in process.call_args_list], [frame] * count)

    def test_serial_read_failure_exhausts_retries_and_idle_returns_final_state(self) -> None:
        with tempfile.TemporaryDirectory() as td, DatabaseManager(Path(td) / "serial.db") as db:
            config = SerialConfig(max_reconnect_attempts=2, reconnect_delay_seconds=0)
            receiver = SerialFrameReceiver(TSW1Verifier(db, Path(td) / "fresh.sqlite"), config)
            reads = iter([OSError("read failed")] * 3 + [b""])

            class Port:
                def read(self, count):
                    data = next(reads)
                    if isinstance(data, OSError):
                        raise data
                    return data

                def close(self):
                    pass

            def run():
                return receiver.receive_from_serial(
                    "TEST", serial_factory=lambda *args, **kwargs: Port(), max_idle_reads=1
                )

            self.assertEqual(run()["reconnect_count"], 2)
            self.assertEqual(run(), receiver.get_stats())

    def test_board_serial_keeps_packet_boundaries_on_a_corrupt_record(self) -> None:
        good = NORMAL_BIN.read_bytes()
        bad = bytes(1) + good[1:]
        with tempfile.TemporaryDirectory() as td, DatabaseManager(Path(td) / "trials.db") as db:
            verifier = TSW1Verifier(db, Path(td) / "fresh.sqlite", SecurityConfig(synthetic_mode=False))
            receiver = SerialFrameReceiver(verifier)
            records = bytearray(verifier.protocol.encode_length_prefixed(bad))
            records.extend(verifier.protocol.encode_length_prefixed(good))

            class FakeSerial:
                in_waiting = 23

                def read(self, count):
                    result = bytes(records[:count])
                    del records[:count]
                    return result

                def close(self):
                    pass

            with patch.object(verifier, "verify_bytes", wraps=verifier.verify_bytes) as verify:
                receiver.receive_from_serial(
                    "TEST", expected_device=1, serial_factory=lambda *_args, **_kw: FakeSerial(),
                    max_idle_reads=1,
                )
            self.assertEqual([call.args[0] for call in verify.call_args_list], [bad, good])

    def test_canonical_normal_bin_verify_replay_and_fixture_key_guard(self) -> None:
        raw = NORMAL_BIN.read_bytes()
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            with DatabaseManager(tmp / "trials.db") as db:
                fresh = tmp / "freshness.sqlite"
                proto = TSW1Protocol(ProtocolConfig())

                verifier = TSW1Verifier(db, fresh, SecurityConfig(synthetic_mode=True), proto)
                res_ok = verifier.verify_bytes(
                    raw,
                    expected_device=1,
                    synthetic=True,
                    context=VerificationContext(
                        run_id="TEST-NORM",
                        sensor_id="N01",
                        socket_id="S1",
                        event_type="NORMAL",
                    ),
                )
                self.assertTrue(res_ok.accepted)
                self.assertEqual(res_ok.authentication_status, "AUTHENTICATED")
                self.assertEqual(res_ok.baseline_mohm, 10000291)
                self.assertEqual(res_ok.gain_mohm_per_mw, 401487)
                self.assertEqual(res_ok.tau_ms, 4000)

                res_replay = verifier.verify_bytes(
                    raw,
                    expected_device=1,
                    synthetic=True,
                    context=VerificationContext(
                        run_id="TEST-NORM",
                        sensor_id="N01",
                        socket_id="S1",
                        event_type="E2",
                        expected_outcome="REJECT",
                    ),
                )
                self.assertFalse(res_replay.accepted)
                self.assertEqual(res_replay.rejection_category, REPLAY_FAILURE)

                board_verifier = TSW1Verifier(db, fresh, SecurityConfig(synthetic_mode=False), proto)
                res_board = board_verifier.verify_bytes(
                    raw,
                    expected_device=1,
                    key=PUBLIC_FIXTURE_KEY,
                    synthetic=False,
                )
                self.assertFalse(res_board.accepted)
                self.assertEqual(res_board.rejection_category, SECURITY_CONFIG_FAILURE)

    def test_tsw1_transport_framing_and_blank_line_handling(self) -> None:
        raw = NORMAL_BIN.read_bytes()
        proto = TSW1Protocol(ProtocolConfig())

        # 2-byte LE length-prefixed framing
        framed = proto.encode_length_prefixed(raw)
        buf = bytearray(framed)
        extracted = proto.extract_frames_from_buffer(buf)
        self.assertEqual(len(extracted), 1)
        self.assertEqual(extracted[0][0], raw)
        self.assertEqual(extracted[0][1], "binary_length_prefixed")
        self.assertEqual(len(buf), 0)

        # Hex & Base64 line transports
        self.assertEqual(proto.decode_line_transport(proto.encode_hex_line(raw)), raw)
        self.assertEqual(proto.decode_line_transport(proto.encode_base64_line(raw)), raw)

        # Reject unauthenticated JSON
        with self.assertRaises(TransportError):
            proto.decode_line_transport('{"run_id":"R1","seq":1,"value":10.0}')

        # Blank delimiter lines do not pollute rejects table when log_empty_delimiters=False
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            with DatabaseManager(tmp / "blank.db") as db:
                verifier = TSW1Verifier(db, tmp / "fresh.sqlite", SecurityConfig(synthetic_mode=True), proto)
                receiver = SerialFrameReceiver(verifier, protocol_config=ProtocolConfig())
                self.assertIsNone(receiver.process_line("   \r\n"))
                self.assertEqual(receiver.get_stats()["total_received"], 0)
                self.assertEqual(db.get_run_summary()["rejected"], 0)

    def test_unattended_e1_and_e2_attack_runner(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            with (
                TSW1Simulator(key=PUBLIC_FIXTURE_KEY, cache_dir=get_default_user_cache_dir()) as sim,
                DatabaseManager(tmp / "atk.db") as db,
            ):
                proto = TSW1Protocol(ProtocolConfig())
                verifier = TSW1Verifier(db, tmp / "fresh.sqlite", SecurityConfig(synthetic_mode=True), proto)
                receiver = SerialFrameReceiver(verifier, protocol_config=ProtocolConfig())
                runner = UnattendedTrialRunner(
                    db=db,
                    receiver=receiver,
                    simulator=sim,
                    config=TrialConfig(
                        e1_count=4,
                        e2_count=4,
                        interval_seconds=0.0,
                        devices=(1, 2),
                        sockets=("S1", "S2"),
                        seed=8200,
                        synthetic=True,
                    ),
                )
                summary = runner.start(blocking=True)
                self.assertEqual(summary["status"], "COMPLETED")
                metrics = summary["attack_metrics"]
                self.assertEqual(metrics["E1"]["correctly_rejected_count"], 4)
                self.assertEqual(metrics["E1"]["incorrectly_accepted_count"], 0)
                self.assertEqual(metrics["E2"]["correctly_rejected_count"], 4)
                self.assertEqual(metrics["E2"]["incorrectly_accepted_count"], 0)

    def test_pilot_gate_requires_socket_swap_and_passes_full_pilot(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            with (
                TSW1Simulator(key=PUBLIC_FIXTURE_KEY, cache_dir=get_default_user_cache_dir()) as sim,
                DatabaseManager(tmp / "pilot.db") as db,
            ):
                proto = TSW1Protocol(ProtocolConfig())
                verifier = TSW1Verifier(db, tmp / "fresh.sqlite", SecurityConfig(synthetic_mode=True), proto)

                # Single-socket pilot (3 sensors x 20 cycles, reseated, ONLY S1) -> must NOT PASS
                for sensor in DEFAULT_PILOT_SENSORS:
                    for cycle in range(1, 21):
                        reseat = "RESEAT-1" if cycle <= 10 else "RESEAT-2"
                        pairs = sim.synthesize_drive_adc_pairs(
                            sensor.baseline_ohm + (0.0 if reseat == "RESEAT-1" else 1.5),
                            sensor.gain_ohm_per_mw,
                            sensor.tau_s,
                            seed=8200 + sensor.device_id * 100 + cycle,
                            jitter=0.35,
                        )
                        frame = sim.build_signed_frame(
                            device=sensor.device_id,
                            boot=1,
                            seq=cycle,
                            challenge=cycle,
                            pairs=pairs,
                            synthetic=True,
                        )
                        verifier.verify_bytes(
                            frame,
                            expected_device=sensor.device_id,
                            synthetic=True,
                            context=VerificationContext(
                                run_id="SINGLE-SOCK",
                                sensor_id=sensor.sensor_id,
                                socket_id="S1",
                                session_id="SESSION-1" if cycle <= 10 else "SESSION-2",
                                reseat_id=reseat,
                                cycle_id=cycle,
                                event_type="PILOT",
                            ),
                        )

                analyzer = PilotVarianceAnalyzer(db)
                single_gate = analyzer.evaluate_pilot_gate(run_id="SINGLE-SOCK", include_synthetic=True)
                self.assertEqual(single_gate["pilot_gate_decision"], "INSUFFICIENT DATA")
                self.assertEqual(single_gate["checks"]["check_socket_swap"]["status"], "INSUFFICIENT DATA")

                # Full pilot (3 sensors x 20 cycles, reseated, swapped across S1/S2 + 1 TS_DROPOUT)
                for sensor in DEFAULT_PILOT_SENSORS:
                    for cycle in range(1, 21):
                        seq = 100 + cycle
                        reseat = "RESEAT-1" if cycle <= 10 else "RESEAT-2"
                        socket = "S1" if cycle % 2 == 1 else "S2"
                        dropout_idx = 32 if (sensor.device_id == 2 and cycle == 15) else None
                        pairs = sim.synthesize_drive_adc_pairs(
                            sensor.baseline_ohm
                            + (0.0 if reseat == "RESEAT-1" else 1.5)
                            + (0.0 if socket == "S1" else 2.2),
                            sensor.gain_ohm_per_mw,
                            sensor.tau_s,
                            seed=9200 + sensor.device_id * 100 + cycle,
                            jitter=0.35,
                            dropout_index=dropout_idx,
                        )
                        frame = sim.build_signed_frame(
                            device=sensor.device_id,
                            boot=1,
                            seq=seq,
                            challenge=seq,
                            pairs=pairs,
                            synthetic=True,
                        )
                        verifier.verify_bytes(
                            frame,
                            expected_device=sensor.device_id,
                            synthetic=True,
                            context=VerificationContext(
                                run_id="FULL-PILOT",
                                sensor_id=sensor.sensor_id,
                                socket_id=socket,
                                session_id="SESSION-1" if cycle <= 10 else "SESSION-2",
                                reseat_id=reseat,
                                cycle_id=cycle,
                                event_type="PILOT",
                            ),
                        )

                full_gate = analyzer.evaluate_pilot_gate(
                    run_id="FULL-PILOT",
                    socket_a="S1",
                    socket_b="S2",
                    include_synthetic=True,
                )
                self.assertEqual(full_gate["pilot_gate_decision"], "PASS")
                self.assertEqual(full_gate["checks"]["check_socket_swap"]["status"], "PASS")
                self.assertEqual(full_gate["quality"]["total_attempted_windows"], 60)
                self.assertEqual(full_gate["quality"]["ts_dropout_count"], 1)

    def test_cli_receive_file_smoke(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db_path = tmp / "cli.db"
            fresh_path = tmp / "freshness.sqlite"
            cmd = [
                sys.executable,
                "-B",
                "-m",
                "verification.main",
                "--db",
                str(db_path),
                "--freshness-db",
                str(fresh_path),
                "--receive-file",
                str(NORMAL_BIN),
                "--device",
                "1",
            ]
            proc = subprocess.run(
                cmd,
                cwd=str(WORKSPACE_ROOT),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)


if __name__ == "__main__":
    unittest.main()
