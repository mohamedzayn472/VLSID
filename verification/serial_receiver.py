"""USB VCOM / serial receiver for canonical TSW1 binary and hex/base64 frames."""

from __future__ import annotations

import sys
import threading
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Iterable, List, Optional, TextIO

try:
    import serial
    import serial.tools.list_ports
    from serial import SerialException
except ImportError:  # pragma: no cover
    serial = None  # type: ignore[assignment]

    class SerialException(OSError):
        """Fallback serial exception when pyserial is not installed."""


from .config import ProtocolConfig, SerialConfig
from .logger import get_logger
from .protocol import TSW1_MAGIC, TSW1Protocol, TransportError
from .verifier import (
    PROTOCOL_FAILURE,
    TSW1Verifier,
    VerificationContext,
    VerificationResult,
    utc_now_iso,
)


FrameCallback = Callable[[VerificationResult], None]
StatusCallback = Callable[[str], None]


@dataclass
class ReceiverStats:
    """Thread-safe counters and live status snapshot for SerialFrameReceiver."""

    total_received: int = 0
    accepted_count: int = 0
    rejected_count: int = 0
    malformed_count: int = 0
    auth_failure_count: int = 0
    freshness_failure_count: int = 0
    replay_failure_count: int = 0
    challenge_failure_count: int = 0
    quality_failure_count: int = 0
    reconnect_count: int = 0
    interruption_count: int = 0
    last_error: Optional[str] = None
    last_timestamp: Optional[str] = None
    source_label: str = "idle"
    connected: bool = False
    running: bool = False

    def snapshot(self) -> dict:
        return {
            "total_received": self.total_received,
            "accepted_count": self.accepted_count,
            "rejected_count": self.rejected_count,
            "malformed_count": self.malformed_count,
            "auth_failure_count": self.auth_failure_count,
            "freshness_failure_count": self.freshness_failure_count,
            "replay_failure_count": self.replay_failure_count,
            "challenge_failure_count": self.challenge_failure_count,
            "quality_failure_count": self.quality_failure_count,
            "reconnect_count": self.reconnect_count,
            "interruption_count": self.interruption_count,
            "last_error": self.last_error,
            "last_timestamp": self.last_timestamp,
            "source_label": self.source_label,
            "connected": self.connected,
            "running": self.running,
        }


def list_serial_ports() -> List[str]:
    """Return available COM/serial port device names on this host."""
    if serial is None:
        return []
    return [port.device for port in serial.tools.list_ports.comports()]


