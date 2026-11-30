"""Configurable serial frame protocol encoder and parser."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from config import ProtocolConfig


class ProtocolError(ValueError):
    """Raised when a raw serial frame cannot be parsed according to protocol rules."""


@dataclass
class ParsedFrame:
    """Normalized frame representation extracted from a serial line."""

    run_id: Any
    seq: Any
    event: Any
    socket_id: Any
    trial_id: Any
    device_id: Any
    value: Any
    raw_frame: str
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert the parsed frame back into a canonical dictionary."""
        data: Dict[str, Any] = {
            "run_id": self.run_id,
            "seq": self.seq,
            "event": self.event,
            "socket_id": self.socket_id,
            "trial_id": self.trial_id,
            "device_id": self.device_id,
            "value": self.value,
        }
        if self.extra:
            data.update(self.extra)
        return data


class FrameProtocol:
    """Configurable frame parser/encoder supporting newline-delimited JSON and CSV."""

    def __init__(self, config: Optional[ProtocolConfig] = None) -> None:
        self.config = config or ProtocolConfig()
        fmt = self.config.format_type.lower().strip()
        if fmt not in ("jsonl", "csv"):
            raise ValueError(f"Unsupported protocol format_type: {self.config.format_type!r}")
        self.format_type = fmt

    def decode(self, raw_line: str) -> ParsedFrame:
        """Parse a single raw frame string into a ParsedFrame (syntax + field extraction)."""
        if not isinstance(raw_line, str):
            raise ProtocolError("Frame must be a string")

        stripped = raw_line.strip()
        if not stripped:
            raise ProtocolError("Empty frame")

        if self.format_type == "jsonl":
            payload = self._decode_jsonl(stripped)
        else:
            payload = self._decode_csv(stripped)

        return self._extract_fields(payload, raw_line=stripped)

    def encode(self, frame: Dict[str, Any] | ParsedFrame, include_delimiter: bool = True) -> str:
        """Serialize a canonical frame dictionary or ParsedFrame using the configured format."""
        raw_dict = frame.to_dict() if isinstance(frame, ParsedFrame) else dict(frame)
        mapped: Dict[str, Any] = {}
        for canonical_key, wire_key in self.config.field_map.items():
            if canonical_key in raw_dict:
                mapped[wire_key] = raw_dict[canonical_key]

        if self.config.allow_extra_fields:
            for k, v in raw_dict.items():
                if k not in self.config.field_map and k not in mapped:
                    mapped[k] = v

        if self.format_type == "jsonl":
            encoded = json.dumps(mapped, separators=(",", ":"), ensure_ascii=False)
        else:
            buf = io.StringIO()
            writer = csv.writer(buf, lineterminator="")
            writer.writerow([mapped.get(col, "") for col in self.config.csv_columns])
            encoded = buf.getvalue()

        if include_delimiter:
            return f"{encoded}{self.config.delimiter}"
        return encoded

    def _decode_jsonl(self, line: str) -> Dict[str, Any]:
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ProtocolError(f"Malformed JSON: {exc.msg}") from exc

        if not isinstance(obj, dict):
            raise ProtocolError("JSON frame must be an object")
        return obj

    def _decode_csv(self, line: str) -> Dict[str, Any]:
        try:
            rows = list(csv.reader([line]))
        except csv.Error as exc:
            raise ProtocolError(f"Malformed CSV: {exc}") from exc

        if not rows or len(rows[0]) != len(self.config.csv_columns):
            expected = len(self.config.csv_columns)
            actual = len(rows[0]) if rows else 0
            raise ProtocolError(f"CSV field count mismatch: expected {expected}, got {actual}")

        row = rows[0]
        payload: Dict[str, Any] = {}
        for col_name, cell in zip(self.config.csv_columns, row):
            if col_name == "seq":
                try:
                    payload[col_name] = int(cell)
                except ValueError:
                    payload[col_name] = cell
            elif col_name == "value":
                try:
                    payload[col_name] = float(cell)
                except ValueError:
                    payload[col_name] = cell
            else:
                payload[col_name] = cell
        return payload

    def _extract_fields(self, payload: Dict[str, Any], raw_line: str) -> ParsedFrame:
        canonical: Dict[str, Any] = {}
        consumed_wire_keys = set()

        for canonical_key in self.config.required_fields:
            wire_key = self.config.field_map.get(canonical_key, canonical_key)
            if wire_key not in payload:
                raise ProtocolError(f"Missing required field: {canonical_key}")
            canonical[canonical_key] = payload[wire_key]
            consumed_wire_keys.add(wire_key)

        extra: Dict[str, Any] = {}
        if self.config.allow_extra_fields:
            for k, v in payload.items():
                if k not in consumed_wire_keys:
                    extra[k] = v

        return ParsedFrame(
            run_id=canonical.get("run_id"),
            seq=canonical.get("seq"),
            event=canonical.get("event"),
            socket_id=canonical.get("socket_id"),
            trial_id=canonical.get("trial_id"),
            device_id=canonical.get("device_id"),
            value=canonical.get("value"),
            raw_frame=raw_line,
            extra=extra,
        )
