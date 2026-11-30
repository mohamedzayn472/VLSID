"""Frame verification and SQLite logging for incoming serial frames."""

from __future__ import annotations

import math
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from database import DatabaseManager
from logger import get_logger
from protocol import FrameProtocol, ParsedFrame, ProtocolError


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


@dataclass
class VerificationResult:
    """Outcome of verifying and persisting a single raw frame."""

    accepted: bool
    received_timestamp: str
    raw_frame: str
    frame: Optional[ParsedFrame] = None
    rejection_reason: Optional[str] = None
    frame_id: Optional[int] = None
    reject_id: Optional[int] = None
    is_duplicate: bool = False
    is_malformed: bool = False


class FrameVerifier:
    """Validates serial frames against protocol/semantic rules and logs to SQLite."""

    def __init__(
        self,
        db: DatabaseManager,
        protocol: Optional[FrameProtocol] = None,
        reject_duplicate_trial_id: bool = False,
    ) -> None:
        self.db = db
        self.protocol = protocol or FrameProtocol()
        self.reject_duplicate_trial_id = reject_duplicate_trial_id
        self._lock = threading.RLock()
        self._logger = get_logger("v.verifier")

    def verify_and_log(
        self,
        raw_frame: str,
        received_timestamp: Optional[str] = None,
    ) -> VerificationResult:
        """Validate a raw frame and write it to either `frames` (+`counters`) or `rejects`."""
        ts = received_timestamp or utc_now_iso()
        raw_str = raw_frame if isinstance(raw_frame, str) else repr(raw_frame)

        try:
            parsed = self.protocol.decode(raw_str)
        except ProtocolError as exc:
            return self._record_reject(
                ts=ts,
                raw_frame=raw_str.strip(),
                reason=f"Protocol error: {exc}",
                is_malformed=True,
            )

        validation_error = self._validate_semantics(parsed)
        if validation_error is not None:
            return self._record_reject(
                ts=ts,
                raw_frame=parsed.raw_frame,
                reason=validation_error,
                is_malformed=True,
            )

        run_id = parsed.run_id.strip()
        seq = int(parsed.seq)
        event = parsed.event.strip()
        socket_id = parsed.socket_id.strip()
        trial_id = parsed.trial_id.strip()
        device_id = parsed.device_id.strip()
        value = float(parsed.value)

        normalized = ParsedFrame(
            run_id=run_id,
            seq=seq,
            event=event,
            socket_id=socket_id,
            trial_id=trial_id,
            device_id=device_id,
            value=value,
            raw_frame=parsed.raw_frame,
            extra=parsed.extra,
        )

        with self._lock:
            if self.db.has_sequence(run_id, seq):
                return self._record_reject(
                    ts=ts,
                    raw_frame=parsed.raw_frame,
                    reason=f"Duplicate sequence number {seq} for run_id {run_id}",
                    is_duplicate=True,
                )

            if self.reject_duplicate_trial_id and self.db.has_trial_id(run_id, trial_id):
                return self._record_reject(
                    ts=ts,
                    raw_frame=parsed.raw_frame,
                    reason=f"Duplicate trial_id {trial_id} for run_id {run_id}",
                    is_duplicate=True,
                )

            try:
                frame_id = self.db.insert_accepted_frame(
                    received_timestamp=ts,
                    run_id=run_id,
                    sequence_number=seq,
                    event=event,
                    socket_id=socket_id,
                    trial_id=trial_id,
                    device_id=device_id,
                    measurement_value=value,
                    raw_frame=parsed.raw_frame,
                )
            except sqlite3.IntegrityError:
                return self._record_reject(
                    ts=ts,
                    raw_frame=parsed.raw_frame,
                    reason=f"Duplicate sequence number {seq} for run_id {run_id}",
                    is_duplicate=True,
                )

        return VerificationResult(
            accepted=True,
            received_timestamp=ts,
            raw_frame=parsed.raw_frame,
            frame=normalized,
            frame_id=frame_id,
        )

    def _validate_semantics(self, frame: ParsedFrame) -> Optional[str]:
        for name in ("run_id", "event", "socket_id", "trial_id", "device_id"):
            val = getattr(frame, name)
            if not isinstance(val, str) or not val.strip():
                return f"Invalid or empty string field '{name}': {val!r}"

        valid_events = self.protocol.config.valid_events
        if frame.event.strip() not in valid_events:
            return f"Invalid event type {frame.event!r}; expected one of {valid_events}"

        seq = frame.seq
        if isinstance(seq, bool) or not isinstance(seq, int):
            return f"Invalid sequence number type for 'seq': {seq!r}"
        if seq < 0:
            return f"Negative sequence number 'seq': {seq}"

        val = frame.value
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            return f"Non-numeric measurement 'value': {val!r}"
        if not math.isfinite(float(val)):
            return f"Non-finite measurement 'value': {val!r}"

        return None

    def _record_reject(
        self,
        *,
        ts: str,
        raw_frame: str,
        reason: str,
        is_duplicate: bool = False,
        is_malformed: bool = False,
    ) -> VerificationResult:
        reject_id = self.db.insert_reject(
            received_timestamp=ts,
            raw_frame=raw_frame,
            rejection_reason=reason,
        )
        self._logger.debug("Rejected frame (%s): %s", reason, raw_frame)
        return VerificationResult(
            accepted=False,
            received_timestamp=ts,
            raw_frame=raw_frame,
            rejection_reason=reason,
            reject_id=reject_id,
            is_duplicate=is_duplicate,
            is_malformed=is_malformed,
        )
