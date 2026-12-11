"""Thread-safe SQLite persistence layer with explicit transaction safety, migrations, and per-run queries."""

from __future__ import annotations

import csv
import json
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


SCHEMA_VERSION = 2


class DatabaseManager:
    """Manages SQLite schema, migrations, explicit transactions, queries, and CSV exports."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        # isolation_level=None ensures manual BEGIN IMMEDIATE / COMMIT / ROLLBACK never nest
        # inside Python sqlite3 implicit transactions.
        self._conn = sqlite3.connect(
            str(self.db_path),
            check_same_thread=False,
            isolation_level=None,
            timeout=15.0,
        )
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA foreign_keys=ON;")
        self.initialize_and_migrate()

    def _begin_immediate(self) -> None:
        if self._conn.in_transaction:
            self._conn.execute("ROLLBACK")
        self._conn.execute("BEGIN IMMEDIATE")

    def _commit(self) -> None:
        if self._conn.in_transaction:
            self._conn.execute("COMMIT")

    def _rollback(self) -> None:
        if self._conn.in_transaction:
            self._conn.execute("ROLLBACK")

    def _table_columns(self, table_name: str) -> set[str]:
        rows = self._conn.execute(f"PRAGMA table_info({table_name})").fetchall()
        return {str(r[1]) for r in rows}

    def initialize_and_migrate(self) -> None:
        """Create required v2 tables and safely migrate any legacy v1 tables."""
        with self._lock:
            self._begin_immediate()
            try:
                # Detect legacy v1 schema (e.g., frames with sequence_number or rejects without run_id)
                frames_cols = self._table_columns("frames")
                if frames_cols and "frame_id" not in frames_cols:
                    self._conn.execute("DROP TABLE IF EXISTS frames_legacy_v1")
                    self._conn.execute("ALTER TABLE frames RENAME TO frames_legacy_v1")

                rejects_cols = self._table_columns("rejects")
                if rejects_cols and "run_id" not in rejects_cols:
                    self._conn.execute("DROP TABLE IF EXISTS rejects_legacy_v1")
                    self._conn.execute("ALTER TABLE rejects RENAME TO rejects_legacy_v1")

                counters_cols = self._table_columns("counters")
                if counters_cols and "event_type" not in counters_cols:
                    self._conn.execute("DROP TABLE IF EXISTS counters_legacy_v1")
                    self._conn.execute("ALTER TABLE counters RENAME TO counters_legacy_v1")

                self._conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS schema_meta (
                        key TEXT PRIMARY KEY,
                        value TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS frames (
                        frame_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        run_id TEXT NOT NULL,
                        boot_id INTEGER NOT NULL,
                        seq INTEGER NOT NULL,
                        device_id INTEGER NOT NULL,
                        sensor_id TEXT NOT NULL,
                        socket_id TEXT NOT NULL,
                        session_id TEXT NOT NULL,
                        reseat_id TEXT NOT NULL,
                        cycle_id INTEGER,
                        trial_id TEXT NOT NULL,
                        event_type TEXT NOT NULL,
                        challenge_id INTEGER NOT NULL,
                        interval_us INTEGER NOT NULL,
                        baseline_mohm INTEGER NOT NULL,
                        gain_mohm_per_mw INTEGER NOT NULL,
                        tau_ms INTEGER NOT NULL,
                        sample_count INTEGER NOT NULL,
                        flags TEXT NOT NULL,
                        authentication_status TEXT NOT NULL,
                        synthetic INTEGER NOT NULL,
                        is_valid_measurement INTEGER NOT NULL,
                        received_timestamp TEXT NOT NULL,
                        frame_sha256 TEXT NOT NULL,
                        raw_frame_ref TEXT NOT NULL
                    );

                    CREATE INDEX IF NOT EXISTS idx_frames_run_event
                        ON frames (run_id, event_type);
                    CREATE INDEX IF NOT EXISTS idx_frames_sensor_session
                        ON frames (sensor_id, session_id, reseat_id);
                    CREATE INDEX IF NOT EXISTS idx_frames_sha256
                        ON frames (frame_sha256);

                    CREATE TABLE IF NOT EXISTS attempted_windows (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        run_id TEXT NOT NULL,
                        device_id INTEGER,
                        sensor_id TEXT NOT NULL,
                        socket_id TEXT NOT NULL,
                        session_id TEXT NOT NULL,
                        reseat_id TEXT NOT NULL,
                        cycle_id INTEGER,
                        trial_id TEXT NOT NULL,
                        event_type TEXT NOT NULL,
                        expected_outcome TEXT NOT NULL,
                        actual_outcome TEXT NOT NULL,
                        rejection_category TEXT,
                        rejection_reason TEXT,
                        ts_poor_fit INTEGER NOT NULL DEFAULT 0,
                        ts_dropout INTEGER NOT NULL DEFAULT 0,
                        ts_id_mismatch INTEGER NOT NULL DEFAULT 0,
                        accepted INTEGER NOT NULL DEFAULT 0,
                        synthetic INTEGER NOT NULL DEFAULT 1,
                        timestamp TEXT NOT NULL
                    );

                    CREATE INDEX IF NOT EXISTS idx_attempted_run_sensor
                        ON attempted_windows (run_id, sensor_id, event_type);

                    CREATE TABLE IF NOT EXISTS counters (
                        run_id TEXT NOT NULL,
                        event_type TEXT NOT NULL,
                        attempted_count INTEGER NOT NULL DEFAULT 0,
                        accepted_count INTEGER NOT NULL DEFAULT 0,
                        rejected_count INTEGER NOT NULL DEFAULT 0,
                        true_reject_count INTEGER NOT NULL DEFAULT 0,
                        false_accept_count INTEGER NOT NULL DEFAULT 0,
                        PRIMARY KEY (run_id, event_type)
                    );

                    CREATE TABLE IF NOT EXISTS rejects (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        run_id TEXT NOT NULL,
                        device_id INTEGER,
                        sensor_id TEXT NOT NULL,
                        socket_id TEXT NOT NULL,
                        session_id TEXT NOT NULL,
                        reseat_id TEXT NOT NULL,
                        trial_id TEXT NOT NULL,
                        event_type TEXT NOT NULL,
                        rejection_category TEXT NOT NULL,
                        rejection_reason TEXT NOT NULL,
                        raw_frame_ref TEXT NOT NULL,
                        received_timestamp TEXT NOT NULL
                    );

                    CREATE INDEX IF NOT EXISTS idx_rejects_run
                        ON rejects (run_id, event_type);

                    CREATE TABLE IF NOT EXISTS trial_runs (
                        run_id TEXT PRIMARY KEY,
                        status TEXT NOT NULL,
                        e1_target INTEGER NOT NULL,
                        e2_target INTEGER NOT NULL,
                        e1_completed INTEGER NOT NULL DEFAULT 0,
                        e2_completed INTEGER NOT NULL DEFAULT 0,
                        next_seq INTEGER NOT NULL DEFAULT 1,
                        boot_id INTEGER NOT NULL DEFAULT 1,
                        interval_seconds REAL NOT NULL DEFAULT 0.02,
                        devices_json TEXT NOT NULL DEFAULT '[]',
                        sockets_json TEXT NOT NULL DEFAULT '[]',
                        schedule_mode TEXT NOT NULL DEFAULT 'e1_then_e2',
                        seed INTEGER,
                        completed_trials_json TEXT NOT NULL DEFAULT '[]',
                        started_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        completed_at TEXT
                    );
                    """
                )
                # Ensure trial_runs has boot_id if migrated from v1
                tr_cols = self._table_columns("trial_runs")
                if "boot_id" not in tr_cols:
                    self._conn.execute(
                        "ALTER TABLE trial_runs ADD COLUMN boot_id INTEGER NOT NULL DEFAULT 1"
                    )
                self._conn.execute(
                    "INSERT OR REPLACE INTO schema_meta (key, value) VALUES ('schema_version', ?)",
                    (str(SCHEMA_VERSION),),
                )
                self._commit()
            except Exception:
                self._rollback()
                raise

    def close(self) -> None:
        """Close the underlying SQLite connection safely."""
        with self._lock:
            if self._conn is not None:
                self._rollback()
                self._conn.close()
                self._conn = None  # type: ignore[assignment]

    def __enter__(self) -> "DatabaseManager":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def has_frame_sha256(self, frame_sha256: str) -> bool:
        """Return True if a frame digest has already been recorded in `frames`."""
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM frames WHERE frame_sha256 = ? LIMIT 1",
                (frame_sha256,),
            ).fetchone()
            return row is not None

    def has_trial_id(self, run_id: str, trial_id: str) -> bool:
        """Return True if (run_id, trial_id) already exists in attempted_windows."""
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM attempted_windows WHERE run_id = ? AND trial_id = ? LIMIT 1",
                (run_id, trial_id),
            ).fetchone()
            return row is not None

    def insert_frame_record(
        self,
        *,
        run_id: str,
        boot_id: int,
        seq: int,
        device_id: int,
        sensor_id: str,
        socket_id: str,
        session_id: str,
        reseat_id: str,
        cycle_id: Optional[int],
        trial_id: str,
        event_type: str,
        challenge_id: int,
        interval_us: int,
        baseline_mohm: int,
        gain_mohm_per_mw: int,
        tau_ms: int,
        sample_count: int,
        flags: str,
        authentication_status: str,
        synthetic: bool,
        is_valid_measurement: bool,
        received_timestamp: str,
        frame_sha256: str,
        raw_frame_ref: str,
    ) -> int:
        """Insert a cryptographically verified TSW1 frame inside an explicit transaction."""
        with self._lock:
            self._begin_immediate()
            try:
                cur = self._conn.execute(
                    """
                    INSERT INTO frames (
                        run_id, boot_id, seq, device_id, sensor_id, socket_id,
                        session_id, reseat_id, cycle_id, trial_id, event_type,
                        challenge_id, interval_us, baseline_mohm, gain_mohm_per_mw,
                        tau_ms, sample_count, flags, authentication_status,
                        synthetic, is_valid_measurement, received_timestamp,
                        frame_sha256, raw_frame_ref
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        int(boot_id),
                        int(seq),
                        int(device_id),
                        sensor_id,
                        socket_id,
                        session_id,
                        reseat_id,
                        cycle_id,
                        trial_id,
                        event_type,
                        int(challenge_id),
                        int(interval_us),
                        int(baseline_mohm),
                        int(gain_mohm_per_mw),
                        int(tau_ms),
                        int(sample_count),
                        flags,
                        authentication_status,
                        int(bool(synthetic)),
                        int(bool(is_valid_measurement)),
                        received_timestamp,
                        frame_sha256,
                        raw_frame_ref,
                    ),
                )
                frame_id = int(cur.lastrowid)
                self._commit()
                return frame_id
            except Exception:
                self._rollback()
                raise

    def insert_reject_record(
        self,
        *,
        run_id: str,
        device_id: Optional[int],
        sensor_id: str,
        socket_id: str,
        session_id: str,
        reseat_id: str,
        trial_id: str,
        event_type: str,
        rejection_category: str,
        rejection_reason: str,
        raw_frame_ref: str,
        received_timestamp: str,
    ) -> int:
        """Persist a tagged rejection record bound to run, device, socket, and trial."""
        with self._lock:
            self._begin_immediate()
            try:
                cur = self._conn.execute(
                    """
                    INSERT INTO rejects (
                        run_id, device_id, sensor_id, socket_id, session_id,
                        reseat_id, trial_id, event_type, rejection_category,
                        rejection_reason, raw_frame_ref, received_timestamp
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        device_id,
                        sensor_id,
                        socket_id,
                        session_id,
                        reseat_id,
                        trial_id,
                        event_type,
                        rejection_category,
                        rejection_reason,
                        raw_frame_ref,
                        received_timestamp,
                    ),
                )
                reject_id = int(cur.lastrowid)
                self._commit()
                return reject_id
            except Exception:
                self._rollback()
                raise

    def record_attempted_window(
        self,
        *,
        run_id: str,
        device_id: Optional[int],
        sensor_id: str,
        socket_id: str,
        session_id: str,
        reseat_id: str,
        cycle_id: Optional[int],
        trial_id: str,
        event_type: str,
        expected_outcome: str,
        actual_outcome: str,
        rejection_category: Optional[str],
        rejection_reason: Optional[str],
        ts_poor_fit: bool,
        ts_dropout: bool,
        ts_id_mismatch: bool,
        accepted: bool,
        synthetic: bool,
        timestamp: str,
    ) -> int:
        """Record an attempted window and atomically update per-(run_id, event_type) counters."""
        is_true_reject = int(expected_outcome == "REJECT" and actual_outcome == "REJECT")
        is_false_accept = int(expected_outcome == "REJECT" and actual_outcome == "ACCEPT")
        acc_inc = 1 if accepted else 0
        rej_inc = 0 if accepted else 1

        with self._lock:
            self._begin_immediate()
            try:
                cur = self._conn.execute(
                    """
                    INSERT INTO attempted_windows (
                        run_id, device_id, sensor_id, socket_id, session_id, reseat_id,
                        cycle_id, trial_id, event_type, expected_outcome, actual_outcome,
                        rejection_category, rejection_reason, ts_poor_fit, ts_dropout,
                        ts_id_mismatch, accepted, synthetic, timestamp
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        device_id,
                        sensor_id,
                        socket_id,
                        session_id,
                        reseat_id,
                        cycle_id,
                        trial_id,
                        event_type,
                        expected_outcome,
                        actual_outcome,
                        rejection_category,
                        rejection_reason,
                        int(bool(ts_poor_fit)),
                        int(bool(ts_dropout)),
                        int(bool(ts_id_mismatch)),
                        acc_inc,
                        int(bool(synthetic)),
                        timestamp,
                    ),
                )
                row_id = int(cur.lastrowid)
                self._conn.execute(
                    """
                    INSERT INTO counters (
                        run_id, event_type, attempted_count, accepted_count,
                        rejected_count, true_reject_count, false_accept_count
                    ) VALUES (?, ?, 1, ?, ?, ?, ?)
                    ON CONFLICT(run_id, event_type) DO UPDATE SET
                        attempted_count = attempted_count + 1,
                        accepted_count = accepted_count + excluded.accepted_count,
                        rejected_count = rejected_count + excluded.rejected_count,
                        true_reject_count = true_reject_count + excluded.true_reject_count,
                        false_accept_count = false_accept_count + excluded.false_accept_count
                    """,
                    (run_id, event_type, acc_inc, rej_inc, is_true_reject, is_false_accept),
                )
                self._commit()
                return row_id
            except Exception:
                self._rollback()
                raise

    def get_counters(self, run_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Return counter rows filtered strictly by run_id when supplied."""
        with self._lock:
            if run_id:
                rows = self._conn.execute(
                    "SELECT * FROM counters WHERE run_id = ? ORDER BY run_id, event_type",
                    (run_id,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM counters ORDER BY run_id, event_type"
                ).fetchall()
            return [dict(r) for r in rows]

    def get_run_summary(self, run_id: Optional[str] = None) -> Dict[str, Any]:
        """Return per-run (or overall if run_id=None) summary without leaking other runs' rejects."""
        with self._lock:
            if run_id:
                c_rows = self._conn.execute(
                    "SELECT * FROM counters WHERE run_id = ?", (run_id,)
                ).fetchall()
                rej_row = self._conn.execute(
                    "SELECT COUNT(*) AS cnt FROM rejects WHERE run_id = ?", (run_id,)
                ).fetchone()
                frm_row = self._conn.execute(
                    "SELECT COUNT(*) AS cnt FROM frames WHERE run_id = ?", (run_id,)
                ).fetchone()
            else:
                c_rows = self._conn.execute("SELECT * FROM counters").fetchall()
                rej_row = self._conn.execute("SELECT COUNT(*) AS cnt FROM rejects").fetchone()
                frm_row = self._conn.execute("SELECT COUNT(*) AS cnt FROM frames").fetchone()

            by_event: Dict[str, Dict[str, int]] = {}
            total_attempted = 0
            total_accepted = 0
            total_rejected = 0
            for r in c_rows:
                evt = str(r["event_type"])
                entry = by_event.setdefault(
                    evt,
                    {
                        "attempted_count": 0,
                        "accepted_count": 0,
                        "rejected_count": 0,
                        "true_reject_count": 0,
                        "false_accept_count": 0,
                    },
                )
                entry["attempted_count"] += int(r["attempted_count"])
                entry["accepted_count"] += int(r["accepted_count"])
                entry["rejected_count"] += int(r["rejected_count"])
                entry["true_reject_count"] += int(r["true_reject_count"])
                entry["false_accept_count"] += int(r["false_accept_count"])
                total_attempted += int(r["attempted_count"])
                total_accepted += int(r["accepted_count"])
                total_rejected += int(r["rejected_count"])

            return {
                "run_id": run_id or "ALL",
                "attempted": total_attempted,
                "accepted": total_accepted,
                "rejected": int(rej_row["cnt"]),
                "counter_rejected": total_rejected,
                "frames_stored": int(frm_row["cnt"]),
                "E1": by_event.get("E1", {}).get("attempted_count", 0),
                "E2": by_event.get("E2", {}).get("attempted_count", 0),
                "by_event": by_event,
            }

    def query_frames(
        self,
        *,
        run_id: Optional[str] = None,
        event_type: Optional[str] = None,
        socket_id: Optional[str] = None,
        sensor_id: Optional[str] = None,
        include_synthetic: bool = True,
        valid_only: bool = False,
        search: Optional[str] = None,
        limit: Optional[int] = None,
        order_desc: bool = False,
    ) -> List[Dict[str, Any]]:
        """Query authenticated frames with strict run_id, origin, and validity filters."""
        clauses: List[str] = []
        params: List[Any] = []

        if run_id:
            clauses.append("run_id = ?")
            params.append(run_id)
        if event_type:
            clauses.append("event_type = ?")
            params.append(event_type)
        if socket_id:
            clauses.append("socket_id = ?")
            params.append(socket_id)
        if sensor_id:
            clauses.append("sensor_id = ?")
            params.append(sensor_id)
        if not include_synthetic:
            clauses.append("synthetic = 0")
        if valid_only:
            clauses.append("is_valid_measurement = 1")
        if search:
            like = f"%{search}%"
            clauses.append(
                "(run_id LIKE ? OR event_type LIKE ? OR socket_id LIKE ? OR "
                "sensor_id LIKE ? OR trial_id LIKE ? OR flags LIKE ?)"
            )
            params.extend([like] * 6)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        order = "DESC" if order_desc else "ASC"
        limit_sql = "LIMIT ?" if limit is not None else ""
        if limit is not None:
            params.append(int(limit))

        sql = f"SELECT * FROM frames {where} ORDER BY frame_id {order} {limit_sql}"
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def query_attempted_windows(
        self,
        *,
        run_id: Optional[str] = None,
        event_type: Optional[str] = None,
        socket_id: Optional[str] = None,
        sensor_id: Optional[str] = None,
        include_synthetic: bool = True,
        order_desc: bool = False,
    ) -> List[Dict[str, Any]]:
        """Query attempted_windows with run, event, sensor, socket, and origin filters."""
        clauses: List[str] = []
        params: List[Any] = []
        if run_id:
            clauses.append("run_id = ?")
            params.append(run_id)
        if event_type:
            clauses.append("event_type = ?")
            params.append(event_type)
        if socket_id:
            clauses.append("socket_id = ?")
            params.append(socket_id)
        if sensor_id:
            clauses.append("sensor_id = ?")
            params.append(sensor_id)
        if not include_synthetic:
            clauses.append("synthetic = 0")

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        order = "DESC" if order_desc else "ASC"
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM attempted_windows {where} ORDER BY id {order}",
                params,
            ).fetchall()
            return [dict(r) for r in rows]

    def query_rejects(
        self,
        *,
        run_id: Optional[str] = None,
        event_type: Optional[str] = None,
        search: Optional[str] = None,
        limit: Optional[int] = None,
        order_desc: bool = False,
    ) -> List[Dict[str, Any]]:
        """Query rejected records filtered by run_id, event_type, and substring search."""
        clauses: List[str] = []
        params: List[Any] = []
        if run_id:
            clauses.append("run_id = ?")
            params.append(run_id)
        if event_type:
            clauses.append("event_type = ?")
            params.append(event_type)
        if search:
            like = f"%{search}%"
            clauses.append(
                "(run_id LIKE ? OR sensor_id LIKE ? OR socket_id LIKE ? OR "
                "rejection_category LIKE ? OR rejection_reason LIKE ? OR raw_frame_ref LIKE ?)"
            )
            params.extend([like] * 6)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        order = "DESC" if order_desc else "ASC"
        limit_sql = "LIMIT ?" if limit is not None else ""
        if limit is not None:
            params.append(int(limit))

        sql = f"SELECT * FROM rejects {where} ORDER BY id {order} {limit_sql}"
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def get_distinct_values(self, column: str, table: str = "frames") -> List[str]:
        """Return sorted distinct values for allowlisted columns."""
        allowed_tables = {"frames", "attempted_windows", "rejects"}
        allowed_cols = {"run_id", "event_type", "socket_id", "sensor_id"}
        if table not in allowed_tables or column not in allowed_cols:
            raise ValueError(f"Unsupported table/column: {table}.{column}")
        with self._lock:
            rows = self._conn.execute(
                f"SELECT DISTINCT {column} FROM {table} ORDER BY {column} ASC"
            ).fetchall()
            return [str(r[0]) for r in rows if r[0] is not None]

    def export_frames_csv(self, output_path: Path | str, **filters: Any) -> int:
        """Export matching frames to CSV."""
        rows = self.query_frames(**filters)
        fieldnames = [
            "frame_id",
            "run_id",
            "boot_id",
            "seq",
            "device_id",
            "sensor_id",
            "socket_id",
            "session_id",
            "reseat_id",
            "cycle_id",
            "trial_id",
            "event_type",
            "challenge_id",
            "interval_us",
            "baseline_mohm",
            "gain_mohm_per_mw",
            "tau_ms",
            "sample_count",
            "flags",
            "authentication_status",
            "synthetic",
            "is_valid_measurement",
            "received_timestamp",
            "frame_sha256",
            "raw_frame_ref",
        ]
        return self._write_csv(output_path, fieldnames, rows)

    def export_rejects_csv(self, output_path: Path | str, **filters: Any) -> int:
        """Export matching tagged rejects to CSV."""
        rows = self.query_rejects(**filters)
        fieldnames = [
            "id",
            "run_id",
            "device_id",
            "sensor_id",
            "socket_id",
            "session_id",
            "reseat_id",
            "trial_id",
            "event_type",
            "rejection_category",
            "rejection_reason",
            "raw_frame_ref",
            "received_timestamp",
        ]
        return self._write_csv(output_path, fieldnames, rows)

    def export_attempted_windows_csv(self, output_path: Path | str, **filters: Any) -> int:
        """Export attempted_windows audit log to CSV."""
        rows = self.query_attempted_windows(**filters)
        fieldnames = [
            "id",
            "run_id",
            "device_id",
            "sensor_id",
            "socket_id",
            "session_id",
            "reseat_id",
            "cycle_id",
            "trial_id",
            "event_type",
            "expected_outcome",
            "actual_outcome",
            "rejection_category",
            "rejection_reason",
            "ts_poor_fit",
            "ts_dropout",
            "ts_id_mismatch",
            "accepted",
            "synthetic",
            "timestamp",
        ]
        return self._write_csv(output_path, fieldnames, rows)

    @staticmethod
    def _write_csv(
        output_path: Path | str,
        fieldnames: Iterable[str],
        rows: List[Dict[str, Any]],
    ) -> int:
        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(fieldnames), extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        return len(rows)

    def save_trial_run(self, state: Dict[str, Any]) -> None:
        """Upsert persistent unattended trial run progress atomically."""
        with self._lock:
            self._begin_immediate()
            try:
                self._conn.execute(
                    """
                    INSERT INTO trial_runs (
                        run_id, status, e1_target, e2_target, e1_completed, e2_completed,
                        next_seq, boot_id, interval_seconds, devices_json, sockets_json,
                        schedule_mode, seed, completed_trials_json,
                        started_at, updated_at, completed_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(run_id) DO UPDATE SET
                        status = excluded.status,
                        e1_target = excluded.e1_target,
                        e2_target = excluded.e2_target,
                        e1_completed = excluded.e1_completed,
                        e2_completed = excluded.e2_completed,
                        next_seq = excluded.next_seq,
                        boot_id = excluded.boot_id,
                        interval_seconds = excluded.interval_seconds,
                        devices_json = excluded.devices_json,
                        sockets_json = excluded.sockets_json,
                        schedule_mode = excluded.schedule_mode,
                        seed = excluded.seed,
                        completed_trials_json = excluded.completed_trials_json,
                        updated_at = excluded.updated_at,
                        completed_at = excluded.completed_at
                    """,
                    (
                        state["run_id"],
                        state["status"],
                        int(state["e1_target"]),
                        int(state["e2_target"]),
                        int(state["e1_completed"]),
                        int(state["e2_completed"]),
                        int(state["next_seq"]),
                        int(state.get("boot_id", 1)),
                        float(state["interval_seconds"]),
                        json.dumps(list(state.get("devices", []))),
                        json.dumps(list(state.get("sockets", []))),
                        state.get("schedule_mode", "e1_then_e2"),
                        state.get("seed"),
                        json.dumps(list(state.get("completed_trials", []))),
                        state["started_at"],
                        state["updated_at"],
                        state.get("completed_at"),
                    ),
                )
                self._commit()
            except Exception:
                self._rollback()
                raise

    def load_trial_run(self, run_id: str) -> Optional[Dict[str, Any]]:
        """Load persisted trial run state by run_id."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM trial_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            return self._row_to_trial_state(row) if row else None

    def get_latest_recoverable_trial_run(self) -> Optional[Dict[str, Any]]:
        """Return the most recently updated non-completed trial run, if any."""
        with self._lock:
            row = self._conn.execute(
                """
                SELECT * FROM trial_runs
                WHERE status IN ('RUNNING', 'PAUSED', 'STOPPED')
                ORDER BY updated_at DESC
                LIMIT 1
                """
            ).fetchone()
            return self._row_to_trial_state(row) if row else None

    def list_trial_runs(self) -> List[Dict[str, Any]]:
        """Return all persisted trial runs ordered most recent first."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM trial_runs ORDER BY updated_at DESC"
            ).fetchall()
            return [self._row_to_trial_state(r) for r in rows]

    @staticmethod
    def _row_to_trial_state(row: sqlite3.Row) -> Dict[str, Any]:
        return {
            "run_id": row["run_id"],
            "status": row["status"],
            "e1_target": int(row["e1_target"]),
            "e2_target": int(row["e2_target"]),
            "e1_completed": int(row["e1_completed"]),
            "e2_completed": int(row["e2_completed"]),
            "next_seq": int(row["next_seq"]),
            "boot_id": int(row["boot_id"]),
            "interval_seconds": float(row["interval_seconds"]),
            "devices": json.loads(row["devices_json"]),
            "sockets": json.loads(row["sockets_json"]),
            "schedule_mode": row["schedule_mode"],
            "seed": row["seed"],
            "completed_trials": json.loads(row["completed_trials_json"]),
            "started_at": row["started_at"],
            "updated_at": row["updated_at"],
            "completed_at": row["completed_at"],
        }
