"""Unattended E1/E2 trial-counter automation with persistence and crash recovery."""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence

from database import DatabaseManager
from logger import get_logger
from protocol import FrameProtocol
from serial_receiver import SerialFrameReceiver
from simulator import MeasurementSimulator, SimulationConfig
from verifier import VerificationResult, utc_now_iso


ProgressCallback = Callable[[Dict[str, Any]], None]
CompletionCallback = Callable[[Dict[str, Any]], None]


def generate_run_id(prefix: str = "RUN") -> str:
    """Create a unique, sortable run identifier."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    suffix = uuid.uuid4().hex[:4].upper()
    return f"{prefix}-{stamp}-{suffix}"


@dataclass
class TrialConfig:
    """Configuration for an unattended E1/E2 trial sequence."""

    e1_count: int = 10
    e2_count: int = 10
    interval_seconds: float = 0.05
    run_id: Optional[str] = None
    run_id_prefix: str = "RUN"
    devices: Sequence[str] = ("D1", "D2", "D3")
    sockets: Sequence[str] = ("S1", "S2")
    schedule_mode: str = "e1_then_e2"  # "e1_then_e2" or "interleaved"
    seed: Optional[int] = 42
    noise_std: float = 0.03

    def __post_init__(self) -> None:
        if self.e1_count < 0 or self.e2_count < 0:
            raise ValueError("Trial counts must be non-negative")
        if self.interval_seconds < 0:
            raise ValueError("interval_seconds must be non-negative")
        if self.schedule_mode not in ("e1_then_e2", "interleaved"):
            raise ValueError(f"Unsupported schedule_mode: {self.schedule_mode!r}")
        if not self.devices:
            raise ValueError("At least one device ID is required")
        if not self.sockets:
            raise ValueError("At least one socket ID is required")


@dataclass
class TrialRunState:
    """Mutable persisted progress state for an unattended run."""

    run_id: str
    status: str  # IDLE, RUNNING, PAUSED, STOPPED, COMPLETED
    e1_target: int
    e2_target: int
    e1_completed: int = 0
    e2_completed: int = 0
    next_seq: int = 1
    interval_seconds: float = 0.05
    devices: List[str] = field(default_factory=lambda: ["D1", "D2", "D3"])
    sockets: List[str] = field(default_factory=lambda: ["S1", "S2"])
    schedule_mode: str = "e1_then_e2"
    seed: Optional[int] = 42
    completed_trials: List[str] = field(default_factory=list)
    started_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)
    completed_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_id": self.run_id,
            "status": self.status,
            "e1_target": self.e1_target,
            "e2_target": self.e2_target,
            "e1_completed": self.e1_completed,
            "e2_completed": self.e2_completed,
            "next_seq": self.next_seq,
            "interval_seconds": self.interval_seconds,
            "devices": list(self.devices),
            "sockets": list(self.sockets),
            "schedule_mode": self.schedule_mode,
            "seed": self.seed,
            "completed_trials": list(self.completed_trials),
            "started_at": self.started_at,
            "updated_at": self.updated_at,
            "completed_at": self.completed_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TrialRunState":
        return cls(
            run_id=str(data["run_id"]),
            status=str(data["status"]),
            e1_target=int(data["e1_target"]),
            e2_target=int(data["e2_target"]),
            e1_completed=int(data["e1_completed"]),
            e2_completed=int(data["e2_completed"]),
            next_seq=int(data["next_seq"]),
            interval_seconds=float(data["interval_seconds"]),
            devices=list(data.get("devices", ["D1"])),
            sockets=list(data.get("sockets", ["S1"])),
            schedule_mode=str(data.get("schedule_mode", "e1_then_e2")),
            seed=data.get("seed"),
            completed_trials=list(data.get("completed_trials", [])),
            started_at=str(data["started_at"]),
            updated_at=str(data["updated_at"]),
            completed_at=data.get("completed_at"),
        )


class UnattendedTrialRunner:
    """Executes unattended E1/E2 trials with pause/resume/stop, duplicate guard, and crash recovery."""

    def __init__(
        self,
        db: DatabaseManager,
        receiver: SerialFrameReceiver,
        config: Optional[TrialConfig] = None,
        on_progress: Optional[ProgressCallback] = None,
        on_complete: Optional[CompletionCallback] = None,
    ) -> None:
        self.db = db
        self.receiver = receiver
        self.config = config or TrialConfig()
        self.on_progress = on_progress
        self.on_complete = on_complete
        self.protocol = FrameProtocol(receiver.protocol.config)

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._pause_event.set()  # Set means NOT paused
        self._thread: Optional[threading.Thread] = None
        self._logger = get_logger("v.trials")

        run_id = self.config.run_id or generate_run_id(self.config.run_id_prefix)
        self.state = TrialRunState(
            run_id=run_id,
            status="IDLE",
            e1_target=self.config.e1_count,
            e2_target=self.config.e2_count,
            interval_seconds=self.config.interval_seconds,
            devices=list(self.config.devices),
            sockets=list(self.config.sockets),
            schedule_mode=self.config.schedule_mode,
            seed=self.config.seed,
        )
        self._simulator = self._build_simulator(self.state)
        self._last_summary: Optional[Dict[str, Any]] = None

    @classmethod
    def recover(
        cls,
        db: DatabaseManager,
        receiver: SerialFrameReceiver,
        run_id: Optional[str] = None,
        on_progress: Optional[ProgressCallback] = None,
        on_complete: Optional[CompletionCallback] = None,
    ) -> Optional["UnattendedTrialRunner"]:
        """Restore an interrupted or paused run from SQLite and reconcile with logged frames."""
        saved = db.load_trial_run(run_id) if run_id else db.get_latest_recoverable_trial_run()
        if saved is None:
            return None

        state = TrialRunState.from_dict(saved)
        # Reconcile state with actual committed frames in SQLite in case shutdown occurred mid-step
        logged_frames = db.query_frames(run_id=state.run_id)
        e1_logged = sum(1 for f in logged_frames if f["event"] == "E1")
        e2_logged = sum(1 for f in logged_frames if f["event"] == "E2")
        max_seq = max((int(f["sequence_number"]) for f in logged_frames), default=0)
        logged_trial_ids = {str(f["trial_id"]) for f in logged_frames}

        completed_set = set(state.completed_trials) | logged_trial_ids
        state.completed_trials = sorted(completed_set)
        state.e1_completed = max(state.e1_completed, e1_logged)
        state.e2_completed = max(state.e2_completed, e2_logged)
        state.next_seq = max(state.next_seq, max_seq + 1)
        if state.e1_completed >= state.e1_target and state.e2_completed >= state.e2_target:
            state.status = "COMPLETED"
            state.completed_at = state.completed_at or utc_now_iso()
        else:
            state.status = "PAUSED"
        state.updated_at = utc_now_iso()

        cfg = TrialConfig(
            e1_count=state.e1_target,
            e2_count=state.e2_target,
            interval_seconds=state.interval_seconds,
            run_id=state.run_id,
            devices=state.devices,
            sockets=state.sockets,
            schedule_mode=state.schedule_mode,
            seed=state.seed,
        )
        runner = cls(
            db=db,
            receiver=receiver,
            config=cfg,
            on_progress=on_progress,
            on_complete=on_complete,
        )
        runner.state = state
        runner._simulator = runner._build_simulator(state)
        # Advance PRNG past already-completed steps for deterministic continuation
        for _ in range(state.e1_completed + state.e2_completed):
            runner._simulator.sample_value(state.devices[0], state.sockets[0], "E1")
        db.save_trial_run(state.to_dict())
        return runner

    def _build_simulator(self, state: TrialRunState) -> MeasurementSimulator:
        sim_cfg = SimulationConfig(
            run_id=state.run_id,
            devices=state.devices,
            sockets=state.sockets,
            noise_std=self.config.noise_std,
            seed=state.seed,
        )
        return MeasurementSimulator(sim_cfg, protocol_config=self.protocol.config)

    def get_progress(self) -> Dict[str, Any]:
        """Return thread-safe snapshot of current trial progress."""
        with self._lock:
            snap = self.state.to_dict()
            total_target = self.state.e1_target + self.state.e2_target
            total_done = self.state.e1_completed + self.state.e2_completed
            snap["total_target"] = total_target
            snap["total_completed"] = total_done
            snap["progress_fraction"] = (total_done / total_target) if total_target > 0 else 1.0
            return snap

    def start(self, blocking: bool = False) -> Optional[Dict[str, Any]]:
        """Start (or continue) the unattended trial run."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                raise RuntimeError("Trial runner is already active")
            if self.state.status == "COMPLETED":
                return self.build_completion_summary()
            self._stop_event.clear()
            self._pause_event.set()
            self.state.status = "RUNNING"
            self.state.updated_at = utc_now_iso()
            self.db.save_trial_run(self.state.to_dict())

        if blocking:
            return self._run_loop()

        self._thread = threading.Thread(
            target=self._run_loop,
            daemon=True,
            name=f"TrialRunner-{self.state.run_id}",
        )
        self._thread.start()
        return None

    def pause(self) -> None:
        """Pause trial execution after the current trial finishes."""
        with self._lock:
            if self.state.status == "RUNNING":
                self._pause_event.clear()
                self.state.status = "PAUSED"
                self.state.updated_at = utc_now_iso()
                self.db.save_trial_run(self.state.to_dict())
        self._emit_progress()

    def resume(self, blocking: bool = False) -> Optional[Dict[str, Any]]:
        """Resume a paused or stopped/recovered run from its persisted checkpoint."""
        with self._lock:
            if self.state.status == "COMPLETED":
                return self.build_completion_summary()

            if self._thread is not None and self._thread.is_alive():
                self.state.status = "RUNNING"
                self.state.updated_at = utc_now_iso()
                self.db.save_trial_run(self.state.to_dict())
                self._pause_event.set()
                self._emit_progress()
                return None

        return self.start(blocking=blocking)

    def stop(self, timeout: float = 2.0) -> None:
        """Stop trial execution cleanly and persist current progress."""
        self._stop_event.set()
        self._pause_event.set()
        thread = self._thread
        if thread is not None and thread.is_alive() and thread.ident != threading.get_ident():
            thread.join(timeout=timeout)
        with self._lock:
            if self.state.status != "COMPLETED":
                self.state.status = "STOPPED"
                self.state.updated_at = utc_now_iso()
                self.db.save_trial_run(self.state.to_dict())
        self._emit_progress()

    def wait(self, timeout: Optional[float] = None) -> Optional[Dict[str, Any]]:
        """Wait for background trial execution to finish and return summary if completed."""
        thread = self._thread
        if thread is not None:
            thread.join(timeout=timeout)
        return self._last_summary

    def step_once(self) -> Optional[VerificationResult]:
        """Execute the next pending trial synchronously (useful for testing and stepping)."""
        with self._lock:
            next_event = self._select_next_event()
            if next_event is None:
                self._mark_completed()
                return None

            trial_num = (
                self.state.e1_completed + 1
                if next_event == "E1"
                else self.state.e2_completed + 1
            )
            trial_id = f"{next_event}-{trial_num:05d}"

            # Duplicate trial prevention (both in-memory set and SQLite frames check)
            while trial_id in self.state.completed_trials or self.db.has_trial_id(
                self.state.run_id, trial_id
            ):
                if trial_id not in self.state.completed_trials:
                    self.state.completed_trials.append(trial_id)
                if next_event == "E1":
                    self.state.e1_completed += 1
                else:
                    self.state.e2_completed += 1
                next_event = self._select_next_event()
                if next_event is None:
                    self._mark_completed()
                    return None
                trial_num = (
                    self.state.e1_completed + 1
                    if next_event == "E1"
                    else self.state.e2_completed + 1
                )
                trial_id = f"{next_event}-{trial_num:05d}"

            pairs = [
                (d, s) for d in self.state.devices for s in self.state.sockets
            ]
            step_idx = self.state.e1_completed + self.state.e2_completed
            device_id, socket_id = pairs[step_idx % len(pairs)]
            value = self._simulator.sample_value(device_id, socket_id, next_event)

            # Ensure sequence number never collides with an existing DB record
            seq = self.state.next_seq
            while self.db.has_sequence(self.state.run_id, seq):
                seq += 1

            payload = {
                "run_id": self.state.run_id,
                "seq": seq,
                "event": next_event,
                "socket_id": socket_id,
                "trial_id": trial_id,
                "device_id": device_id,
                "value": value,
            }
            raw_line = self.protocol.encode(payload, include_delimiter=False)
            result = self.receiver.process_line(raw_line, received_timestamp=utc_now_iso())

            if result.accepted:
                self.state.completed_trials.append(trial_id)
                if next_event == "E1":
                    self.state.e1_completed += 1
                else:
                    self.state.e2_completed += 1
                self.state.next_seq = seq + 1

            self.state.updated_at = utc_now_iso()
            if (
                self.state.e1_completed >= self.state.e1_target
                and self.state.e2_completed >= self.state.e2_target
            ):
                self._mark_completed()
            else:
                self.db.save_trial_run(self.state.to_dict())

        self._emit_progress()
        return result

    def build_completion_summary(self) -> Dict[str, Any]:
        """Build a descriptive summary dictionary for the run."""
        counts = self.db.get_counts_summary(run_id=self.state.run_id)
        with self._lock:
            summary = {
                "run_id": self.state.run_id,
                "status": self.state.status,
                "e1_target": self.state.e1_target,
                "e2_target": self.state.e2_target,
                "e1_completed": self.state.e1_completed,
                "e2_completed": self.state.e2_completed,
                "db_accepted_for_run": counts["accepted"],
                "db_e1_count": counts["E1"],
                "db_e2_count": counts["E2"],
                "total_db_rejects": counts["rejected"],
                "started_at": self.state.started_at,
                "completed_at": self.state.completed_at,
            }
        return summary

    @staticmethod
    def format_completion_summary(summary: Dict[str, Any]) -> str:
        """Render a completion summary as readable text."""
        return (
            f"Run Summary [{summary['run_id']}]\n"
            f"  Status       : {summary['status']}\n"
            f"  E1 Progress  : {summary['e1_completed']} / {summary['e1_target']} (DB={summary['db_e1_count']})\n"
            f"  E2 Progress  : {summary['e2_completed']} / {summary['e2_target']} (DB={summary['db_e2_count']})\n"
            f"  Accepted Run : {summary['db_accepted_for_run']}\n"
            f"  Started At   : {summary['started_at']}\n"
            f"  Completed At : {summary['completed_at'] or 'N/A'}"
        )

    def _run_loop(self) -> Dict[str, Any]:
        self._emit_progress()
        while not self._stop_event.is_set():
            if not self._pause_event.wait(timeout=0.1):
                continue
            if self._stop_event.is_set():
                break

            with self._lock:
                done = (
                    self.state.e1_completed >= self.state.e1_target
                    and self.state.e2_completed >= self.state.e2_target
                )
            if done:
                with self._lock:
                    self._mark_completed()
                break

            self.step_once()

            with self._lock:
                if self.state.status == "COMPLETED":
                    break
                interval = self.state.interval_seconds

            if interval > 0 and not self._stop_event.is_set():
                self._stop_event.wait(timeout=interval)

        summary = self.build_completion_summary()
        self._last_summary = summary
        if self.state.status == "COMPLETED" and self.on_complete is not None:
            try:
                self.on_complete(summary)
            except Exception as exc:  # pragma: no cover
                self._logger.warning("on_complete callback failed: %s", exc)
        return summary

    def _select_next_event(self) -> Optional[str]:
        e1_rem = max(0, self.state.e1_target - self.state.e1_completed)
        e2_rem = max(0, self.state.e2_target - self.state.e2_completed)
        if e1_rem == 0 and e2_rem == 0:
            return None

        if self.state.schedule_mode == "interleaved":
            if e1_rem > 0 and e2_rem > 0:
                return "E1" if self.state.e1_completed <= self.state.e2_completed else "E2"
            return "E1" if e1_rem > 0 else "E2"

        # Default: e1_then_e2
        return "E1" if e1_rem > 0 else "E2"

    def _mark_completed(self) -> None:
        now = utc_now_iso()
        self.state.status = "COMPLETED"
        self.state.updated_at = now
        self.state.completed_at = self.state.completed_at or now
        self.db.save_trial_run(self.state.to_dict())

    def _emit_progress(self) -> None:
        if self.on_progress is not None:
            try:
                self.on_progress(self.get_progress())
            except Exception as exc:  # pragma: no cover
                self._logger.warning("on_progress callback failed: %s", exc)
