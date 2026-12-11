"""Central configuration for ThermoSeal TSW1 receiver, verification, and pilot analysis."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Tuple


PACKAGE_ROOT = Path(__file__).resolve().parent
WORKSPACE_ROOT = PACKAGE_ROOT.parent


def _resolve_thermoseal_root() -> Path:
    """Locate the canonical thermoseal directory without relying on repo folder name or CWD."""
    candidates = (
        WORKSPACE_ROOT / "thermoseal",
        WORKSPACE_ROOT / "VLSID-main" / "thermoseal",
        PACKAGE_ROOT / "thermoseal",
    )
    for candidate in candidates:
        if (candidate / "host" / "verifier.py").exists():
            return candidate
    return candidates[0]


def get_default_user_cache_dir() -> Path:
    """Return a platform-appropriate persistent user cache directory outside the repo and tmp_path."""
    override = os.environ.get("THERMOSEAL_CACHE_DIR", "").strip()
    if override:
        return Path(override)
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
        base = Path(local_app_data) if local_app_data else (Path.home() / "AppData" / "Local")
        return base / "ThermoSeal" / "cache"
    xdg_cache = os.environ.get("XDG_CACHE_HOME", "").strip()
    base = Path(xdg_cache) if xdg_cache else (Path.home() / ".cache")
    return base / "thermoseal"


THERMOSEAL_ROOT = _resolve_thermoseal_root()


@dataclass
class PathsConfig:
    """Filesystem locations for databases, sample data, reports, exports, and firmware."""

    base_dir: Path = PACKAGE_ROOT
    thermoseal_root: Path = THERMOSEAL_ROOT
    database_dir: Path = field(default_factory=lambda: PACKAGE_ROOT / "database")
    data_dir: Path = field(default_factory=lambda: PACKAGE_ROOT / "data")
    reports_dir: Path = field(default_factory=lambda: PACKAGE_ROOT / "reports")
    exports_dir: Path = field(default_factory=lambda: PACKAGE_ROOT / "exports")
    cache_dir: Path = field(default_factory=get_default_user_cache_dir)
    db_path: Path = field(default_factory=lambda: PACKAGE_ROOT / "database" / "v_trials.db")
    freshness_db_path: Path = field(
        default_factory=lambda: PACKAGE_ROOT / "database" / "tsw1_freshness.sqlite"
    )
    log_path: Path = field(default_factory=lambda: PACKAGE_ROOT / "database" / "v_system.log")

    def ensure_directories(self) -> None:
        """Create required runtime directories if they do not exist."""
        for directory in (
            self.database_dir,
            self.data_dir,
            self.reports_dir,
            self.exports_dir,
            self.cache_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)


@dataclass
class SecurityConfig:
    """Cryptographic key and origin configuration (never stores raw secret keys in SQLite)."""

    synthetic_mode: bool = True
    key_env_var: str = "THERMOSEAL_DEVICE_KEY_HEX"
    key_file: Optional[Path] = None
    allow_fixture_key_in_synthetic: bool = True

    def resolve_key_bytes(self, explicit_key: Optional[bytes] = None) -> bytes:
        """Load a 32-byte key from explicit bytes, key_file, env var, or synthetic fixture.

        Never logs key material and blocks PUBLIC_FIXTURE_KEY when synthetic_mode is False.
        """
        from .protocol import PUBLIC_FIXTURE_KEY

        key: Optional[bytes] = None
        if explicit_key is not None:
            key = bytes(explicit_key)
        elif self.key_file is not None:
            key_path = Path(self.key_file)
            if not key_path.exists():
                raise ValueError(f"Key file not found: {key_path}")
            raw = key_path.read_bytes()
            if len(raw) == 32:
                key = raw
            else:
                text = raw.decode("utf-8", errors="ignore").strip()
                try:
                    key = bytes.fromhex(text)
                except ValueError as exc:
                    raise ValueError("Key file must contain 32 raw bytes or 64 hex chars") from exc
        else:
            env_val = os.environ.get(self.key_env_var, "").strip()
            if env_val:
                try:
                    key = bytes.fromhex(env_val)
                except ValueError as exc:
                    raise ValueError(f"{self.key_env_var} must be valid hex") from exc
            elif self.synthetic_mode and self.allow_fixture_key_in_synthetic:
                key = PUBLIC_FIXTURE_KEY
            else:
                raise ValueError(
                    "Missing 32-byte device key: set key_file or env var "
                    f"{self.key_env_var} for real-board mode"
                )

        if len(key) != 32:
            raise ValueError(f"Invalid key length: expected 32 bytes, got {len(key)}")
        if not self.synthetic_mode and key == PUBLIC_FIXTURE_KEY:
            raise ValueError("PUBLIC_FIXTURE_KEY is blocked when synthetic_mode=False (real-board mode)")
        return key


@dataclass
class ProtocolConfig:
    """Configurable TSW1 serial transport framing settings."""

    transport_mode: str = "auto"
    length_prefix_bytes: int = 2
    line_delimiter: bytes = b"\n"
    encoding: str = "utf-8"
    max_frame_bytes: int = 1024
    log_empty_delimiters: bool = False


@dataclass
class SerialConfig:
    """Serial COM port and stream receiver settings (USB VCOM / SCI0 compatible)."""

    port: str = ""
    baud_rate: int = 115200
    timeout_seconds: float = 0.5
    reconnect_delay_seconds: float = 1.0
    max_reconnect_attempts: int = 5
    max_buffer_bytes: int = 16384


@dataclass
class TrialDefaults:
    """Default parameters for unattended E1/E2 attack & pilot trials."""

    e1_count: int = 10
    e2_count: int = 10
    interval_seconds: float = 0.02
    run_id_prefix: str = "RUN"
    devices: Tuple[int, ...] = (1, 2, 3)
    sockets: Tuple[str, ...] = ("S1", "S2")


@dataclass
class AppConfig:
    """Top-level application configuration container."""

    paths: PathsConfig = field(default_factory=PathsConfig)
    security: SecurityConfig = field(default_factory=SecurityConfig)
    protocol: ProtocolConfig = field(default_factory=ProtocolConfig)
    serial: SerialConfig = field(default_factory=SerialConfig)
    trials: TrialDefaults = field(default_factory=TrialDefaults)

    def __post_init__(self) -> None:
        self.paths.ensure_directories()
