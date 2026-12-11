"""Canonical TSW1 cryptographic frame verifier wrapper and categorized SQLite logger."""

from __future__ import annotations

import hashlib
import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import SecurityConfig
from .database import DatabaseManager
from .logger import get_logger
from .protocol import (
    FLAGS,
    HEADER,
    PAIR,
    PUBLIC_FIXTURE_KEY,
    TSW1Protocol,
    TransportError,
    canonical_verify,
)


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


# Standardized rejection categories required by ThermoSeal verification policy
AUTH_FAILURE = "authentication_failure"
SECURITY_CONFIG_FAILURE = "security_config_failure"
FRESHNESS_FAILURE = "freshness_failure"
REPLAY_FAILURE = "replay_failure"
CHALLENGE_FAILURE = "challenge_failure"
PROTOCOL_FAILURE = "protocol_failure"
QUALITY_FAILURE = "measurement_quality_failure"


@dataclass
class VerificationContext:
    """Experimental metadata associated with an incoming TSW1 frame."""

    run_id: str = "UNASSIGNED"
    sensor_id: Optional[str] = None
    socket_id: str = "UNKNOWN"
    session_id: str = "SESSION-1"
    reseat_id: str = "RESEAT-0"
    cycle_id: Optional[int] = None
    trial_id: Optional[str] = None
    event_type: str = "NORMAL"  # NORMAL, ENROLL, E1, E2
    expected_outcome: str = "ACCEPT"  # ACCEPT or REJECT
    expected_challenge: Optional[int] = None


@dataclass
class VerificationResult:
    """Full outcome of verifying a TSW1 frame through the canonical verifier."""

    accepted: bool
    received_timestamp: str
    run_id: str
    device_id: Optional[int]
    sensor_id: str
    socket_id: str
    session_id: str
    reseat_id: str
    trial_id: str
    event_type: str
    boot_id: Optional[int] = None
    seq: Optional[int] = None
    challenge_id: Optional[int] = None
    baseline_mohm: Optional[int] = None
    gain_mohm_per_mw: Optional[int] = None
    tau_ms: Optional[int] = None
    flags: List[str] = field(default_factory=list)
    synthetic: bool = False
    authentication_status: str = "UNVERIFIED"
    rejection_category: Optional[str] = None
    rejection_reason: Optional[str] = None
    frame_sha256: str = ""
    frame_db_id: Optional[int] = None
    reject_db_id: Optional[int] = None
    poor_fit: bool = False
    dropout: bool = False
    id_mismatch: bool = False
    drift: bool = False
    unenrolled: bool = False
    is_valid_measurement: bool = False


