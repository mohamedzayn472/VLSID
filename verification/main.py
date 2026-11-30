"""Entry point for the V (NO BOARD) PC serial receiver, automation, and variance system."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from config import AppConfig, ProtocolConfig, SerialConfig
from dashboard import launch_dashboard
from database import DatabaseManager
from logger import get_logger
from pilot_variance import PilotVarianceAnalyzer
from protocol import FrameProtocol
from serial_receiver import SerialFrameReceiver
from simulator import MeasurementSimulator, SimulationConfig
from unattended_trials import TrialConfig, UnattendedTrialRunner
from verifier import FrameVerifier


def run_end_to_end_demo(config: AppConfig, seed: int = 42) -> dict:
    """Execute a complete no-board end-to-end simulation, DB logging, CSV export, and report."""
    logger = get_logger("v.demo", log_file=config.paths.log_path)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    sim_run_id = f"DEMO-SIM-{stamp}"
    sim_jsonl = config.paths.data_dir / f"{sim_run_id}.jsonl"

    # 1. Generate realistic pilot simulation dataset (with 1 duplicate & 2 malformed frames to test rejects)
    sim = MeasurementSimulator(
        SimulationConfig(
            run_id=sim_run_id,
            devices=("D1", "D2", "D3", "D4"),
            sockets=("S1", "S2"),
            events=("E1", "E2"),
            repeats=5,
            noise_std=0.025,
            seed=seed,
            inject_duplicates=1,
            inject_malformed=2,
        ),
        protocol_config=config.protocol,
    )
    sim.write_jsonl_file(sim_jsonl)

    with DatabaseManager(config.paths.db_path) as db:
        protocol = FrameProtocol(config.protocol)
        verifier = FrameVerifier(db, protocol)
        receiver = SerialFrameReceiver(
            verifier=verifier,
            serial_config=config.serial,
            protocol_config=config.protocol,
        )

        # 2. Receive simulated JSONL stream through SerialFrameReceiver -> FrameVerifier -> SQLite
        sim_stats = receiver.receive_from_file(sim_jsonl)
        logger.info("Simulated file ingestion stats: %s", sim_stats)

        # 3. Run unattended E1/E2 trial automation
        trial_run_id = f"DEMO-AUTO-{stamp}"
        runner = UnattendedTrialRunner(
            db=db,
            receiver=receiver,
            config=TrialConfig(
                e1_count=12,
                e2_count=12,
                interval_seconds=0.0,
                run_id=trial_run_id,
                devices=("D1", "D2", "D3"),
                sockets=("S1", "S2"),
                schedule_mode="interleaved",
                seed=seed,
            ),
        )
        trial_summary = runner.start(blocking=True)
        logger.info("Unattended trial summary: %s", trial_summary)

        # 4. Export CSVs
        frames_csv = config.paths.exports_dir / f"{sim_run_id}_frames.csv"
        rejects_csv = config.paths.exports_dir / f"{sim_run_id}_rejects.csv"
        exported_frames = db.export_frames_csv(frames_csv, run_id=sim_run_id)
        exported_rejects = db.export_rejects_csv(rejects_csv)

        # 5. Run pilot variance analysis and export report
        analyzer = PilotVarianceAnalyzer(db)
        report_md = config.paths.reports_dir / f"{sim_run_id}_variance_report.md"
        md_path, json_path, report = analyzer.export_report(
            report_md,
            run_id=sim_run_id,
            socket_a="S1",
            socket_b="S2",
        )

        return {
            "sim_run_id": sim_run_id,
            "trial_run_id": trial_run_id,
            "sim_jsonl": str(sim_jsonl),
            "sim_stats": sim_stats,
            "trial_summary": trial_summary,
            "exported_frames_csv": str(frames_csv),
            "exported_frames_count": exported_frames,
            "exported_rejects_csv": str(rejects_csv),
            "exported_rejects_count": exported_rejects,
            "report_md": str(md_path),
            "report_json": str(json_path),
            "report": report,
        }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="V (NO BOARD) — PC Serial Receiver, E1/E2 Trial Automation & Pilot Variance"
    )
    parser.add_argument("--db", help="Override SQLite database path")
    parser.add_argument("--format", choices=["jsonl", "csv"], default="jsonl", help="Serial protocol format")
    parser.add_argument("--gui", action="store_true", help="Launch desktop GUI (default if no CLI mode given)")
    parser.add_argument("--demo", action="store_true", help="Run full no-board end-to-end demo")
    parser.add_argument("--receive-file", help="Ingest frames from a JSONL/CSV file")
    parser.add_argument("--receive-stdin", action="store_true", help="Ingest frames from stdin")
    parser.add_argument("--port", help="Receive frames from a COM port")
    parser.add_argument("--baud", type=int, default=115200, help="Serial baud rate")
    parser.add_argument("--run-trials", action="store_true", help="Run unattended E1/E2 trial automation")
    parser.add_argument("--e1", type=int, default=10, help="E1 trial count")
    parser.add_argument("--e2", type=int, default=10, help="E2 trial count")
    parser.add_argument("--interval", type=float, default=0.01, help="Trial interval seconds")
    parser.add_argument("--analyze", action="store_true", help="Run pilot variance analysis and print report")
    parser.add_argument("--run-id", help="Filter analysis by run_id")
    parser.add_argument("--event", help="Filter analysis by event (E1/E2)")
    parser.add_argument("--socket", help="Filter analysis by socket_id")
    parser.add_argument("--export-report", help="Export analysis Markdown report to path")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for simulation")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    config = AppConfig(
        protocol=ProtocolConfig(format_type=args.format),
        serial=SerialConfig(port=args.port or "", baud_rate=args.baud),
    )
    if args.db:
        config.paths.db_path = Path(args.db)
        config.paths.db_path.parent.mkdir(parents=True, exist_ok=True)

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
        launch_dashboard(config)
        return 0

    if args.demo:
        result = run_end_to_end_demo(config, seed=args.seed)
        print(f"Demo Sim Run     : {result['sim_run_id']}")
        print(f"Receiver Stats   : {result['sim_stats']}")
        print(f"Trial Run        : {result['trial_run_id']} -> {result['trial_summary']['status']}")
        print(f"Frames CSV       : {result['exported_frames_csv']} ({result['exported_frames_count']} rows)")
        print(f"Rejects CSV      : {result['exported_rejects_csv']} ({result['exported_rejects_count']} rows)")
        print(f"Variance Report  : {result['report_md']}")
        return 0

    with DatabaseManager(config.paths.db_path) as db:
        protocol = FrameProtocol(config.protocol)
        verifier = FrameVerifier(db, protocol)
        receiver = SerialFrameReceiver(verifier, serial_config=config.serial, protocol_config=config.protocol)

        if args.receive_file:
            stats = receiver.receive_from_file(args.receive_file)
            print("File ingestion complete:", stats)
        elif args.receive_stdin:
            stats = receiver.receive_from_stdin()
            print("Stdin ingestion complete:", stats)
        elif args.port:
            stats = receiver.receive_from_serial(port=args.port, baud_rate=args.baud)
            print("Serial ingestion complete:", stats)

        if args.run_trials:
            runner = UnattendedTrialRunner(
                db=db,
                receiver=receiver,
                config=TrialConfig(
                    e1_count=args.e1,
                    e2_count=args.e2,
                    interval_seconds=args.interval,
                    seed=args.seed,
                ),
            )
            summary = runner.start(blocking=True)
            print(UnattendedTrialRunner.format_completion_summary(summary))

        if args.analyze:
            analyzer = PilotVarianceAnalyzer(db)
            if args.export_report:
                md_path, _, report = analyzer.export_report(
                    args.export_report,
                    run_id=args.run_id,
                    event=args.event,
                    socket_id=args.socket,
                )
                print(f"Exported report to {md_path}")
            else:
                report = analyzer.run_full_analysis(
                    run_id=args.run_id,
                    event=args.event,
                    socket_id=args.socket,
                )
            print(PilotVarianceAnalyzer.format_report(report))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
