"""Central configuration for the V (NO BOARD) PC serial receiver & analysis system."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Tuple


PACKAGE_ROOT = Path(__file__).resolve().parent


@dataclass
class PathsConfig:
    """Filesystem locations for databases, sample data, reports, and exports."""

    base_dir: Path = PACKAGE_ROOT
    database_dir: Path = field(default_factory=lambda: PACKAGE_ROOT / "database")
    data_dir: Path = field(default_factory=lambda: PACKAGE_ROOT / "data")
    reports_dir: Path = field(default_factory=lambda: PACKAGE_ROOT / "reports")
    exports_dir: Path = field(default_factory=lambda: PACKAGE_ROOT / "exports")
    db_path: Path = field(default_factory=lambda: PACKAGE_ROOT / "database" / "v_trials.db")
    log_path: Path = field(default_factory=lambda: PACKAGE_ROOT / "database" / "v_system.log")

    def ensure_directories(self) -> None:
        """Create required runtime directories if they do not exist."""
        for directory in (
            self.database_dir,
            self.data_dir,
            self.reports_dir,
            self.exports_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)


@dataclass
class ProtocolConfig:
    """Configurable serial frame protocol settings."""

    format_type: str = "jsonl"  # Supported: "jsonl", "csv"
    delimiter: str = "\n"
    encoding: str = "utf-8"
    valid_events: Tuple[str, ...] = ("E1", "E2")
    required_fields: Tuple[str, ...] = (
        "run_id",
        "seq",
        "event",
        "socket_id",
        "trial_id",
        "device_id",
        "value",
    )
    # Maps canonical field names -> incoming key names in JSON payload
    field_map: Dict[str, str] = field(
        default_factory=lambda: {
            "run_id": "run_id",
            "seq": "seq",
            "event": "event",
            "socket_id": "socket_id",
            "trial_id": "trial_id",
            "device_id": "device_id",
            "value": "value",
        }
    )
    # Column order when format_type == "csv"
    csv_columns: Tuple[str, ...] = (
        "run_id",
        "seq",
        "event",
        "socket_id",
        "trial_id",
        "device_id",
        "value",
    )
    allow_extra_fields: bool = True


@dataclass
class SerialConfig:
    """Serial COM port and stream receiver settings."""

    port: str = ""
    baud_rate: int = 115200
    timeout_seconds: float = 0.5
    reconnect_delay_seconds: float = 1.0
    max_reconnect_attempts: int = 5
    max_line_bytes: int = 16384


@dataclass
class TrialDefaults:
    """Default parameters for unattended E1/E2 trial execution."""

    e1_count: int = 20
    e2_count: int = 20
    interval_seconds: float = 0.05
    run_id_prefix: str = "RUN"
    devices: Tuple[str, ...] = ("D1", "D2", "D3")
    sockets: Tuple[str, ...] = ("S1", "S2")


@dataclass
class AppConfig:
    """Top-level application configuration container."""

    paths: PathsConfig = field(default_factory=PathsConfig)
    protocol: ProtocolConfig = field(default_factory=ProtocolConfig)
    serial: SerialConfig = field(default_factory=SerialConfig)
    trials: TrialDefaults = field(default_factory=TrialDefaults)

    def __post_init__(self) -> None:
        self.paths.ensure_directories()
