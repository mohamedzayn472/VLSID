"""Entry point for ThermoSeal V (NO BOARD) TSW1 receiver, E1/E2 attacks, and Pilot Gate."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

# Support direct script execution (`python verification/main.py`) without relying on CWD
if __package__ in (None, ""):
    _pkg_dir = Path(__file__).resolve().parent
    _repo_root = _pkg_dir.parent
    if str(_repo_root) not in sys.path:
        sys.path.insert(0, str(_repo_root))
    __package__ = _pkg_dir.name

from .config import AppConfig, ProtocolConfig, SecurityConfig, SerialConfig
from .database import DatabaseManager
from .logger import get_logger
from .pilot_variance import PilotVarianceAnalyzer
from .protocol import TSW1Protocol
from .serial_receiver import SerialFrameReceiver
from .simulator import DEFAULT_PILOT_SENSORS, TSW1Simulator
from .unattended_trials import TrialConfig, UnattendedTrialRunner, compute_attack_metrics
from .verifier import TSW1Verifier, VerificationContext


def run_end_to_end_demo(config: AppConfig, seed: int = 8200) -> dict:
    """Execute a complete no-board TSW1 Pilot Gate + E1/E2 attack demo and export reports."""
    logger = get_logger("thermoseal.demo", log_file=config.paths.log_path)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    pilot_run_id = f"DEMO-PILOT-{stamp}"
    attack_run_id = f"DEMO-ATK-{stamp}"
    sim_bin_path = config.paths.data_dir / f"{pilot_run_id}.bin"
    proto = TSW1Protocol(config.protocol)

    with (
        TSW1Simulator(
            key=config.security.resolve_key_bytes(),
            cache_dir=config.paths.cache_dir,
        ) as sim,
        DatabaseManager(config.paths.db_path) as db,
    ):
        verifier = TSW1Verifier(
            db=db,
            freshness_db_path=config.paths.freshness_db_path,
            security_config=config.security,
            protocol=proto,
        )
        receiver = SerialFrameReceiver(
            verifier=verifier,
            serial_config=config.serial,
            protocol_config=config.protocol,
        )

        # 1. Generate 3 sensors x 20 cycles across 2 sessions/reseats & S1/S2 socket swap
        #    Include 1 real TS_DROPOUT window on sensor N02 cycle 15 for denominator accounting.
        prefixed_stream = bytearray()
        pilot_contexts = []
        for sensor in DEFAULT_PILOT_SENSORS:
            prev = verifier._read_freshness_row(sensor.device_id, True)
            boot = prev[0] if prev else 1
            seq = (prev[1] + 1) if prev else 1
            for cycle in range(1, 21):
                session = "SESSION-1" if cycle <= 10 else "SESSION-2"
                reseat = "RESEAT-1" if cycle <= 10 else "RESEAT-2"
                socket = "S1" if cycle % 2 == 1 else "S2"
                reseat_shift = 0.0 if reseat == "RESEAT-1" else 1.5
                socket_shift = 0.0 if socket == "S1" else 2.2
                dropout_idx = 32 if (sensor.device_id == 2 and cycle == 15) else None
                pairs = sim.synthesize_drive_adc_pairs(
                    sensor.baseline_ohm + reseat_shift + socket_shift,
                    sensor.gain_ohm_per_mw,
                    sensor.tau_s,
                    seed=seed + sensor.device_id * 100 + cycle,
                    jitter=0.35,
                    dropout_index=dropout_idx,
                )
                frame = sim.build_signed_frame(
                    device=sensor.device_id,
                    boot=boot,
                    seq=seq,
                    challenge=seq,
                    pairs=pairs,
                    synthetic=True,
                )
                prefixed_stream.extend(proto.encode_length_prefixed(frame))
                ctx = VerificationContext(
                    run_id=pilot_run_id,
                    sensor_id=sensor.sensor_id,
                    socket_id=socket,
                    session_id=session,
                    reseat_id=reseat,
                    cycle_id=cycle,
                    trial_id=f"{sensor.sensor_id}-C{cycle:02d}",
                    event_type="PILOT",
                    expected_outcome="ACCEPT",
                    expected_challenge=seq,
                )
                pilot_contexts.append((frame, sensor.device_id, ctx))
                seq += 1

        sim_bin_path.write_bytes(bytes(prefixed_stream))

        for frame, dev_id, ctx in pilot_contexts:
            receiver.process_frame_bytes(
                frame,
                expected_device=dev_id,
                synthetic=True,
                context=ctx,
            )

        pilot_db_summary = db.get_run_summary(run_id=pilot_run_id)
        logger.info("Pilot run summary: %s", pilot_db_summary)

        # 2. Run Unattended E1 (fixed-resistor spoof) & E2 (recorded-trace replay) attacks
        runner = UnattendedTrialRunner(
            db=db,
            receiver=receiver,
            config=TrialConfig(
                e1_count=10,
                e2_count=10,
                interval_seconds=0.0,
                run_id=attack_run_id,
                devices=(1, 2, 3),
                sockets=("S1", "S2"),
                schedule_mode="interleaved",
                seed=seed,
                synthetic=True,
            ),
            simulator=sim,
        )
        attack_summary = runner.start(blocking=True)
        logger.info("E1/E2 attack summary: %s", attack_summary)

        # 3. Export CSVs
        frames_csv = config.paths.exports_dir / f"{pilot_run_id}_frames.csv"
        attempted_csv = config.paths.exports_dir / f"{pilot_run_id}_attempted.csv"
        rejects_csv = config.paths.exports_dir / f"{attack_run_id}_rejects.csv"
        exported_frames = db.export_frames_csv(frames_csv, run_id=pilot_run_id)
        exported_attempted = db.export_attempted_windows_csv(attempted_csv, run_id=pilot_run_id)
        exported_rejects = db.export_rejects_csv(rejects_csv, run_id=attack_run_id)

        # 4. Run 3-Feature Pilot Gate Evaluation & export Markdown/JSON report
        analyzer = PilotVarianceAnalyzer(db)
        report_md = config.paths.reports_dir / f"{pilot_run_id}_pilot_gate.md"
        md_path, json_path, gate_report = analyzer.export_report(
            report_md,
            run_id=pilot_run_id,
            socket_a="S1",
            socket_b="S2",
            include_synthetic=True,
        )

        return {
            "pilot_run_id": pilot_run_id,
            "attack_run_id": attack_run_id,
            "uses_c_firmware": sim.uses_c_firmware,
            "dll_path": str(sim.dll_path) if sim.dll_path else None,
            "sim_bin_path": str(sim_bin_path),
            "pilot_db_summary": pilot_db_summary,
            "attack_summary": attack_summary,
            "attack_metrics": compute_attack_metrics(db, run_id=attack_run_id),
            "exported_frames_csv": str(frames_csv),
            "exported_frames_count": exported_frames,
            "exported_attempted_csv": str(attempted_csv),
            "exported_attempted_count": exported_attempted,
            "exported_rejects_csv": str(rejects_csv),
            "exported_rejects_count": exported_rejects,
            "report_md": str(md_path),
            "report_json": str(json_path),
            "gate_report": gate_report,
        }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="ThermoSeal V (NO BOARD) — TSW1 Receiver, E1/E2 Attacks & Pilot Gate"
    )
    parser.add_argument("--db", help="Override SQLite database path")
    parser.add_argument("--freshness-db", help="Override TSW1 freshness SQLite path")
    parser.add_argument("--key-file", help="Path to 32-byte board key file (disables fixture key)")
    parser.add_argument("--board", action="store_true", help="Real-board mode (synthetic=False, blocks PUBLIC_FIXTURE_KEY)")
    parser.add_argument("--gui", action="store_true", help="Launch desktop GUI (default if no CLI mode given)")
    parser.add_argument("--demo", action="store_true", help="Run full no-board TSW1 Pilot + E1/E2 demo")
    parser.add_argument("--receive-file", help="Verify TSW1 .bin or hex/base64 file")
    parser.add_argument("--receive-stdin", action="store_true", help="Verify hex/base64 TSW1 frames from stdin")
    parser.add_argument("--port", help="Receive TSW1 frames from USB VCOM / COM port")
    parser.add_argument("--baud", type=int, default=115200, help="Serial baud rate")
    parser.add_argument("--device", type=int, help="Expected 32-bit TSW1 device ID")
    parser.add_argument("--run-trials", action="store_true", help="Run unattended E1/E2 attack sequence")
    parser.add_argument("--e1", type=int, default=10, help="E1 fixed-resistor spoof count")
    parser.add_argument("--e2", type=int, default=10, help="E2 recorded-trace replay count")
    parser.add_argument("--interval", type=float, default=0.02, help="Trial interval seconds")
    parser.add_argument("--analyze", action="store_true", help="Run Pilot Gate evaluation")
    parser.add_argument("--include-synthetic", action="store_true", help="Include TS_SYNTHETIC frames in Pilot Gate analysis")
    parser.add_argument("--run-id", help="Capture run ID or analysis filter")
    parser.add_argument("--sensor-id", help="Labeled physical sensor ID")
    parser.add_argument("--socket-id", help="Capture socket ID")
    parser.add_argument("--session-id", help="Capture session ID")
    parser.add_argument("--reseat-id", help="Capture reseat ID")
    parser.add_argument("--socket", help="Filter by socket_id")
    parser.add_argument("--export-report", help="Export Pilot Gate Markdown report to path")
    parser.add_argument("--seed", type=int, default=8200, help="Random seed for simulation")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.device is not None and not 0 <= args.device <= 0xFFFFFFFF:
        parser.error("--device must be an unsigned 32-bit integer")
    if (args.receive_file or args.receive_stdin or (args.port and not args.gui)) and args.device is None:
        parser.error("--device is required for COM, file and stdin verification")
    if args.board and (args.demo or args.run_trials):
        parser.error("Board mode supports capture and verification")

    sec_cfg = SecurityConfig(
        synthetic_mode=not args.board,
        key_file=Path(args.key_file) if args.key_file else None,
    )
    config = AppConfig(
        security=sec_cfg,
        protocol=ProtocolConfig(),
        serial=SerialConfig(port=args.port or "", baud_rate=args.baud),
        expected_device=args.device,
    )
    if args.db:
        config.paths.db_path = Path(args.db)
        config.paths.db_path.parent.mkdir(parents=True, exist_ok=True)
    if args.freshness_db:
        config.paths.freshness_db_path = Path(args.freshness_db)
        config.paths.freshness_db_path.parent.mkdir(parents=True, exist_ok=True)

    cli_mode = any(
        [
            args.demo,
            args.receive_file,
            args.receive_stdin,
            args.port,
            args.run_trials,
            args.analyze,
        ]
    )

    if args.gui or not cli_mode:
        from .dashboard import launch_dashboard

        launch_dashboard(config)
        return 0

    if args.demo:
        res = run_end_to_end_demo(config, seed=args.seed)
        print(f"C Firmware Backed : {res['uses_c_firmware']}")
        print(f"Pilot Run ID      : {res['pilot_run_id']} -> Gate: {res['gate_report']['pilot_gate_decision']}")
        print(f"Attack Run ID     : {res['attack_run_id']}")
        print(UnattendedTrialRunner.format_completion_summary(res["attack_summary"]))
        print(f"Pilot Report MD   : {res['report_md']}")
        return 0

    with DatabaseManager(config.paths.db_path) as db:
        proto = TSW1Protocol(config.protocol)
        verifier = TSW1Verifier(
            db=db,
            freshness_db_path=config.paths.freshness_db_path,
            security_config=config.security,
            protocol=proto,
        )
        receiver = SerialFrameReceiver(verifier, serial_config=config.serial, protocol_config=config.protocol)

        context = VerificationContext(
            run_id=args.run_id or "UNASSIGNED", sensor_id=args.sensor_id,
            socket_id=args.socket_id or "UNKNOWN", session_id=args.session_id or "SESSION-1",
            reseat_id=args.reseat_id or "RESEAT-0",
        )
        if args.receive_file:
            stats = receiver.receive_from_file(
                args.receive_file, expected_device=args.device, context=context,
            )
            print("File ingestion stats:", stats)
        elif args.receive_stdin:
            stats = receiver.receive_from_stdin(expected_device=args.device, context=context)
            print("Stdin ingestion stats:", stats)
        elif args.port:
            stats = receiver.receive_from_serial(
                port=args.port, baud_rate=args.baud, expected_device=args.device, context=context
            )
            print("Serial ingestion stats:", stats)

        if args.run_trials:
            with TSW1Simulator(
                key=config.security.resolve_key_bytes(),
                cache_dir=config.paths.cache_dir,
            ) as sim:
                runner = UnattendedTrialRunner(
                    db=db,
                    receiver=receiver,
                    config=TrialConfig(
                        e1_count=args.e1,
                        e2_count=args.e2,
                        interval_seconds=args.interval,
                        seed=args.seed,
                        synthetic=not args.board,
                    ),
                    simulator=sim,
                )
                summary = runner.start(blocking=True)
                print(UnattendedTrialRunner.format_completion_summary(summary))

        if args.analyze:
            analyzer = PilotVarianceAnalyzer(db)
            if args.export_report:
                md_path, _, report = analyzer.export_report(
                    args.export_report,
                    run_id=args.run_id,
                    socket_id=args.socket,
                    include_synthetic=args.include_synthetic,
                )
                print(f"Exported Pilot Gate report to {md_path}")
            else:
                report = analyzer.evaluate_pilot_gate(
                    run_id=args.run_id,
                    socket_id=args.socket,
                    include_synthetic=args.include_synthetic,
                )
            print(PilotVarianceAnalyzer.format_pilot_gate_report(report))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
