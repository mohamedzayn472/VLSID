"""Automated verification suite for ThermoSeal TSW1 verifier, transport, E1/E2 trials, and Pilot Gate."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from verification.config import (
    ProtocolConfig,
    SecurityConfig,
    THERMOSEAL_ROOT,
    WORKSPACE_ROOT,
    get_default_user_cache_dir,
)
from verification.database import DatabaseManager
from verification.pilot_variance import PilotVarianceAnalyzer
from verification.protocol import PUBLIC_FIXTURE_KEY, TSW1Protocol, TransportError
from verification.serial_receiver import SerialFrameReceiver
from verification.simulator import DEFAULT_PILOT_SENSORS, TSW1Simulator
from verification.unattended_trials import TrialConfig, UnattendedTrialRunner
from verification.verifier import (
    REPLAY_FAILURE,
    SECURITY_CONFIG_FAILURE,
    TSW1Verifier,
    VerificationContext,
)


NORMAL_BIN = THERMOSEAL_ROOT / "evidence" / "synthetic" / "preflight-20261130" / "normal.bin"


class VerificationSuiteTests(unittest.TestCase):
    """Covers canonical TSW1 verification, framing, E1/E2 attacks, Pilot Gate, and CLI entry."""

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