class TSW1Verifier:
    """Wraps thermoseal/host/verifier.verify() with key safety, categories, and SQLite logging."""

    def __init__(
        self,
        db: DatabaseManager,
        freshness_db_path: Path | str,
        security_config: Optional[SecurityConfig] = None,
        protocol: Optional[TSW1Protocol] = None,
    ) -> None:
        self.db = db
        self.freshness_db_path = Path(freshness_db_path)
        self.freshness_db_path.parent.mkdir(parents=True, exist_ok=True)
        self.security_config = security_config or SecurityConfig()
        self.protocol = protocol or TSW1Protocol()
        self._lock = threading.RLock()
        self._logger = get_logger("thermoseal.verifier")

    def verify_bytes(
        self,
        frame_bytes: bytes,
        *,
        expected_device: Optional[int] = None,
        key: Optional[bytes] = None,
        synthetic: Optional[bool] = None,
        context: Optional[VerificationContext] = None,
        received_timestamp: Optional[str] = None,
    ) -> VerificationResult:
        """Verify raw TSW1 bytes via canonical verify(), classify failures, and persist to SQLite."""
        ts = received_timestamp or utc_now_iso()
        ctx = context or VerificationContext()
        is_synthetic = self.security_config.synthetic_mode if synthetic is None else bool(synthetic)
        raw_bytes = bytes(frame_bytes)
        frame_sha256 = hashlib.sha256(raw_bytes).hexdigest() if raw_bytes else ""
        raw_ref = f"sha256:{frame_sha256}" if frame_sha256 else "empty"

        # Peek only minimal header metadata for tagged error attribution if frame fails early
        peek_dev, peek_boot, peek_seq, peek_chal = self._peek_header_ids(raw_bytes)
        target_device = expected_device if expected_device is not None else peek_dev
        sensor_label = ctx.sensor_id or (
            f"DEV-{target_device}" if target_device is not None else "UNKNOWN"
        )
        trial_label = ctx.trial_id or (
            f"{ctx.event_type}-{peek_seq}" if peek_seq is not None else "UNTRACKED"
        )

        # 1. Key resolution & security config validation (never logs secret key material)
        sec_cfg = SecurityConfig(
            synthetic_mode=is_synthetic,
            key_env_var=self.security_config.key_env_var,
            key_file=self.security_config.key_file,
            allow_fixture_key_in_synthetic=self.security_config.allow_fixture_key_in_synthetic,
        )
        try:
            resolved_key = sec_cfg.resolve_key_bytes(explicit_key=key)
        except ValueError as exc:
            return self._persist_rejection(
                ts=ts,
                ctx=ctx,
                device_id=target_device,
                sensor_id=sensor_label,
                trial_id=trial_label,
                boot_id=peek_boot,
                seq=peek_seq,
                challenge_id=peek_chal,
                synthetic=is_synthetic,
                auth_status="REJECTED",
                category=SECURITY_CONFIG_FAILURE,
                reason=str(exc),
                frame_sha256=frame_sha256,
                raw_ref=raw_ref,
            )

        if target_device is None:
            return self._persist_rejection(
                ts=ts,
                ctx=ctx,
                device_id=None,
                sensor_id=sensor_label,
                trial_id=trial_label,
                boot_id=None,
                seq=None,
                challenge_id=None,
                synthetic=is_synthetic,
                auth_status="REJECTED",
                category=PROTOCOL_FAILURE,
                reason="Frame too short to determine device ID",
                frame_sha256=frame_sha256,
                raw_ref=raw_ref,
            )

        with self._lock:
            # Snapshot prior freshness state so we can distinguish replay vs rollback and
            # avoid committing freshness if an explicit expected_challenge check fails.
            prev_freshness = self._read_freshness_row(target_device, is_synthetic)
            already_seen_digest = bool(frame_sha256) and self.db.has_frame_sha256(frame_sha256)

            try:
                verified = canonical_verify(
                    raw_bytes,
                    resolved_key,
                    target_device,
                    self.freshness_db_path,
                    synthetic=is_synthetic,
                )
            except ValueError as exc:
                category = self._classify_canonical_error(
                    str(exc),
                    already_seen_digest=already_seen_digest,
                    prev_freshness=prev_freshness,
                    peek_boot=peek_boot,
                    peek_seq=peek_seq,
                )
                return self._persist_rejection(
                    ts=ts,
                    ctx=ctx,
                    device_id=target_device,
                    sensor_id=sensor_label,
                    trial_id=trial_label,
                    boot_id=peek_boot,
                    seq=peek_seq,
                    challenge_id=peek_chal,
                    synthetic=is_synthetic,
                    auth_status="REJECTED",
                    category=category,
                    reason=str(exc),
                    frame_sha256=frame_sha256,
                    raw_ref=raw_ref,
                )

            # Explicit challenge matching check when caller issued a challenge
            if (
                ctx.expected_challenge is not None
                and int(verified["challenge"]) != int(ctx.expected_challenge)
            ):
                # Restore previous freshness state so an unaccepted challenge mismatch
                # does not advance the persisted freshness high-water mark.
                self._restore_freshness_row(target_device, is_synthetic, prev_freshness)
                return self._persist_rejection(
                    ts=ts,
                    ctx=ctx,
                    device_id=int(verified["device"]),
                    sensor_id=sensor_label,
                    trial_id=trial_label,
                    boot_id=int(verified["boot"]),
                    seq=int(verified["sequence"]),
                    challenge_id=int(verified["challenge"]),
                    synthetic=is_synthetic,
                    auth_status="AUTHENTICATED_CHALLENGE_MISMATCH",
                    category=CHALLENGE_FAILURE,
                    reason=(
                        f"Challenge mismatch: expected {ctx.expected_challenge}, "
                        f"got {verified['challenge']}"
                    ),
                    frame_sha256=frame_sha256,
                    raw_ref=raw_ref,
                )

            flags = list(verified["flags"])
            poor_fit = "poor_fit" in flags
            dropout = "dropout" in flags
            id_mismatch = "identity_mismatch" in flags
            drift = "drift" in flags
            unenrolled = "unenrolled" in flags

            # Cryptographically authenticated frame. Now evaluate measurement quality/identity flags:
            quality_rejected = poor_fit or dropout or id_mismatch
            is_valid_measurement = not (poor_fit or dropout)

            if quality_rejected:
                reason_flags = [f for f in ("poor_fit", "dropout", "identity_mismatch") if f in flags]
                reason = f"Authenticated TSW1 frame flagged quality/identity fault: {', '.join(reason_flags)}"
                frame_id = self.db.insert_frame_record(
                    run_id=ctx.run_id,
                    boot_id=int(verified["boot"]),
                    seq=int(verified["sequence"]),
                    device_id=int(verified["device"]),
                    sensor_id=sensor_label,
                    socket_id=ctx.socket_id,
                    session_id=ctx.session_id,
                    reseat_id=ctx.reseat_id,
                    cycle_id=ctx.cycle_id,
                    trial_id=trial_label,
                    event_type=ctx.event_type,
                    challenge_id=int(verified["challenge"]),
                    interval_us=int(verified["interval_us"]),
                    baseline_mohm=int(verified["baseline_mohm"]),
                    gain_mohm_per_mw=int(verified["gain_mohm_per_mw"]),
                    tau_ms=int(verified["tau_ms"]),
                    sample_count=int(verified["sample_count"]),
                    flags=",".join(flags),
                    authentication_status="AUTHENTICATED",
                    synthetic=is_synthetic,
                    is_valid_measurement=is_valid_measurement,
                    received_timestamp=ts,
                    frame_sha256=verified["sha256"],
                    raw_frame_ref=raw_ref,
                )
                reject_id = self.db.insert_reject_record(
                    run_id=ctx.run_id,
                    device_id=int(verified["device"]),
                    sensor_id=sensor_label,
                    socket_id=ctx.socket_id,
                    session_id=ctx.session_id,
                    reseat_id=ctx.reseat_id,
                    trial_id=trial_label,
                    event_type=ctx.event_type,
                    rejection_category=QUALITY_FAILURE,
                    rejection_reason=reason,
                    raw_frame_ref=raw_ref,
                    received_timestamp=ts,
                )
                self.db.record_attempted_window(
                    run_id=ctx.run_id,
                    device_id=int(verified["device"]),
                    sensor_id=sensor_label,
                    socket_id=ctx.socket_id,
                    session_id=ctx.session_id,
                    reseat_id=ctx.reseat_id,
                    cycle_id=ctx.cycle_id,
                    trial_id=trial_label,
                    event_type=ctx.event_type,
                    expected_outcome=ctx.expected_outcome,
                    actual_outcome="REJECT",
                    rejection_category=QUALITY_FAILURE,
                    rejection_reason=reason,
                    ts_poor_fit=poor_fit,
                    ts_dropout=dropout,
                    ts_id_mismatch=id_mismatch,
                    accepted=False,
                    synthetic=is_synthetic,
                    timestamp=ts,
                )
                return VerificationResult(
                    accepted=False,
                    received_timestamp=ts,
                    run_id=ctx.run_id,
                    device_id=int(verified["device"]),
                    sensor_id=sensor_label,
                    socket_id=ctx.socket_id,
                    session_id=ctx.session_id,
                    reseat_id=ctx.reseat_id,
                    trial_id=trial_label,
                    event_type=ctx.event_type,
                    boot_id=int(verified["boot"]),
                    seq=int(verified["sequence"]),
                    challenge_id=int(verified["challenge"]),
                    baseline_mohm=int(verified["baseline_mohm"]),
                    gain_mohm_per_mw=int(verified["gain_mohm_per_mw"]),
                    tau_ms=int(verified["tau_ms"]),
                    flags=flags,
                    synthetic=is_synthetic,
                    authentication_status="AUTHENTICATED",
                    rejection_category=QUALITY_FAILURE,
                    rejection_reason=reason,
                    frame_sha256=verified["sha256"],
                    frame_db_id=frame_id,
                    reject_db_id=reject_id,
                    poor_fit=poor_fit,
                    dropout=dropout,
                    id_mismatch=id_mismatch,
                    drift=drift,
                    unenrolled=unenrolled,
                    is_valid_measurement=False,
                )

            frame_id = self.db.insert_frame_record(
                run_id=ctx.run_id,
                boot_id=int(verified["boot"]),
                seq=int(verified["sequence"]),
                device_id=int(verified["device"]),
                sensor_id=sensor_label,
                socket_id=ctx.socket_id,
                session_id=ctx.session_id,
                reseat_id=ctx.reseat_id,
                cycle_id=ctx.cycle_id,
                trial_id=trial_label,
                event_type=ctx.event_type,
                challenge_id=int(verified["challenge"]),
                interval_us=int(verified["interval_us"]),
                baseline_mohm=int(verified["baseline_mohm"]),
                gain_mohm_per_mw=int(verified["gain_mohm_per_mw"]),
                tau_ms=int(verified["tau_ms"]),
                sample_count=int(verified["sample_count"]),
                flags=",".join(flags),
                authentication_status="AUTHENTICATED",
                synthetic=is_synthetic,
                is_valid_measurement=True,
                received_timestamp=ts,
                frame_sha256=verified["sha256"],
                raw_frame_ref=raw_ref,
            )
            self.db.record_attempted_window(
                run_id=ctx.run_id,
                device_id=int(verified["device"]),
                sensor_id=sensor_label,
                socket_id=ctx.socket_id,
                session_id=ctx.session_id,
                reseat_id=ctx.reseat_id,
                cycle_id=ctx.cycle_id,
                trial_id=trial_label,
                event_type=ctx.event_type,
                expected_outcome=ctx.expected_outcome,
                actual_outcome="ACCEPT",
                rejection_category=None,
                rejection_reason=None,
                ts_poor_fit=False,
                ts_dropout=False,
                ts_id_mismatch=False,
                accepted=True,
                synthetic=is_synthetic,
                timestamp=ts,
            )
            return VerificationResult(
                accepted=True,
                received_timestamp=ts,
                run_id=ctx.run_id,
                device_id=int(verified["device"]),
                sensor_id=sensor_label,
                socket_id=ctx.socket_id,
                session_id=ctx.session_id,
                reseat_id=ctx.reseat_id,
                trial_id=trial_label,
                event_type=ctx.event_type,
                boot_id=int(verified["boot"]),
                seq=int(verified["sequence"]),
                challenge_id=int(verified["challenge"]),
                baseline_mohm=int(verified["baseline_mohm"]),
                gain_mohm_per_mw=int(verified["gain_mohm_per_mw"]),
                tau_ms=int(verified["tau_ms"]),
                flags=flags,
                synthetic=is_synthetic,
                authentication_status="AUTHENTICATED",
                frame_sha256=verified["sha256"],
                frame_db_id=frame_id,
                drift=drift,
                unenrolled=unenrolled,
                is_valid_measurement=True,
            )

    def verify_transport_line(
        self,
        line: str,
        *,
        expected_device: Optional[int] = None,
        key: Optional[bytes] = None,
        synthetic: Optional[bool] = None,
        context: Optional[VerificationContext] = None,
        received_timestamp: Optional[str] = None,
    ) -> VerificationResult:
        """Decode a hex/base64 transport line (rejecting unauthenticated JSON) then verify."""
        ts = received_timestamp or utc_now_iso()
        ctx = context or VerificationContext()
        is_synthetic = self.security_config.synthetic_mode if synthetic is None else bool(synthetic)
        try:
            raw_bytes = self.protocol.decode_line_transport(line)
        except TransportError as exc:
            raw_ref = f"line:{hashlib.sha256(line.encode('utf-8', errors='replace')).hexdigest()[:16]}"
            return self._persist_rejection(
                ts=ts,
                ctx=ctx,
                device_id=expected_device,
                sensor_id=ctx.sensor_id or (f"DEV-{expected_device}" if expected_device else "UNKNOWN"),
                trial_id=ctx.trial_id or "UNTRACKED",
                boot_id=None,
                seq=None,
                challenge_id=None,
                synthetic=is_synthetic,
                auth_status="REJECTED",
                category=PROTOCOL_FAILURE,
                reason=str(exc),
                frame_sha256="",
                raw_ref=raw_ref,
            )
        return self.verify_bytes(
            raw_bytes,
            expected_device=expected_device,
            key=key,
            synthetic=is_synthetic,
            context=ctx,
            received_timestamp=ts,
        )

    def _persist_rejection(
        self,
        *,
        ts: str,
        ctx: VerificationContext,
        device_id: Optional[int],
        sensor_id: str,
        trial_id: str,
        boot_id: Optional[int],
        seq: Optional[int],
        challenge_id: Optional[int],
        synthetic: bool,
        auth_status: str,
        category: str,
        reason: str,
        frame_sha256: str,
        raw_ref: str,
    ) -> VerificationResult:
        reject_id = self.db.insert_reject_record(
            run_id=ctx.run_id,
            device_id=device_id,
            sensor_id=sensor_id,
            socket_id=ctx.socket_id,
            session_id=ctx.session_id,
            reseat_id=ctx.reseat_id,
            trial_id=trial_id,
            event_type=ctx.event_type,
            rejection_category=category,
            rejection_reason=reason,
            raw_frame_ref=raw_ref,
            received_timestamp=ts,
        )
        self.db.record_attempted_window(
            run_id=ctx.run_id,
            device_id=device_id,
            sensor_id=sensor_id,
            socket_id=ctx.socket_id,
            session_id=ctx.session_id,
            reseat_id=ctx.reseat_id,
            cycle_id=ctx.cycle_id,
            trial_id=trial_id,
            event_type=ctx.event_type,
            expected_outcome=ctx.expected_outcome,
            actual_outcome="REJECT",
            rejection_category=category,
            rejection_reason=reason,
            ts_poor_fit=False,
            ts_dropout=False,
            ts_id_mismatch=False,
            accepted=False,
            synthetic=synthetic,
            timestamp=ts,
        )
        self._logger.debug("Rejected (%s): %s", category, reason)
        return VerificationResult(
            accepted=False,
            received_timestamp=ts,
            run_id=ctx.run_id,
            device_id=device_id,
            sensor_id=sensor_id,
            socket_id=ctx.socket_id,
            session_id=ctx.session_id,
            reseat_id=ctx.reseat_id,
            trial_id=trial_label_safe(trial_id),
            event_type=ctx.event_type,
            boot_id=boot_id,
            seq=seq,
            challenge_id=challenge_id,
            synthetic=synthetic,
            authentication_status=auth_status,
            rejection_category=category,
            rejection_reason=reason,
            frame_sha256=frame_sha256,
            reject_db_id=reject_id,
            is_valid_measurement=False,
        )

    @staticmethod
    def _peek_header_ids(
        raw_bytes: bytes,
    ) -> tuple[Optional[int], Optional[int], Optional[int], Optional[int]]:
        if len(raw_bytes) < HEADER.size:
            return None, None, None, None
        magic, _, _, _, unit, boot, seq, challenge, _, _, _, _ = HEADER.unpack_from(raw_bytes)
        if magic != b"TSW1":
            return None, None, None, None
        return int(unit), int(boot), int(seq), int(challenge)

    @staticmethod
    def _classify_canonical_error(
        message: str,
        *,
        already_seen_digest: bool,
        prev_freshness: Optional[tuple[int, int]],
        peek_boot: Optional[int],
        peek_seq: Optional[int],
    ) -> str:
        msg = message.lower()
        if "dedicated 32-byte key" in msg:
            return SECURITY_CONFIG_FAILURE
        if "tag mismatch" in msg:
            return AUTH_FAILURE
        if "stale boot or sequence" in msg:
            if already_seen_digest:
                return REPLAY_FAILURE
            if (
                prev_freshness is not None
                and peek_boot is not None
                and peek_seq is not None
                and (peek_boot, peek_seq) == prev_freshness
            ):
                return REPLAY_FAILURE
            return FRESHNESS_FAILURE
        return PROTOCOL_FAILURE

    def _read_freshness_row(self, device: int, synthetic: bool) -> Optional[tuple[int, int]]:
        conn = sqlite3.connect(str(self.freshness_db_path), timeout=10, isolation_level=None)
        try:
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='freshness'"
            ).fetchone()
            if not exists:
                return None
            row = conn.execute(
                "SELECT boot, seq FROM freshness WHERE device=? AND synthetic=?",
                (int(device), int(bool(synthetic))),
            ).fetchone()
            return (int(row[0]), int(row[1])) if row else None
        finally:
            conn.close()

    def _restore_freshness_row(
        self,
        device: int,
        synthetic: bool,
        prev: Optional[tuple[int, int]],
    ) -> None:
        conn = sqlite3.connect(str(self.freshness_db_path), timeout=10, isolation_level=None)
        try:
            conn.execute("BEGIN IMMEDIATE")
            if prev is None:
                conn.execute(
                    "DELETE FROM freshness WHERE device=? AND synthetic=?",
                    (int(device), int(bool(synthetic))),
                )
            else:
                conn.execute(
                    "INSERT OR REPLACE INTO freshness (device, synthetic, boot, seq) VALUES (?,?,?,?)",
                    (int(device), int(bool(synthetic)), prev[0], prev[1]),
                )
            conn.execute("COMMIT")
        finally:
            conn.close()


def trial_label_safe(val: str) -> str:
    return val or "UNTRACKED"
