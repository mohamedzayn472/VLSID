"""Configurable simulated measurement and serial frame generator (NO BOARD)."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from config import ProtocolConfig
from protocol import FrameProtocol


@dataclass
class SimulationConfig:
    """Configuration for generating reproducible multi-device/multi-socket trial frames."""

    run_id: str = "SIM_RUN_001"
    devices: Sequence[str] = ("D1", "D2", "D3", "D4")
    sockets: Sequence[str] = ("S1", "S2")
    events: Sequence[str] = ("E1", "E2")
    repeats: int = 5
    e1_trials: Optional[int] = None
    e2_trials: Optional[int] = None
    base_mean: float = 10.0
    device_means: Dict[str, float] = field(
        default_factory=lambda: {
            "D1": 9.85,
            "D2": 10.15,
            "D3": 10.45,
            "D4": 10.75,
        }
    )
    socket_offsets: Dict[str, float] = field(
        default_factory=lambda: {
            "S1": 0.0,
            "S2": 0.12,
        }
    )
    event_offsets: Dict[str, float] = field(
        default_factory=lambda: {
            "E1": 0.0,
            "E2": 0.35,
        }
    )
    noise_std: float = 0.03
    socket_assignments: Optional[Dict[str, Sequence[str]]] = None
    seed: Optional[int] = 42
    start_seq: int = 1
    inject_malformed: int = 0
    inject_duplicates: int = 0


class MeasurementSimulator:
    """Deterministic (when seeded) synthetic frame and measurement generator."""

    def __init__(
        self,
        config: Optional[SimulationConfig] = None,
        protocol_config: Optional[ProtocolConfig] = None,
    ) -> None:
        self.config = config or SimulationConfig()
        self.protocol = FrameProtocol(protocol_config or ProtocolConfig())
        self._rng = random.Random(self.config.seed)

    def reset_seed(self, seed: Optional[int] = None) -> None:
        """Re-initialize internal PRNG for reproducible sequences."""
        target = self.config.seed if seed is None else seed
        self._rng = random.Random(target)

    def sample_value(self, device_id: str, socket_id: str, event: str) -> float:
        """Generate one simulated numeric measurement for (device_id, socket_id, event)."""
        if device_id in self.config.device_means:
            dev_mean = self.config.device_means[device_id]
        else:
            # Deterministic offset for unseen device IDs based on sorted/hash stability
            dev_offset = (sum(ord(ch) for ch in device_id) % 7) * 0.2
            dev_mean = self.config.base_mean + dev_offset

        sock_offset = self.config.socket_offsets.get(socket_id, 0.0)
        evt_offset = self.config.event_offsets.get(event, 0.0)
        noise = self._rng.gauss(0.0, self.config.noise_std) if self.config.noise_std > 0 else 0.0
        return round(dev_mean + sock_offset + evt_offset + noise, 6)

    def generate_frames(self) -> List[dict]:
        """Generate structured frame dictionaries per SimulationConfig."""
        frames: List[dict] = []
        seq = self.config.start_seq
        event_counters: Dict[str, int] = {evt: 0 for evt in self.config.events}

        if self.config.e1_trials is not None or self.config.e2_trials is not None:
            # Explicit trial counts mode (cycles through devices & assigned sockets)
            counts = {
                "E1": int(self.config.e1_trials or 0),
                "E2": int(self.config.e2_trials or 0),
            }
            for event in self.config.events:
                n_trials = counts.get(event, self.config.repeats)
                pairs = self._build_device_socket_pairs()
                if not pairs:
                    continue
                for idx in range(n_trials):
                    device_id, socket_id = pairs[idx % len(pairs)]
                    event_counters[event] = event_counters.get(event, 0) + 1
                    trial_id = f"{event}-{event_counters[event]:05d}"
                    frames.append(
                        {
                            "run_id": self.config.run_id,
                            "seq": seq,
                            "event": event,
                            "socket_id": socket_id,
                            "trial_id": trial_id,
                            "device_id": device_id,
                            "value": self.sample_value(device_id, socket_id, event),
                        }
                    )
                    seq += 1
        else:
            # Full factorial mode: event x device x assigned socket x repeats
            for event in self.config.events:
                for device_id in self.config.devices:
                    assigned = (
                        self.config.socket_assignments.get(device_id, self.config.sockets)
                        if self.config.socket_assignments is not None
                        else self.config.sockets
                    )
                    for socket_id in assigned:
                        for _ in range(self.config.repeats):
                            event_counters[event] = event_counters.get(event, 0) + 1
                            trial_id = f"{event}-{event_counters[event]:05d}"
                            frames.append(
                                {
                                    "run_id": self.config.run_id,
                                    "seq": seq,
                                    "event": event,
                                    "socket_id": socket_id,
                                    "trial_id": trial_id,
                                    "device_id": device_id,
                                    "value": self.sample_value(device_id, socket_id, event),
                                }
                            )
                            seq += 1

        return frames

    def generate_raw_lines(self) -> List[str]:
        """Generate protocol-encoded lines, optionally including malformed/duplicate faults."""
        frames = self.generate_frames()
        lines = [self.protocol.encode(f, include_delimiter=False) for f in frames]

        for _ in range(min(self.config.inject_duplicates, len(lines))):
            dup_line = self._rng.choice(lines)
            lines.append(dup_line)

        malformed_samples = [
            "{bad_json_frame",
            '{"run_id":"SIM","seq":9999,"event":"E9","socket_id":"S1","trial_id":"E9-00001","device_id":"D1","value":1.0}',
            '{"run_id":"SIM","seq":"bad","event":"E1","socket_id":"S1","trial_id":"E1-99999","device_id":"D1","value":1.0}',
            '{"run_id":"SIM","seq":9998,"event":"E1"}',
        ]
        for idx in range(self.config.inject_malformed):
            lines.append(malformed_samples[idx % len(malformed_samples)])

        return lines

    def write_jsonl_file(self, output_path: Path | str) -> Path:
        """Write generated frames to a newline-delimited file and return its path."""
        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        lines = self.generate_raw_lines()
        delimiter = self.protocol.config.delimiter
        with dest.open("w", encoding=self.protocol.config.encoding, newline="") as fh:
            for line in lines:
                fh.write(f"{line}{delimiter}")
        return dest

    def _build_device_socket_pairs(self) -> List[tuple[str, str]]:
        pairs: List[tuple[str, str]] = []
        for device_id in self.config.devices:
            assigned = (
                self.config.socket_assignments.get(device_id, self.config.sockets)
                if self.config.socket_assignments is not None
                else self.config.sockets
            )
            for socket_id in assigned:
                pairs.append((device_id, socket_id))
        return pairs
