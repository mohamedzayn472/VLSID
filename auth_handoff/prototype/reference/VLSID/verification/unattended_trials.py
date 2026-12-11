"""Unattended E1 (fixed-resistor spoof) and E2 (recorded-trace replay) attack automation."""

from __future__ import annotations

import random
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence

from .database import DatabaseManager
from .logger import get_logger
from .serial_receiver import SerialFrameReceiver
from .simulator import DEFAULT_PILOT_SENSORS, SensorProfile, TSW1Simulator
from .verifier import VerificationContext, VerificationResult, utc_now_iso


ProgressCallback = Callable[[Dict[str, Any]], None]
CompletionCallback = Callable[[Dict[str, Any]], None]


def generate_run_id(prefix: str = "RUN") -> str:
    """Create a unique, sortable run identifier."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    suffix = uuid.uuid4().hex[:4].upper()
    return f"{prefix}-{stamp}-{suffix}"


@dataclass
class TrialConfig:
    """Configuration for unattended E1 fixed-resistor and E2 replay attack sequences."""

    e1_count: int = 10
    e2_count: int = 10
    interval_seconds: float = 0.02
    run_id: Optional[str] = None
    run_id_prefix: str = "ATK"
    devices: Sequence[int] = (1, 2, 3)
    sockets: Sequence[str] = ("S1", "S2")
    schedule_mode: str = "e1_then_e2"  # "e1_then_e2" or "interleaved"
    boot_id: int = 1
    seed: Optional[int] = 42
    synthetic: bool = True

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
    """Mutable persisted progress state for an unattended attack run."""

    run_id: str
    status: str  # IDLE, RUNNING, PAUSED, STOPPED, COMPLETED
    e1_target: int
    e2_target: int
    e1_completed: int = 0
    e2_completed: int = 0
    next_seq: int = 1
    boot_id: int = 1
    interval_seconds: float = 0.02
    devices: List[int] = field(default_factory=lambda: [1, 2, 3])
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
            "boot_id": self.boot_id,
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
            boot_id=int(data.get("boot_id", 1)),
            interval_seconds=float(data["interval_seconds"]),
            devices=[int(d) for d in data.get("devices", [1])],
            sockets=list(data.get("sockets", ["S1"])),
            schedule_mode=str(data.get("schedule_mode", "e1_then_e2")),
            seed=data.get("seed"),
            completed_trials=list(data.get("completed_trials", [])),
            started_at=str(data["started_at"]),
            updated_at=str(data["updated_at"]),
            completed_at=data.get("completed_at"),
        )


def compute_attack_metrics(
    db: DatabaseManager,
    *,
    run_id: Optional[str] = None,
) -> Dict[str, Dict[str, Any]]:
    """Calculate E1 and E2 security attack metrics strictly from attempted_windows."""
    metrics: Dict[str, Dict[str, Any]] = {}
    for evt in ("E1", "E2"):
        rows = db.query_attempted_windows(run_id=run_id, event_type=evt)
        attempted = len(rows)
        correctly_rejected = sum(1 for r in rows if not bool(r["accepted"]))
        incorrectly_accepted = sum(1 for r in rows if bool(r["accepted"]))
        reason_dist: Dict[str, int] = {}
        for r in rows:
            cat = r["rejection_category"] or ("ACCEPTED" if r["accepted"] else "UNKNOWN")
            reason_dist[cat] = reason_dist.get(cat, 0) + 1

        if attempted == 0:
            trr: Any = None
            far: Any = None
            trr_display = "not estimable (0 attempts)"
            far_display = "not estimable (0 attempts)"
        else:
            trr = correctly_rejected / attempted
            far = incorrectly_accepted / attempted
            trr_display = f"{trr:.4f}"
            far_display = f"{far:.4f}"

        metrics[evt] = {
            "event_type": evt,
            "attempted_count": attempted,
            "correctly_rejected_count": correctly_rejected,
            "incorrectly_accepted_count": incorrectly_accepted,
            "true_rejection_rate": trr,
            "false_acceptance_rate": far,
            "true_rejection_rate_display": trr_display,
            "false_acceptance_rate_display": far_display,
            "rejection_reason_distribution": reason_dist,
        }
    return metrics


class UnattendedTrialRunner:
    """Runs persistent unattended E1 (fixed-resistor) and E2 (replay) attack trials."""

    def __init__(
        self,
        db: DatabaseManager,
        receiver: SerialFrameReceiver,
        config: Optional[TrialConfig] = None,
        simulator: Optional[TSW1Simulator] = None,
        on_progress: Optional[ProgressCallback] = None,
        on_complete: Optional[CompletionCallback] = None,
    ) -> None:
        self.db = db
        self.receiver = receiver
        self.config = config or TrialConfig()
        self._owns_simulator = simulator is None
        self.simulator = simulator or TSW1Simulator(
            key=receiver.verifier.security_config.resolve_key_bytes()
        )
        self.on_progress = on_progress
        self.on_complete = on_complete

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._pause_event.set()
        self._thread: Optional[threading.Thread] = None
        self._logger = get_logger("thermoseal.trials")

        run_id = self.config.run_id or generate_run_id(self.config.run_id_prefix)
        self.state = TrialRunState(
            run_id=run_id,
            status="IDLE",
            e1_target=self.config.e1_count,
            e2_target=self.config.e2_count,
            boot_id=self.config.boot_id,
            interval_seconds=self.config.interval_seconds,
            devices=[int(d) for d in self.config.devices],
            sockets=list(self.config.sockets),
            schedule_mode=self.config.schedule_mode,
            seed=self.config.seed,
        )
        self._rng = random.Random(self.config.seed)
        self._recorded_valid_frames: Dict[int, bytes] = {}
        self._last_summary: Optional[Dict[str, Any]] = None

    @classmethod
    def recover(
        cls,
        db: DatabaseManager,
        receiver: SerialFrameReceiver,
        run_id: Optional[str] = None,
        simulator: Optional[TSW1Simulator] = None,
        on_progress: Optional[ProgressCallback] = None,
        on_complete: Optional[CompletionCallback] = None,
    ) -> Optional["UnattendedTrialRunner"]:
        """Restore an interrupted/paused attack run from SQLite without double-counting trials."""
        saved = db.load_trial_run(run_id) if run_id else db.get_latest_recoverable_trial_run()
        if saved is None:
            return None

        state = TrialRunState.from_dict(saved)
        logged = db.query_attempted_windows(run_id=state.run_id)
        e1_logged = sum(1 for r in logged if r["event_type"] == "E1")
        e2_logged = sum(1 for r in logged if r["event_type"] == "E2")
        logged_tids = {str(r["trial_id"]) for r in logged}

        # Advance next_seq past any recorded frames for this run's devices
        run_frames = db.query_frames(run_id=state.run_id)
        max_seq = max((int(f["seq"]) for f in run_frames), default=0)

        state.completed_trials = sorted(set(state.completed_trials) | logged_tids)
        state.e1_completed = max(state.e1_completed, e1_logged)
        state.e2_completed = max(state.e2_completed, e2_logged)
        state.next_seq = max(state.next_seq, max_seq + 1, state.e1_completed + state.e2_completed + 1)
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
            boot_id=state.boot_id,
            seed=state.seed,
            synthetic=receiver.verifier.security_config.synthetic_mode,
        )
        runner = cls(
            db=db,
            receiver=receiver,
            config=cfg,
            simulator=simulator,
            on_progress=on_progress,
            on_complete=on_complete,
        )
        runner.state = state
        db.save_trial_run(state.to_dict())
        return runner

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
        """Start (or continue) the unattended E1/E2 attack sequence."""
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
            name=f"AttackRunner-{self.state.run_id}",
        )
        self._thread.start()
        return None

    def pause(self) -> None:
        """Pause after the current trial completes."""
        with self._lock:
            if self.state.status == "RUNNING":
                self._pause_event.clear()
                self.state.status = "PAUSED"
                self.state.updated_at = utc_now_iso()
                self.db.save_trial_run(self.state.to_dict())
        self._emit_progress()

    def resume(self, blocking: bool = False) -> Optional[Dict[str, Any]]:
        """Resume a paused or recovered attack run."""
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
        """Stop execution cleanly and persist checkpoint."""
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
        """Wait for background thread completion."""
        thread = self._thread
        if thread is not None:
            thread.join(timeout=timeout)
        return self._last_summary

    def close(self, timeout: float = 2.0) -> None:
        """Stop runner thread and close any owned simulator resources."""
        self.stop(timeout=timeout)
        if self._owns_simulator:
            self.simulator.close(timeout=timeout)

    def step_once(self) -> Optional[VerificationResult]:
        """Execute one E1 or E2 attack trial through the real receiver & canonical verifier."""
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

            pairs = [(d, s) for d in self.state.devices for s in self.state.sockets]
            step_idx = self.state.e1_completed + self.state.e2_completed
            device_id, socket_id = pairs[step_idx % len(pairs)]
            sensor_id = f"N{device_id:02d}"

            if next_event == "E1":
                result = self._execute_e1_fixed_resistor_trial(
                    device_id=device_id,
                    sensor_id=sensor_id,
                    socket_id=socket_id,
                    trial_id=trial_id,
                    trial_num=trial_num,
                )
                self.state.e1_completed += 1
            else:
                result = self._execute_e2_replay_trial(
                    device_id=device_id,
                    sensor_id=sensor_id,
                    socket_id=socket_id,
                    trial_id=trial_id,
                    trial_num=trial_num,
                )
                self.state.e2_completed += 1

            self.state.completed_trials.append(trial_id)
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

    def _execute_e1_fixed_resistor_trial(
        self,
        *,
        device_id: int,
        sensor_id: str,
        socket_id: str,
        trial_id: str,
        trial_num: int,
    ) -> VerificationResult:
        """E1: Construct a fixed-resistor spoof window, analyze via C ts_analyze, and verify."""
        seq = self._allocate_fresh_seq(device_id)
        challenge = ((self.state.seed or 8200) + seq) & 0xFFFFFFFF
        profile = self._lookup_sensor_profile(device_id)
        frame = self.simulator.build_fixed_resistor_attack_frame(
            device=device_id,
            boot=self.state.boot_id,
            seq=seq,
            challenge=challenge,
            resistor_ohm=profile.baseline_ohm,
            seed=(self.state.seed or 8200) + trial_num,
            synthetic=self.config.synthetic,
            enrollment=(
                (profile.baseline_ohm, profile.gain_ohm_per_mw, profile.tau_s),
                (20.0, 70.0, 1.0),
                4.0,
            ),
        )
        ctx = VerificationContext(
            run_id=self.state.run_id,
            sensor_id=sensor_id,
            socket_id=socket_id,
            session_id=f"{self.state.run_id}-E1",
            reseat_id="RESEAT-ATK",
            cycle_id=trial_num,
            trial_id=trial_id,
            event_type="E1",
            expected_outcome="REJECT",
            expected_challenge=challenge,
        )
        return self.receiver.process_frame_bytes(
            frame,
            expected_device=device_id,
            synthetic=self.config.synthetic,
            context=ctx,
        )

    def _execute_e2_replay_trial(
        self,
        *,
        device_id: int,
        sensor_id: str,
        socket_id: str,
        trial_id: str,
        trial_num: int,
    ) -> VerificationResult:
        """E2: Capture a valid baseline signed frame (kept in separate BASELINE run), then replay it."""
        recorded_frame = self._recorded_valid_frames.get(device_id)
        if recorded_frame is None:
            # Capture one legitimate baseline frame in a separate baseline enrollment/capture run
            seq = self._allocate_fresh_seq(device_id)
            challenge = ((self.state.seed or 8200) + seq) & 0xFFFFFFFF
            profile = self._lookup_sensor_profile(device_id)
            pairs = self.simulator.synthesize_drive_adc_pairs(
                profile.baseline_ohm,
                profile.gain_ohm_per_mw,
                profile.tau_s,
                seed=(self.state.seed or 8200) + device_id,
            )
            recorded_frame = self.simulator.build_signed_frame(
                device=device_id,
                boot=self.state.boot_id,
                seq=seq,
                challenge=challenge,
                pairs=pairs,
                synthetic=self.config.synthetic,
                enrollment=(
                    (profile.baseline_ohm, profile.gain_ohm_per_mw, profile.tau_s),
                    (20.0, 70.0, 1.0),
                    4.0,
                ),
            )
            baseline_ctx = VerificationContext(
                run_id=f"{self.state.run_id}-CAPTURE",
                sensor_id=sensor_id,
                socket_id=socket_id,
                session_id="CAPTURE-BASE",
                reseat_id="RESEAT-0",
                cycle_id=0,
                trial_id=f"CAP-{device_id}",
                event_type="NORMAL",
                expected_outcome="ACCEPT",
                expected_challenge=challenge,
            )
            cap_res = self.receiver.process_frame_bytes(
                recorded_frame,
                expected_device=device_id,
                synthetic=self.config.synthetic,
                context=baseline_ctx,
            )
            if not cap_res.accepted:
                raise RuntimeError(
                    f"Failed to capture valid baseline frame for E2 replay: {cap_res.rejection_reason}"
                )
            self._recorded_valid_frames[device_id] = recorded_frame

        # Now replay the previously captured valid frame under a fresh expected challenge
        fresh_challenge = ((self.state.seed or 8200) + 100000 + trial_num) & 0xFFFFFFFF
        replay_ctx = VerificationContext(
            run_id=self.state.run_id,
            sensor_id=sensor_id,
            socket_id=socket_id,
            session_id=f"{self.state.run_id}-E2",
            reseat_id="RESEAT-ATK",
            cycle_id=trial_num,
            trial_id=trial_id,
            event_type="E2",
            expected_outcome="REJECT",
            expected_challenge=fresh_challenge,
        )
        return self.receiver.process_frame_bytes(
            recorded_frame,
            expected_device=device_id,
            synthetic=self.config.synthetic,
            context=replay_ctx,
        )

    def _allocate_fresh_seq(self, device_id: int) -> int:
        prev = self.receiver.verifier._read_freshness_row(device_id, self.config.synthetic)
        min_next = (prev[1] + 1) if (prev is not None and prev[0] == self.state.boot_id) else 1
        seq = max(self.state.next_seq, min_next)
        self.state.next_seq = seq + 1
        return seq

    @staticmethod
    def _lookup_sensor_profile(device_id: int) -> SensorProfile:
        for p in DEFAULT_PILOT_SENSORS:
            if p.device_id == device_id:
                return p
        return SensorProfile(device_id, f"N{device_id:02d}", 10000.0, 400.0, 4.0)

    def build_completion_summary(self) -> Dict[str, Any]:
        """Build a strict per-run summary including E1/E2 true-reject & false-accept metrics."""
        run_summary = self.db.get_run_summary(run_id=self.state.run_id)
        attack_metrics = compute_attack_metrics(self.db, run_id=self.state.run_id)
        with self._lock:
            return {
                "run_id": self.state.run_id,
                "status": self.state.status,
                "e1_target": self.state.e1_target,
                "e2_target": self.state.e2_target,
                "e1_completed": self.state.e1_completed,
                "e2_completed": self.state.e2_completed,
                "run_summary": run_summary,
                "attack_metrics": attack_metrics,
                "started_at": self.state.started_at,
                "completed_at": self.state.completed_at,
            }

    @staticmethod
    def format_completion_summary(summary: Dict[str, Any]) -> str:
        """Render a human-readable E1/E2 attack run summary."""
        atk = summary["attack_metrics"]
        e1 = atk["E1"]
        e2 = atk["E2"]
        return (
            f"Attack Run Summary [{summary['run_id']}]\n"
            f"  Status          : {summary['status']}\n"
            f"  E1 (Fixed-Res)  : {e1['attempted_count']}/{summary['e1_target']} | "
            f"TrueReject={e1['correctly_rejected_count']} | FalseAccept={e1['incorrectly_accepted_count']} | "
            f"TRR={e1['true_rejection_rate_display']} | FAR={e1['false_acceptance_rate_display']}\n"
            f"  E2 (Replay)     : {e2['attempted_count']}/{summary['e2_target']} | "
            f"TrueReject={e2['correctly_rejected_count']} | FalseAccept={e2['incorrectly_accepted_count']} | "
            f"TRR={e2['true_rejection_rate_display']} | FAR={e2['false_acceptance_rate_display']}\n"
            f"  Started At      : {summary['started_at']}\n"
            f"  Completed At    : {summary['completed_at'] or 'N/A'}"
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