class SerialFrameReceiver:
    """Receives TSW1 binary or hex/base64 frames and passes them to TSW1Verifier."""

    def __init__(
        self,
        verifier: TSW1Verifier,
        serial_config: Optional[SerialConfig] = None,
        protocol_config: Optional[ProtocolConfig] = None,
        on_frame: Optional[FrameCallback] = None,
        on_status: Optional[StatusCallback] = None,
    ) -> None:
        self.verifier = verifier
        self.serial_config = serial_config or SerialConfig()
        self.protocol = TSW1Protocol(protocol_config or verifier.protocol.config)
        self.on_frame = on_frame
        self.on_status = on_status
        self.stats = ReceiverStats()
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._worker_thread: Optional[threading.Thread] = None
        self._logger = get_logger("thermoseal.receiver")

    def reset_stats(self) -> None:
        """Reset session statistics counters."""
        with self._lock:
            self.stats = ReceiverStats()

    def get_stats(self) -> dict:
        """Return a thread-safe snapshot of receiver counters and state."""
        with self._lock:
            return self.stats.snapshot()

    def stop(self, timeout: float = 2.0) -> None:
        """Signal any background receiver loop to stop and wait briefly for exit."""
        self._stop_event.set()
        thread = self._worker_thread
        if thread is not None and thread.is_alive() and thread.ident != threading.get_ident():
            thread.join(timeout=timeout)
        with self._lock:
            self.stats.running = False
            self.stats.connected = False

    def process_frame_bytes(
        self,
        frame_bytes: bytes,
        *,
        expected_device: Optional[int] = None,
        key: Optional[bytes] = None,
        synthetic: Optional[bool] = None,
        context: Optional[VerificationContext] = None,
        received_timestamp: Optional[str] = None,
    ) -> VerificationResult:
        """Verify complete binary TSW1 frame bytes and update live receiver stats."""
        ts = received_timestamp or utc_now_iso()
        result = self.verifier.verify_bytes(
            frame_bytes,
            expected_device=expected_device,
            key=key,
            synthetic=synthetic,
            context=context,
            received_timestamp=ts,
        )
        self._update_stats(result)
        self._notify_frame(result)
        return result

    def process_line(
        self,
        raw_line: str,
        *,
        expected_device: Optional[int] = None,
        key: Optional[bytes] = None,
        synthetic: Optional[bool] = None,
        context: Optional[VerificationContext] = None,
        received_timestamp: Optional[str] = None,
    ) -> Optional[VerificationResult]:
        """Process a text transport line (hex/base64).

        Blank lines are ignored without creating rejects or incrementing counters
        unless `protocol.config.log_empty_delimiters` is explicitly True.
        """
        if not raw_line.strip():
            if not self.protocol.config.log_empty_delimiters:
                return None
            ts = received_timestamp or utc_now_iso()
            res = self.verifier.verify_bytes(
                b"",
                expected_device=expected_device,
                key=key,
                synthetic=synthetic,
                context=context,
                received_timestamp=ts,
            )
            self._update_stats(res)
            self._notify_frame(res)
            return res

        ts = received_timestamp or utc_now_iso()
        result = self.verifier.verify_transport_line(
            raw_line,
            expected_device=expected_device,
            key=key,
            synthetic=synthetic,
            context=context,
            received_timestamp=ts,
        )
        self._update_stats(result)
        self._notify_frame(result)
        return result

    def process_bytes_chunk(
        self,
        buffer: bytearray,
        chunk: bytes,
        *,
        expected_device: Optional[int] = None,
        key: Optional[bytes] = None,
        synthetic: Optional[bool] = None,
        context: Optional[VerificationContext] = None,
        protocol: Optional[TSW1Protocol] = None,
    ) -> List[VerificationResult]:
        """Append incoming stream bytes into buffer and process all complete frames."""
        results: List[VerificationResult] = []
        if not chunk:
            return results

        if len(buffer) + len(chunk) > self.serial_config.max_buffer_bytes:
            buffer.clear()
            res = self._record_transport_rejection(
                reason=f"Receive buffer overflow (exceeded {self.serial_config.max_buffer_bytes} bytes)",
                context=context,
                expected_device=expected_device,
                synthetic=synthetic,
            )
            results.append(res)
            return results

        buffer.extend(chunk)

        parser = protocol or self.protocol
        while buffer:
            try:
                for frame_bytes, kind in parser.iter_frames_from_buffer(buffer):
                    if kind == "empty_delimiter":
                        results.append(self._record_transport_rejection(
                            reason="Empty delimiter received in diagnostic mode",
                            context=context, expected_device=expected_device, synthetic=synthetic,
                        ))
                    else:
                        results.append(self.process_frame_bytes(
                            frame_bytes, expected_device=expected_device, key=key,
                            synthetic=synthetic, context=context,
                        ))
            except TransportError as exc:
                results.append(self._record_transport_rejection(
                    reason=str(exc), context=context, expected_device=expected_device, synthetic=synthetic,
                ))
            else:
                break

        return results

    def receive_from_lines(
        self,
        lines: Iterable[str],
        *,
        source_label: str = "simulated-lines",
        expected_device: Optional[int] = None,
        key: Optional[bytes] = None,
        synthetic: Optional[bool] = None,
        context: Optional[VerificationContext] = None,
        delay_seconds: float = 0.0,
    ) -> dict:
        """Consume hex/base64 lines from any iterable while ignoring blank delimiters."""
        if threading.current_thread() is not self._worker_thread:
            self._stop_event.clear()
        self._set_state(source_label=source_label, connected=True, running=True, last_error=None)
        try:
            for line in lines:
                if self._stop_event.is_set():
                    break
                res = self.process_line(
                    line,
                    expected_device=expected_device,
                    key=key,
                    synthetic=synthetic,
                    context=context,
                )
                if res is not None and delay_seconds > 0:
                    self._stop_event.wait(delay_seconds)
        finally:
            self._set_state(connected=False, running=False)
        return self.get_stats()

    def receive_from_binary_chunks(
        self,
        chunks: Iterable[bytes],
        *,
        source_label: str = "simulated-binary",
        expected_device: Optional[int] = None,
        key: Optional[bytes] = None,
        synthetic: Optional[bool] = None,
        context: Optional[VerificationContext] = None,
    ) -> dict:
        """Consume raw byte chunks (handling partial reads & multi-frame chunks)."""
        if threading.current_thread() is not self._worker_thread:
            self._stop_event.clear()
        self._set_state(source_label=source_label, connected=True, running=True, last_error=None)
        buffer = bytearray()
        try:
            for chunk in chunks:
                if self._stop_event.is_set():
                    break
                self.process_bytes_chunk(
                    buffer,
                    chunk,
                    expected_device=expected_device,
                    key=key,
                    synthetic=synthetic,
                    context=context,
                )
            if buffer:
                # Leftover trailing bytes at EOF represent a truncated/incomplete frame
                leftover = bytes(buffer)
                buffer.clear()
                if leftover.strip():
                    self.process_frame_bytes(
                        leftover,
                        expected_device=expected_device,
                        key=key,
                        synthetic=synthetic,
                        context=context,
                    )
        finally:
            self._set_state(connected=False, running=False)
        return self.get_stats()

    def receive_from_file(
        self,
        file_path: Path | str,
        *,
        expected_device: Optional[int] = None,
        key: Optional[bytes] = None,
        synthetic: Optional[bool] = None,
        context: Optional[VerificationContext] = None,
        delay_seconds: float = 0.0,
    ) -> dict:
        """Read a binary TSW1 `.bin` capture (single or length-prefixed/raw multi-frame) or hex/base64 text file."""
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Input frame file not found: {path}")

        with path.open("rb") as stream:
            header = stream.read(8)
            if path.suffix.lower() == ".bin" or header.startswith(TSW1_MAGIC) or (
                header[self.protocol.config.length_prefix_bytes:].startswith(TSW1_MAGIC)
            ):
                stream.seek(0)
                return self.receive_from_binary_chunks(
                    iter(lambda: stream.read(self.protocol.config.max_frame_bytes), b""),
                    source_label=f"bin:{path.name}",
                    expected_device=expected_device,
                    key=key,
                    synthetic=synthetic,
                    context=context,
                )

        with path.open("r", encoding=self.protocol.config.encoding) as fh:
            return self.receive_from_lines(
                fh,
                source_label=f"file:{path.name}",
                expected_device=expected_device,
                key=key,
                synthetic=synthetic,
                context=context,
                delay_seconds=delay_seconds,
            )

    def receive_from_stdin(
        self,
        stream: Optional[TextIO] = None,
        *,
        expected_device: Optional[int] = None,
        key: Optional[bytes] = None,
        synthetic: Optional[bool] = None,
        context: Optional[VerificationContext] = None,
    ) -> dict:
        """Read hex/base64 TSW1 transport lines from stdin."""
        src = stream if stream is not None else sys.stdin
        return self.receive_from_lines(
            src,
            source_label="stdin",
            expected_device=expected_device,
            key=key,
            synthetic=synthetic,
            context=context,
        )

    def receive_from_serial(
        self,
        port: Optional[str] = None,
        baud_rate: Optional[int] = None,
        *,
        expected_device: Optional[int] = None,
        key: Optional[bytes] = None,
        synthetic: Optional[bool] = None,
        context: Optional[VerificationContext] = None,
        serial_factory: Optional[Callable[..., object]] = None,
        max_idle_reads: Optional[int] = None,
    ) -> dict:
        """Read TSW1 frames from a USB VCOM / COM port with reconnect & interruption recovery."""
        target_port = port or self.serial_config.port
        target_baud = baud_rate or self.serial_config.baud_rate
        if not target_port:
            raise ValueError("COM port must be specified for serial mode")

        if serial_factory is None:
            if serial is None:
                raise RuntimeError("pyserial is not installed; install pyserial to use COM ports")
            serial_factory = serial.Serial

        if threading.current_thread() is not self._worker_thread:
            self._stop_event.clear()
        self._set_state(
            source_label=f"serial:{target_port}@{target_baud}",
            connected=False,
            running=True,
            last_error=None,
        )

        live_origin = self.verifier.security_config.synthetic_mode if synthetic is None else synthetic
        protocol = self.protocol
        if not live_origin and protocol.config.transport_mode == "auto":
            protocol = TSW1Protocol(replace(protocol.config, transport_mode="binary_length_prefixed"))
        buffer = bytearray()
        attempts = 0
        idle_reads = 0

        try:
            while not self._stop_event.is_set():
                ser = None
                try:
                    ser = serial_factory(
                        target_port,
                        baudrate=target_baud,
                        timeout=self.serial_config.timeout_seconds,
                    )
                    self._set_state(connected=True, last_error=None)
                    self._emit_status(f"Connected to {target_port} @ {target_baud} baud")

                    while not self._stop_event.is_set():
                        waiting = getattr(ser, "in_waiting", 0)
                        chunk = ser.read(min(self.protocol.config.max_frame_bytes, max(1, int(waiting))))
                        attempts = 0
                        if chunk:
                            idle_reads = 0
                            self.process_bytes_chunk(
                                buffer,
                                chunk,
                                expected_device=expected_device,
                                key=key,
                                synthetic=synthetic,
                                context=context,
                                protocol=protocol,
                            )
                        else:
                            idle_reads += 1
                            if max_idle_reads is not None and idle_reads >= max_idle_reads:
                                break
                    break
                except (SerialException, OSError) as exc:
                    self._record_interruption(f"Serial interruption on {target_port}: {exc}")
                    if buffer:
                        leftover = bytes(buffer)
                        buffer.clear()
                        if leftover.strip():
                            self.process_frame_bytes(
                                leftover,
                                expected_device=expected_device,
                                key=key,
                                synthetic=synthetic,
                                context=context,
                            )
                    attempts += 1
                    if attempts > self.serial_config.max_reconnect_attempts:
                        self._emit_status(
                            f"Max reconnect attempts ({self.serial_config.max_reconnect_attempts}) reached"
                        )
                        break
                    with self._lock:
                        self.stats.reconnect_count += 1
                    self._emit_status(
                        f"Reconnecting to {target_port} (attempt {attempts}/{self.serial_config.max_reconnect_attempts})..."
                    )
                    self._stop_event.wait(self.serial_config.reconnect_delay_seconds)
                finally:
                    if ser is not None:
                        try:
                            ser.close()
                        except Exception:
                            pass
                    self._set_state(connected=False)
        finally:
            if buffer:
                leftover = bytes(buffer)
                buffer.clear()
                if leftover.strip():
                    self.process_frame_bytes(
                        leftover,
                        expected_device=expected_device,
                        key=key,
                        synthetic=synthetic,
                        context=context,
                    )
            self._set_state(connected=False, running=False)

        return self.get_stats()

    def start_file_background(
        self,
        file_path: Path | str,
        *,
        expected_device: Optional[int] = None,
        key: Optional[bytes] = None,
        synthetic: Optional[bool] = None,
        context: Optional[VerificationContext] = None,
        delay_seconds: float = 0.01,
    ) -> threading.Thread:
        """Replay a binary or hex/base64 TSW1 file in a daemon thread."""
        self.stop()
        if self._worker_thread and self._worker_thread.is_alive():
            raise RuntimeError('Previous receiver is still stopping')
        self._stop_event.clear()
        path = Path(file_path)

        def _worker() -> None:
            try:
                self.receive_from_file(
                    path,
                    expected_device=expected_device,
                    key=key,
                    synthetic=synthetic,
                    context=context,
                    delay_seconds=delay_seconds,
                )
            except Exception as exc:
                self._record_interruption(str(exc))

        self._worker_thread = threading.Thread(target=_worker, daemon=True, name="FileTSW1Receiver")
        self._worker_thread.start()
        return self._worker_thread

    def start_serial_background(
        self,
        port: str,
        baud_rate: int = 115200,
        *,
        expected_device: Optional[int] = None,
        key: Optional[bytes] = None,
        synthetic: Optional[bool] = None,
        context: Optional[VerificationContext] = None,
    ) -> threading.Thread:
        """Start COM port reading in a daemon background thread."""
        self.stop()
        if self._worker_thread and self._worker_thread.is_alive():
            raise RuntimeError('Previous receiver is still stopping')
        self._stop_event.clear()

        def _worker() -> None:
            try:
                self.receive_from_serial(
                    port=port,
                    baud_rate=baud_rate,
                    expected_device=expected_device,
                    key=key,
                    synthetic=synthetic,
                    context=context,
                )
            except Exception as exc:
                self._record_interruption(str(exc))

        self._worker_thread = threading.Thread(target=_worker, daemon=True, name="ComTSW1Receiver")
        self._worker_thread.start()
        return self._worker_thread

    def _record_transport_rejection(
        self,
        *,
        reason: str,
        context: Optional[VerificationContext],
        expected_device: Optional[int],
        synthetic: Optional[bool],
    ) -> VerificationResult:
        ctx = context or VerificationContext()
        ts = utc_now_iso()
        is_syn = self.verifier.security_config.synthetic_mode if synthetic is None else bool(synthetic)
        res = self.verifier._persist_rejection(
            ts=ts,
            ctx=ctx,
            device_id=expected_device,
            sensor_id=ctx.sensor_id or (f"DEV-{expected_device}" if expected_device else "UNKNOWN"),
            trial_id=ctx.trial_id or "TRANSPORT-ERR",
            boot_id=None,
            seq=None,
            challenge_id=None,
            synthetic=is_syn,
            auth_status="REJECTED",
            category=PROTOCOL_FAILURE,
            reason=reason,
            frame_sha256="",
            raw_ref="transport_error",
        )
        self._update_stats(res)
        self._notify_frame(res)
        return res

    def _update_stats(self, result: VerificationResult) -> None:
        with self._lock:
            self.stats.total_received += 1
            self.stats.last_timestamp = result.received_timestamp
            if result.accepted:
                self.stats.accepted_count += 1
            else:
                self.stats.rejected_count += 1
                cat = result.rejection_category
                if cat == "authentication_failure":
                    self.stats.auth_failure_count += 1
                elif cat == "freshness_failure":
                    self.stats.freshness_failure_count += 1
                elif cat == "replay_failure":
                    self.stats.replay_failure_count += 1
                elif cat == "challenge_failure":
                    self.stats.challenge_failure_count += 1
                elif cat == "measurement_quality_failure":
                    self.stats.quality_failure_count += 1
                else:
                    self.stats.malformed_count += 1

    def _notify_frame(self, result: VerificationResult) -> None:
        if self.on_frame is not None:
            try:
                self.on_frame(result)
            except Exception as exc:  # pragma: no cover
                self._logger.warning("on_frame callback failed: %s", exc)

    def _set_state(
        self,
        *,
        source_label: Optional[str] = None,
        connected: Optional[bool] = None,
        running: Optional[bool] = None,
        last_error: Optional[str] = "__UNCHANGED__",
    ) -> None:
        with self._lock:
            if source_label is not None:
                self.stats.source_label = source_label
            if connected is not None:
                self.stats.connected = connected
            if running is not None:
                self.stats.running = running
            if last_error != "__UNCHANGED__":
                self.stats.last_error = last_error

    def _record_interruption(self, message: str) -> None:
        with self._lock:
            self.stats.interruption_count += 1
            self.stats.last_error = message
            self.stats.connected = False
        self._logger.warning(message)
        self._emit_status(message)

    def _emit_status(self, message: str) -> None:
        if self.on_status is not None:
            try:
                self.on_status(message)
            except Exception as exc:  # pragma: no cover
                self._logger.warning("on_status callback failed: %s", exc)
