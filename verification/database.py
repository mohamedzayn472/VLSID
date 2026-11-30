"""Thread-safe SQLite persistence layer for frames, rejects, counters, and trial state."""

from __future__ import annotations

import csv
import json
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


class DatabaseManager:
    """Manages SQLite schema, transactions, queries, and CSV exports."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA foreign_keys=ON;")
        self.initialize_schema()

    def initialize_schema(self) -> None:
        """Create required SQLite tables and indexes if they do not exist."""
        with self._lock:
            cur = self._conn.cursor()
            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS frames (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    received_timestamp TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    sequence_number INTEGER NOT NULL,
                    event TEXT NOT NULL,
                    socket_id TEXT NOT NULL,
                    trial_id TEXT NOT NULL,
                    device_id TEXT NOT NULL,
                    measurement_value REAL NOT NULL,
                    raw_frame TEXT NOT NULL,
                    UNIQUE (run_id, sequence_number)
                );

                CREATE INDEX IF NOT EXISTS idx_frames_run_event
                    ON frames (run_id, event);
                CREATE INDEX IF NOT EXISTS idx_frames_socket_device
                    ON frames (socket_id, device_id);
                CREATE INDEX IF NOT EXISTS idx_frames_run_trial
                    ON frames (run_id, trial_id);

                CREATE TABLE IF NOT EXISTS rejects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    received_timestamp TEXT NOT NULL,
                    raw_frame TEXT NOT NULL,
                    rejection_reason TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_rejects_ts
                    ON rejects (received_timestamp);

                CREATE TABLE IF NOT EXISTS counters (
                    run_id TEXT NOT NULL,
                    event TEXT NOT NULL,
                    accepted_count INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (run_id, event)
                );

                CREATE TABLE IF NOT EXISTS trial_runs (
                    run_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    e1_target INTEGER NOT NULL,
                    e2_target INTEGER NOT NULL,
                    e1_completed INTEGER NOT NULL DEFAULT 0,
                    e2_completed INTEGER NOT NULL DEFAULT 0,
                    next_seq INTEGER NOT NULL DEFAULT 1,
                    interval_seconds REAL NOT NULL DEFAULT 0.05,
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
            self._conn.commit()

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None  # type: ignore[assignment]

    def __enter__(self) -> "DatabaseManager":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def has_sequence(self, run_id: str, sequence_number: int) -> bool:
        """Return True if (run_id, sequence_number) already exists in frames."""
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM frames WHERE run_id = ? AND sequence_number = ? LIMIT 1",
                (run_id, sequence_number),
            ).fetchone()
            return row is not None

    def has_trial_id(self, run_id: str, trial_id: str) -> bool:
        """Return True if (run_id, trial_id) already exists in frames."""
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM frames WHERE run_id = ? AND trial_id = ? LIMIT 1",
                (run_id, trial_id),
            ).fetchone()
            return row is not None

    def insert_accepted_frame(
        self,
        *,
        received_timestamp: str,
        run_id: str,
        sequence_number: int,
        event: str,
        socket_id: str,
        trial_id: str,
        device_id: str,
        measurement_value: float,
        raw_frame: str,
    ) -> int:
        """Persist an accepted frame and atomically increment the (run_id, event) counter."""
        with self._lock:
            cur = self._conn.cursor()
            try:
                cur.execute("BEGIN IMMEDIATE")
                cur.execute(
                    """
                    INSERT INTO frames (
                        received_timestamp, run_id, sequence_number, event,
                        socket_id, trial_id, device_id, measurement_value, raw_frame
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        received_timestamp,
                        run_id,
                        sequence_number,
                        event,
                        socket_id,
                        trial_id,
                        device_id,
                        measurement_value,
                        raw_frame,
                    ),
                )
                frame_id = int(cur.lastrowid)
                cur.execute(
                    """
                    INSERT INTO counters (run_id, event, accepted_count)
                    VALUES (?, ?, 1)
                    ON CONFLICT(run_id, event) DO UPDATE
                    SET accepted_count = accepted_count + 1
                    """,
                    (run_id, event),
                )
                self._conn.commit()
                return frame_id
            except Exception:
                self._conn.rollback()
                raise

    def insert_reject(
        self,
        *,
        received_timestamp: str,
        raw_frame: str,
        rejection_reason: str,
    ) -> int:
        """Persist a rejected frame and its rejection reason."""
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO rejects (received_timestamp, raw_frame, rejection_reason)
                VALUES (?, ?, ?)
                """,
                (received_timestamp, raw_frame, rejection_reason),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def get_counters(self, run_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Return counter rows, optionally filtered by run_id."""
        with self._lock:
            if run_id:
                rows = self._conn.execute(
                    "SELECT run_id, event, accepted_count FROM counters WHERE run_id = ? ORDER BY run_id, event",
                    (run_id,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT run_id, event, accepted_count FROM counters ORDER BY run_id, event"
                ).fetchall()
            return [dict(r) for r in rows]

    def get_counts_summary(self, run_id: Optional[str] = None) -> Dict[str, int]:
        """Return aggregate accepted, rejected, E1, and E2 counts."""
        with self._lock:
            if run_id:
                acc_row = self._conn.execute(
                    "SELECT COUNT(*) AS cnt FROM frames WHERE run_id = ?",
                    (run_id,),
                ).fetchone()
                e1_row = self._conn.execute(
                    "SELECT COALESCE(SUM(accepted_count), 0) AS cnt FROM counters WHERE run_id = ? AND event = 'E1'",
                    (run_id,),
                ).fetchone()
                e2_row = self._conn.execute(
                    "SELECT COALESCE(SUM(accepted_count), 0) AS cnt FROM counters WHERE run_id = ? AND event = 'E2'",
                    (run_id,),
                ).fetchone()
            else:
                acc_row = self._conn.execute("SELECT COUNT(*) AS cnt FROM frames").fetchone()
                e1_row = self._conn.execute(
                    "SELECT COALESCE(SUM(accepted_count), 0) AS cnt FROM counters WHERE event = 'E1'"
                ).fetchone()
                e2_row = self._conn.execute(
                    "SELECT COALESCE(SUM(accepted_count), 0) AS cnt FROM counters WHERE event = 'E2'"
                ).fetchone()

            rej_row = self._conn.execute("SELECT COUNT(*) AS cnt FROM rejects").fetchone()
            return {
                "accepted": int(acc_row["cnt"]),
                "rejected": int(rej_row["cnt"]),
                "E1": int(e1_row["cnt"]),
                "E2": int(e2_row["cnt"]),
            }

    def query_frames(
        self,
        *,
        run_id: Optional[str] = None,
        event: Optional[str] = None,
        socket_id: Optional[str] = None,
        device_id: Optional[str] = None,
        search: Optional[str] = None,
        limit: Optional[int] = None,
        order_desc: bool = False,
    ) -> List[Dict[str, Any]]:
        """Query frames with optional exact filters and substring search."""
        clauses: List[str] = []
        params: List[Any] = []

        if run_id:
            clauses.append("run_id = ?")
            params.append(run_id)
        if event:
            clauses.append("event = ?")
            params.append(event)
        if socket_id:
            clauses.append("socket_id = ?")
            params.append(socket_id)
        if device_id:
            clauses.append("device_id = ?")
            params.append(device_id)
        if search:
            like = f"%{search}%"
            clauses.append(
                "(run_id LIKE ? OR event LIKE ? OR socket_id LIKE ? OR trial_id LIKE ? OR device_id LIKE ? OR raw_frame LIKE ?)"
            )
            params.extend([like] * 6)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        order = "DESC" if order_desc else "ASC"
        limit_sql = "LIMIT ?" if limit is not None else ""
        if limit is not None:
            params.append(int(limit))

        sql = (
            "SELECT id, received_timestamp, run_id, sequence_number, event, "
            "socket_id, trial_id, device_id, measurement_value, raw_frame "
            f"FROM frames {where} ORDER BY id {order} {limit_sql}"
        )
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def query_rejects(
        self,
        *,
        search: Optional[str] = None,
        limit: Optional[int] = None,
        order_desc: bool = False,
    ) -> List[Dict[str, Any]]:
        """Query rejected frames with optional substring filter."""
        clauses: List[str] = []
        params: List[Any] = []
        if search:
            like = f"%{search}%"
            clauses.append("(raw_frame LIKE ? OR rejection_reason LIKE ?)")
            params.extend([like, like])

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        order = "DESC" if order_desc else "ASC"
        limit_sql = "LIMIT ?" if limit is not None else ""
        if limit is not None:
            params.append(int(limit))

        sql = (
            "SELECT id, received_timestamp, raw_frame, rejection_reason "
            f"FROM rejects {where} ORDER BY id {order} {limit_sql}"
        )
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def get_distinct_values(self, column: str) -> List[str]:
        """Return sorted distinct values for an allowlisted frames column."""
        allowed = {"run_id", "event", "socket_id", "device_id"}
        if column not in allowed:
            raise ValueError(f"Unsupported column: {column}")
        with self._lock:
            rows = self._conn.execute(
                f"SELECT DISTINCT {column} FROM frames ORDER BY {column} ASC"
            ).fetchall()
            return [str(r[0]) for r in rows]

    def export_frames_csv(self, output_path: Path | str, **filters: Any) -> int:
        """Export matching frames to CSV and return exported row count."""
        rows = self.query_frames(**filters)
        fieldnames = [
            "id",
            "received_timestamp",
            "run_id",
            "sequence_number",
            "event",
            "socket_id",
            "trial_id",
            "device_id",
            "measurement_value",
            "raw_frame",
        ]
        return self._write_csv(output_path, fieldnames, rows)

    def export_rejects_csv(self, output_path: Path | str, **filters: Any) -> int:
        """Export matching rejects to CSV and return exported row count."""
        rows = self.query_rejects(**filters)
        fieldnames = ["id", "received_timestamp", "raw_frame", "rejection_reason"]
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
            writer = csv.DictWriter(fh, fieldnames=list(fieldnames))
            writer.writeheader()
            writer.writerows(rows)
        return len(rows)

    def save_trial_run(self, state: Dict[str, Any]) -> None:
        """Upsert persistent unattended trial run progress."""
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO trial_runs (
                    run_id, status, e1_target, e2_target, e1_completed, e2_completed,
                    next_seq, interval_seconds, devices_json, sockets_json,
                    schedule_mode, seed, completed_trials_json,
                    started_at, updated_at, completed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                    status = excluded.status,
                    e1_target = excluded.e1_target,
                    e2_target = excluded.e2_target,
                    e1_completed = excluded.e1_completed,
                    e2_completed = excluded.e2_completed,
                    next_seq = excluded.next_seq,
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
            self._conn.commit()

    def load_trial_run(self, run_id: str) -> Optional[Dict[str, Any]]:
        """Load persisted trial run state by run_id, or None if not found."""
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
