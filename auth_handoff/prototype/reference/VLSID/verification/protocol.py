"""TSW1 wire transport framing helpers wrapping the canonical host protocol layout.

Canonical TSW1 binary layout, header unpacking, and HMAC verification are delegated to
`thermoseal/host/verifier.py`. This module handles serial transport framing only:
- Length-prefixed binary TSW1 frames (for USB VCOM / SCI0 streams)
- Hex and Base64 line transport (for UART text-line debugging)
- Detection/rejection of unauthenticated JSONL/CSV payloads
"""

from __future__ import annotations

import base64
import binascii
import importlib.util
import struct
from pathlib import Path
from typing import List, Optional, Tuple

from .config import THERMOSEAL_ROOT, ProtocolConfig


def _load_canonical_verifier_module():
    """Load thermoseal/host/verifier.py without colliding with local package module names."""
    verifier_path = THERMOSEAL_ROOT / "host" / "verifier.py"
    if not verifier_path.exists():
        raise ImportError(f"Canonical ThermoSeal verifier not found at {verifier_path}")
    spec = importlib.util.spec_from_file_location("thermoseal_canonical_verifier", verifier_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Failed to load spec for {verifier_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_CANONICAL = _load_canonical_verifier_module()

HEADER = _CANONICAL.HEADER
PAIR = _CANONICAL.PAIR
PUBLIC_FIXTURE_KEY = _CANONICAL.PUBLIC_FIXTURE_KEY
FLAGS = _CANONICAL.FLAGS
canonical_verify = _CANONICAL.verify

TSW1_MAGIC = b"TSW1"
TSW1_MIN_FRAME_BYTES = HEADER.size + PAIR.size + 32  # 76 bytes
TSW1_MAX_FRAME_BYTES = HEADER.size + 128 * PAIR.size + 32  # 584 bytes


class TransportError(ValueError):
    """Raised when transport framing/decoding fails before canonical verification."""


class TSW1Protocol:
    """Transport encoder/decoder for canonical binary TSW1 frames."""

    def __init__(self, config: Optional[ProtocolConfig] = None) -> None:
        self.config = config or ProtocolConfig()
        if self.config.length_prefix_bytes not in (2, 4):
            raise ValueError("length_prefix_bytes must be 2 or 4")

    def encode_length_prefixed(self, frame_bytes: bytes) -> bytes:
        """Prefix a binary TSW1 frame with a little-endian uint16/uint32 length."""
        if not isinstance(frame_bytes, (bytes, bytearray)):
            raise TypeError("frame_bytes must be bytes")
        fmt = "<H" if self.config.length_prefix_bytes == 2 else "<I"
        return struct.pack(fmt, len(frame_bytes)) + bytes(frame_bytes)

    def encode_hex_line(self, frame_bytes: bytes, *, prefix: str = "TSW1HEX:") -> str:
        """Encode a binary TSW1 frame as a newline-terminated hex transport line."""
        return f"{prefix}{bytes(frame_bytes).hex()}\n"

    def encode_base64_line(self, frame_bytes: bytes, *, prefix: str = "TSW1B64:") -> str:
        """Encode a binary TSW1 frame as a newline-terminated base64 transport line."""
        b64 = base64.b64encode(bytes(frame_bytes)).decode("ascii")
        return f"{prefix}{b64}\n"

    def decode_line_transport(self, line: str) -> bytes:
        """Decode a hex or base64 transport line into raw TSW1 frame bytes.

        Unauthenticated JSON/CSV lines are explicitly rejected as unsupported for TSW1.
        """
        text = line.strip()
        if not text:
            raise TransportError("Empty line")

        if text.startswith("{") or text.startswith("["):
            raise TransportError(
                "Unauthenticated JSON payloads cannot be accepted as signed TSW1 frames"
            )

        if text.upper().startswith("TSW1HEX:"):
            hex_part = text.split(":", 1)[1].strip()
            return self._decode_hex(hex_part)

        if text.upper().startswith("TSW1B64:"):
            b64_part = text.split(":", 1)[1].strip()
            return self._decode_base64(b64_part)

        mode = self.config.transport_mode
        if mode == "hex_line":
            return self._decode_hex(text)
        if mode == "base64_line":
            return self._decode_base64(text)

        # Auto-detect raw hex vs raw base64
        try:
            raw = self._decode_hex(text)
            if raw.startswith(TSW1_MAGIC) or len(raw) >= TSW1_MIN_FRAME_BYTES:
                return raw
        except TransportError:
            pass

        return self._decode_base64(text)

    def extract_frames_from_buffer(self, buffer: bytearray) -> List[Tuple[bytes, str]]:
        """Extract all complete binary/text-line frames from a mutable byte buffer.

        Returns list of (raw_frame_bytes, transport_kind) tuples.
        Raises TransportError on invalid frame length or malformed line encoding after
        consuming the bad record from the buffer so stream recovery can continue.
        """
        extracted: List[Tuple[bytes, str]] = []
        prefix_len = self.config.length_prefix_bytes
        prefix_fmt = "<H" if prefix_len == 2 else "<I"

        while buffer:
            if len(buffer) > self.config.max_frame_bytes * 16:
                raise TransportError(
                    f"Receive buffer exceeded safety limit ({len(buffer)} bytes)"
                )

            mode = self.config.transport_mode
            is_raw_tsw1 = buffer.startswith(TSW1_MAGIC)

            # 1. Explicit or auto-detected length-prefixed binary frame
            if mode == "binary_length_prefixed":
                if len(buffer) < prefix_len:
                    break
                frame_len = struct.unpack_from(prefix_fmt, buffer, 0)[0]
                if frame_len == 0 or frame_len > self.config.max_frame_bytes:
                    del buffer[:prefix_len]
                    raise TransportError(
                        f"Invalid length-prefixed frame size: {frame_len} bytes"
                    )
                if len(buffer) < prefix_len + frame_len:
                    break
                frame = bytes(buffer[prefix_len : prefix_len + frame_len])
                del buffer[: prefix_len + frame_len]
                extracted.append((frame, "binary_length_prefixed"))
                continue

            if mode == "auto" and not is_raw_tsw1 and len(buffer) >= prefix_len + 4:
                candidate_len = struct.unpack_from(prefix_fmt, buffer, 0)[0]
                # Check if bytes right after the length prefix begin with "TSW1"
                if (
                    1 <= candidate_len <= self.config.max_frame_bytes
                    and buffer[prefix_len : prefix_len + 4] == TSW1_MAGIC
                ):
                    if len(buffer) < prefix_len + candidate_len:
                        break
                    frame = bytes(buffer[prefix_len : prefix_len + candidate_len])
                    del buffer[: prefix_len + candidate_len]
                    extracted.append((frame, "binary_length_prefixed"))
                    continue

            # 2. Unprefixed raw binary TSW1 stream (header at offset 0 -> length = 72 + 4*count)
            if is_raw_tsw1 and mode in ("auto", "binary_raw"):
                if len(buffer) < HEADER.size:
                    break
                _, _, _, count = struct.unpack_from("<4sBBH", buffer, 0)
                expected_len = HEADER.size + count * PAIR.size + 32
                if expected_len > self.config.max_frame_bytes or count == 0 or count > 128:
                    # Advance past magic so corrupted header can be rejected cleanly
                    take = min(len(buffer), HEADER.size)
                    bad = bytes(buffer[:take])
                    del buffer[:take]
                    extracted.append((bad, "binary_raw_corrupt"))
                    continue
                if len(buffer) < expected_len:
                    break
                frame = bytes(buffer[:expected_len])
                del buffer[:expected_len]
                extracted.append((frame, "binary_raw"))
                continue

            # 3. Line-delimited hex / base64 transport
            nl_idx = buffer.find(self.config.line_delimiter)
            if nl_idx == -1:
                if len(buffer) > self.config.max_frame_bytes * 2:
                    bad = bytes(buffer)
                    buffer.clear()
                    raise TransportError(
                        f"Unterminated frame line exceeded max size ({len(bad)} bytes)"
                    )
                break

            line_bytes = bytes(buffer[:nl_idx])
            del buffer[: nl_idx + len(self.config.line_delimiter)]
            line_text = line_bytes.decode(self.config.encoding, errors="replace").strip("\r\n ")
            if not line_text:
                if self.config.log_empty_delimiters:
                    extracted.append((b"", "empty_delimiter"))
                continue
            frame = self.decode_line_transport(line_text)
            extracted.append((frame, "line_transport"))

        return extracted

    @staticmethod
    def _decode_hex(text: str) -> bytes:
        compact = "".join(text.split())
        try:
            return bytes.fromhex(compact)
        except ValueError as exc:
            raise TransportError(f"Invalid hex TSW1 line: {exc}") from exc

    @staticmethod
    def _decode_base64(text: str) -> bytes:
        try:
            return base64.b64decode(text.encode("ascii"), validate=True)
        except (binascii.Error, UnicodeEncodeError) as exc:
            raise TransportError(f"Invalid base64 TSW1 line: {exc}") from exc


def compute_expected_frame_size(count: int) -> int:
    """Return canonical TSW1 wire frame length in bytes (72 + 4 * count)."""
    return HEADER.size + count * PAIR.size + 32
