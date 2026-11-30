"""PC serial frame receiver supporting simulated input, JSONL files, stdin, and COM ports."""

from __future__ import annotations

import queue
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, List, Optional, TextIO

try:
    import serial
    import serial.tools.list_ports
    from serial import SerialException
except ImportError:  # pragma: no cover - optional fallback if pyserial unavailable
    serial = None  # type: ignore[assignment]

    class SerialException(OSError):
        """Fallback serial exception when pyserial is not installed."""


from config import ProtocolConfig, SerialConfig
from database import DatabaseManager
from logger import get_logger
from protocol import FrameProtocol
from verifier import FrameVerifier, VerificationResult, utc_now_iso


FrameCallback = Callable[[VerificationResult], None]
StatusCallback = Callable[[str], None]


@dataclass
class ReceiverStats:
    """Thread-safe counters and status snapshot for SerialFrameReceiver."""

    total_received: int = 0
    accepted_count: int = 0
    rejected_count: int = 0
    malformed_count: int = 0
    duplicate_count: int = 0
    reconnect_count: int = 0
    interruption_count: int = 0
    last_error: Optional[str] = None
    last_timestamp: Optional[str] = None
    source_label: str = "idle"
    connected: bool = False
    running: bool = False
    _seen_sequences: set[tuple[str, int]] = field(default_factory=set, repr=False)

    def snapshot(self) -> dict:
        """Return a plain dict copy of the receiver counters and state."""
        return {
            "total_received": self.total_received,
            "accepted_count": self.accepted_count,
            "rejected_count": self.rejected_count,
            "malformed_count": self.malformed_count,
            "duplicate_count": self.duplicate_count,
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
    """Receives delimited serial frames, timestamps them, and routes them through FrameVerifier."""

    def __init__(
        self,
        verifier: FrameVerifier,
        serial_config: Optional[SerialConfig] = None,
        protocol_config: Optional[ProtocolConfig] = None,
        on_frame: Optional[FrameCallback] = None,
        on_status: Optional[StatusCallback] = None,
    ) -> None:
        self.verifier = verifier
        self.serial_config = serial_config or SerialConfig()
        self.protocol = FrameProtocol(protocol_config or verifier.protocol.config)
        self.on_frame = on_frame
        self.on_status = on_status
        self.stats = ReceiverStats()
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._worker_thread: Optional[threading.Thread] = None
        self._sim_queue: queue.Queue[Optional[str]] = queue.Queue()
        self._logger = get_logger("v.receiver")

    def reset_stats(self) -> None:
        """Reset session statistics counters."""
        with self._lock:
            self.stats = ReceiverStats()

    def get_stats(self) -> dict:
        """Return a thread-safe snapshot of receiver counts and state."""
        with self._lock:
            return self.stats.snapshot()

    def stop(self, timeout: float = 2.0) -> None:
        """Signal any background receiver loop to stop and wait briefly for exit."""
        self._stop_event.set()
        self._sim_queue.put(None)
        thread = self._worker_thread
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=timeout)
        with self._lock:
            self.stats.running = False
            self.stats.connected = False

    def push_simulated_line(self, raw_line: str) -> VerificationResult:
        """Synchronously process a single simulated serial line."""
        return self.process_line(raw_line)

    def enqueue_simulated_line(self, raw_line: str) -> None:
        """Enqueue a line for an active simulated background stream."""
        self._sim_queue.put(raw_line)

    def process_line(
        self,
        raw_line: str,
        received_timestamp: Optional[str] = None,
    ) -> VerificationResult:
        """Timestamp, verify, log, and update receiver statistics for one complete frame line."""
        ts = received_timestamp or utc_now_iso()
        cleaned = raw_line.rstrip("\r\n")
        if not cleaned.strip():
            # Ignore blank delimiter lines without polluting rejects unless explicitly non-empty
            result = self.verifier.verify_and_log(cleaned, received_timestamp=ts)
            self._update_stats(result)
            return result

        result = self.verifier.verify_and_log(cleaned, received_timestamp=ts)
        self._update_stats(result)
        if self.on_frame is not None:
            try:
                self.on_frame(result)
            except Exception as exc:  # pragma: no cover - defensive callback guard
                self._logger.warning("on_frame callback failed: %s", exc)
        return result

    def process_bytes_chunk(
        self,
        buffer: bytearray,
        chunk: bytes,
    ) -> List[VerificationResult]:
        """Append raw bytes into a framing buffer and process all complete delimited frames."""
        results: List[VerificationResult] = []
        if not chunk:
            return results
        buffer.extend(chunk)
        delimiter_bytes = self.protocol.config.delimiter.encode(self.protocol.config.encoding)
        encoding = self.protocol.config.encoding

        while True:
            idx = buffer.find(delimiter_bytes)
            if idx == -1:
                if len(buffer) > self.serial_config.max_line_bytes:
                    oversized = bytes(buffer).decode(encoding, errors="replace")
                    buffer.clear()
                    results.append(self.process_line(oversized))
                break
            raw_bytes = bytes(buffer[:idx])
            del buffer[: idx + len(delimiter_bytes)]
            line = raw_bytes.decode(encoding, errors="replace").strip()
            if line:
                results.append(self.process_line(line))
        return results

    def receive_from_lines(
        self,
        lines: Iterable[str],
        *,
        source_label: str = "simulated",
        delay_seconds: float = 0.0,
        skip_blank: bool = True,
    ) -> dict:
        """Consume frames from any line iterable (list, generator, file handle)."""
        self._stop_event.clear()
        self._set_state(source_label=source_label, connected=True, running=True, last_error=None)
        try:
            for line in lines:
                if self._stop_event.is_set():
                    break
                if skip_blank and not line.strip():
                    continue
                self.process_line(line)
                if delay_seconds > 0:
                    time.sleep(delay_seconds)
        finally:
            self._set_state(connected=False, running=False)
        return self.get_stats()

    def receive_from_file(
        self,
        file_path: Path | str,
        *,
        delay_seconds: float = 0.0,
    ) -> dict:
        """Read newline-delimited frames from a JSONL/CSV file."""
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Input frame file not found: {path}")

        with path.open("r", encoding=self.protocol.config.encoding) as fh:
            return self.receive_from_lines(
                fh,
                source_label=f"file:{path.name}",
                delay_seconds=delay_seconds,
            )

    def receive_from_stdin(self, stream: Optional[TextIO] = None) -> dict:
        """Read delimited frames from stdin (or a provided TextIO stream)."""
        src = stream if stream is not None else sys.stdin
        return self.receive_from_lines(src, source_label="stdin")

    def start_simulated_stream_background(
        self,
        *,
        source_label: str = "simulated-stream",
    ) -> threading.Thread:
        """Start a background worker consuming frames pushed via enqueue_simulated_line."""
        self.stop()
        self._stop_event.clear()
        self._sim_queue = queue.Queue()

        def _worker() -> None:
            self._set_state(source_label=source_label, connected=True, running=True, last_error=None)
            try:
                while not self._stop_event.is_set():
                    try:
                        item = self._sim_queue.get(timeout=0.1)
                    except queue.Empty:
                        continue
                    if item is None:
                        break
                    if item.strip():
                        self.process_line(item)
            finally:
                self._set_state(connected=False, running=False)

        self._worker_thread = threading.Thread(target=_worker, daemon=True, name="SimSerialReceiver")
        self._worker_thread.start()
        return self._worker_thread

    def start_file_background(
        self,
        file_path: Path | str,
        *,
        delay_seconds: float = 0.02,
    ) -> threading.Thread:
        """Replay a JSONL file in a background thread."""
        self.stop()
        self._stop_event.clear()
        path = Path(file_path)

        def _worker() -> None:
            try:
                self.receive_from_file(path, delay_seconds=delay_seconds)
            except Exception as exc:
                self._record_interruption(str(exc))

        self._worker_thread = threading.Thread(target=_worker, daemon=True, name="FileSerialReceiver")
        self._worker_thread.start()
        return self._worker_thread

    def receive_from_serial(
        self,
        port: Optional[str] = None,
        baud_rate: Optional[int] = None,
        *,
        serial_factory: Optional[Callable[..., object]] = None,
        max_idle_reads: Optional[int] = None,
    ) -> dict:
        """Read frames from a COM port via pyserial with interruption handling & reconnect."""
        target_port = port or self.serial_config.port
        target_baud = baud_rate or self.serial_config.baud_rate
        if not target_port:
            raise ValueError("COM port must be specified for serial mode")

        if serial_factory is None:
            if serial is None:
                raise RuntimeError("pyserial is not installed; install pyserial to use COM ports")
            serial_factory = serial.Serial

        self._stop_event.clear()
        self._set_state(
            source_label=f"serial:{target_port}@{target_baud}",
            connected=False,
            running=True,
            last_error=None,
        )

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
                    attempts = 0
                    self._set_state(connected=True, last_error=None)
                    self._emit_status(f"Connected to {target_port} @ {target_baud} baud")

                    while not self._stop_event.is_set():
                        waiting = getattr(ser, "in_waiting", 0)
                        chunk = ser.read(max(1, int(waiting)))
                        if chunk:
                            idle_reads = 0
                            self.process_bytes_chunk(buffer, chunk)
                        else:
                            idle_reads += 1
                            if max_idle_reads is not None and idle_reads >= max_idle_reads:
                                return self.get_stats()
                except (SerialException, OSError) as exc:
                    self._record_interruption(f"Serial interruption on {target_port}: {exc}")
                    # Flush any partial frame on link loss as incomplete/malformed if non-empty
                    if buffer:
                        leftover = bytes(buffer).decode(
                            self.protocol.config.encoding, errors="replace"
                        ).strip()
                        buffer.clear()
                        if leftover:
                            self.process_line(leftover)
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
                    time.sleep(self.serial_config.reconnect_delay_seconds)
                finally:
                    if ser is not None:
                        try:
                            ser.close()
                        except Exception:
                            pass
                    self._set_state(connected=False)
        finally:
            if buffer:
                leftover = bytes(buffer).decode(
                    self.protocol.config.encoding, errors="replace"
                ).strip()
                buffer.clear()
                if leftover:
                    self.process_line(leftover)
            self._set_state(connected=False, running=False)

        return self.get_stats()

    def start_serial_background(
        self,
        port: str,
        baud_rate: int = 115200,
    ) -> threading.Thread:
        """Start COM port reading in a daemon background thread."""
        self.stop()
        self._stop_event.clear()

        def _worker() -> None:
            try:
                self.receive_from_serial(port=port, baud_rate=baud_rate)
            except Exception as exc:
                self._record_interruption(str(exc))

        self._worker_thread = threading.Thread(target=_worker, daemon=True, name="ComSerialReceiver")
        self._worker_thread.start()
        return self._worker_thread

    def _update_stats(self, result: VerificationResult) -> None:
        with self._lock:
            self.stats.total_received += 1
            self.stats.last_timestamp = result.received_timestamp
            if result.accepted:
                self.stats.accepted_count += 1
                if result.frame is not None:
                    self.stats._seen_sequences.add((str(result.frame.run_id), int(result.frame.seq)))
            else:
                self.stats.rejected_count += 1
                if result.is_duplicate:
                    self.stats.duplicate_count += 1
                if result.is_malformed:
                    self.stats.malformed_count += 1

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


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="PC Serial Frame Receiver (NO BOARD)")
    parser.add_argument("--db", default="database/v_trials.db", help="SQLite database path")
    parser.add_argument("--file", help="Path to JSONL/CSV simulated input file")
    parser.add_argument("--stdin", action="store_true", help="Read frames from stdin")
    parser.add_argument("--port", help="COM port name (e.g. COM3)")
    parser.add_argument("--baud", type=int, default=115200, help="Baud rate")
    parser.add_argument("--format", choices=["jsonl", "csv"], default="jsonl", help="Frame protocol format")
    args = parser.parse_args()

    proto_cfg = ProtocolConfig(format_type=args.format)
    serial_cfg = SerialConfig(port=args.port or "", baud_rate=args.baud)
    with DatabaseManager(args.db) as db:
        verifier = FrameVerifier(db, FrameProtocol(proto_cfg))
        receiver = SerialFrameReceiver(verifier, serial_config=serial_cfg, protocol_config=proto_cfg)
        if args.file:
            stats = receiver.receive_from_file(args.file)
        elif args.stdin:
            stats = receiver.receive_from_stdin()
        elif args.port:
            stats = receiver.receive_from_serial(port=args.port, baud_rate=args.baud)
        else:
            parser.error("Specify one of --file, --stdin, or --port")
            stats = {}
        print(
            f"Received={stats['total_received']} Accepted={stats['accepted_count']} "
            f"Rejected={stats['rejected_count']} (Malformed={stats['malformed_count']}, "
            f"Duplicate={stats['duplicate_count']})"
        )
