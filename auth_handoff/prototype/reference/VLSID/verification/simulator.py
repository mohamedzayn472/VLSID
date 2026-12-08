"""TSW1 binary frame simulator backed by canonical C firmware/window.c with shared DLL cache."""

from __future__ import annotations

import ctypes
import hashlib
import hmac
import math
import os
import platform
import random
import shutil
import subprocess
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from .config import THERMOSEAL_ROOT, get_default_user_cache_dir
from .protocol import HEADER, PAIR, PUBLIC_FIXTURE_KEY


TS_PROBE = 1
TS_POOR_FIT = 2
TS_DRIFT = 4
TS_DROPOUT = 8
TS_ID_MISMATCH = 16
TS_UNENROLLED = 32
TS_SYNTHETIC = 64

BUILD_VERSION = "tsw1-c11-O2-v1"

_DLL_CACHE_LOCK = threading.Lock()
_LOADED_DLL_CACHE: Dict[Path, ctypes.CDLL] = {}


class SimulatorBuildError(RuntimeError):
    """Raised when compiling the native ThermoSeal window.c library fails or compiler is absent."""


class _TSSample(ctypes.Structure):
    _fields_ = [("drive", ctypes.c_uint16), ("adc", ctypes.c_uint16)]


class _TSWindow(ctypes.Structure):
    _fields_ = [
        ("device", ctypes.c_uint32),
        ("boot", ctypes.c_uint32),
        ("sequence", ctypes.c_uint32),
        ("challenge", ctypes.c_uint32),
        ("interval_us", ctypes.c_uint32),
        ("baseline_mohm", ctypes.c_uint32),
        ("gain_mohm_per_mw", ctypes.c_uint32),
        ("tau_ms", ctypes.c_uint32),
        ("count", ctypes.c_uint16),
        ("flags", ctypes.c_uint8),
        ("samples", _TSSample * 128),
    ]


class _TSFitConfig(ctypes.Structure):
    _fields_ = [
        ("resistor_ohm", ctypes.c_double),
        ("reference_v", ctypes.c_double),
        ("rms_limit_ohm", ctypes.c_double),
        ("min_excursion_ohm", ctypes.c_double),
    ]


class _TSEnrollment(ctypes.Structure):
    _fields_ = [
        ("center", ctypes.c_double * 3),
        ("spread", ctypes.c_double * 3),
        ("distance_limit", ctypes.c_double),
        ("allowance", ctypes.c_double),
        ("alarm_limit", ctypes.c_double),
    ]


class _TSHealth(ctypes.Structure):
    _fields_ = [
        ("positive", ctypes.c_double),
        ("negative", ctypes.c_double),
        ("dropouts", ctypes.c_uint32),
    ]


def _compute_source_digest(window_c: Path, window_h: Path) -> str:
    hasher = hashlib.sha256()
    for path in (window_h, window_c):
        if path.exists():
            hasher.update(path.read_bytes())
    return hasher.hexdigest()[:16]


def get_shared_dll_cache_dir(
    base_cache_dir: Optional[Path] = None,
    compiler_name: str = "cc",
) -> Path:
    """Build deterministic persistent cache path keyed by OS, arch, compiler, and source hash."""
    root = Path(base_cache_dir) if base_cache_dir is not None else get_default_user_cache_dir()
    window_c = THERMOSEAL_ROOT / "firmware" / "window.c"
    window_h = THERMOSEAL_ROOT / "firmware" / "window.h"
    src_hash = _compute_source_digest(window_c, window_h)
    os_tag = platform.system().lower() or "unknown"
    arch_tag = (platform.machine() or "unknown").lower()
    cc_tag = Path(compiler_name).stem.lower()
    key_dir = f"{os_tag}-{arch_tag}-{cc_tag}-{BUILD_VERSION}-{src_hash}"
    return root / "native" / key_dir


def _configure_dll_signatures(lib: ctypes.CDLL) -> None:
    lib.ts_analyze.argtypes = [
        ctypes.POINTER(_TSWindow),
        ctypes.POINTER(_TSFitConfig),
        ctypes.POINTER(_TSEnrollment),
        ctypes.POINTER(_TSHealth),
    ]
    lib.ts_analyze.restype = None
    lib.ts_encode.argtypes = [
        ctypes.POINTER(_TSWindow),
        ctypes.POINTER(ctypes.c_uint8),
        ctypes.c_size_t,
    ]
    lib.ts_encode.restype = ctypes.c_size_t


def load_shared_window_dll(
    cache_root: Optional[Path] = None,
    *,
    require_compiler: bool = False,
    compiler_finder=shutil.which,
) -> Tuple[Optional[ctypes.CDLL], Optional[Path], bool]:
    """Compile (if needed) and load window.c from the shared persistent user cache.

    Returns (ctypes.CDLL | None, dll_path | None, compiled_now).
    Never unloads or deletes an already-loaded Windows DLL handle.
    """
    window_c = THERMOSEAL_ROOT / "firmware" / "window.c"
    if not window_c.exists():
        if require_compiler:
            raise SimulatorBuildError(f"Canonical firmware source not found: {window_c}")
        return None, None, False

    cc = compiler_finder("gcc") or compiler_finder("clang") or compiler_finder("cc")
    cc_name = cc or "default"
    dll_dir = get_shared_dll_cache_dir(cache_root, compiler_name=cc_name)
    ext = ".dll" if os.name == "nt" else ".so"
    lib_path = dll_dir / f"tsw1_window{ext}"

    with _DLL_CACHE_LOCK:
        # 1. Reuse already-loaded in-process CDLL if cached
        resolved_path = lib_path.resolve()
        if resolved_path in _LOADED_DLL_CACHE:
            return _LOADED_DLL_CACHE[resolved_path], resolved_path, False

        compiled_now = False
        if not resolved_path.exists():
            if not cc:
                if require_compiler:
                    raise SimulatorBuildError(
                        "No C11 compiler (gcc, clang, or cc) found on PATH to compile window.c"
                    )
                return None, None, False

            dll_dir.mkdir(parents=True, exist_ok=True)
            cmd = [
                cc,
                "-shared",
                "-O2",
                "-std=c11",
                "-Wall",
                "-Wextra",
                "-Werror",
                str(window_c),
                "-lm",
                "-o",
                str(resolved_path),
            ]
            if os.name != "nt":
                cmd.insert(2, "-fPIC")
            env = os.environ.copy()
            env["PATH"] = str(Path(cc).parent) + os.pathsep + env.get("PATH", "")
            proc = subprocess.run(cmd, env=env, capture_output=True, text=True)
            if proc.returncode != 0:
                raise SimulatorBuildError(
                    f"Failed to compile {window_c} with {cc}: {proc.stderr.strip() or proc.stdout.strip()}"
                )
            compiled_now = True

        lib = ctypes.CDLL(str(resolved_path))
        _configure_dll_signatures(lib)
        _LOADED_DLL_CACHE[resolved_path] = lib
        return lib, resolved_path, compiled_now


@dataclass
class SensorProfile:
    """Physical/synthetic parameters for one simulated NTC sensor unit."""

    device_id: int
    sensor_id: str
    baseline_ohm: float
    gain_ohm_per_mw: float
    tau_s: float


DEFAULT_PILOT_SENSORS: Tuple[SensorProfile, ...] = (
    SensorProfile(1, "N01", 9860.0, 345.0, 3.30),
    SensorProfile(2, "N02", 9980.0, 390.0, 3.85),
    SensorProfile(3, "N03", 10110.0, 435.0, 4.40),
)


@dataclass
class SimulationConfig:
    """Configuration for deterministic TSW1 binary frame synthesis."""

    run_id: str = "SIM_PILOT_001"
    sensors: Sequence[SensorProfile] = DEFAULT_PILOT_SENSORS
    sockets: Sequence[str] = ("S1", "S2")
    sessions: Sequence[str] = ("SESSION-1", "SESSION-2")
    cycles_per_sensor: int = 20
    reseat_every_n_cycles: int = 10
    socket_offset_ohm: Dict[str, float] = field(default_factory=lambda: {"S1": 0.0, "S2": 2.5})
    reseat_sigma_ohm: float = 1.2
    cycle_noise_jitter: float = 0.35
    dropout_rate: float = 0.0
    poor_fit_rate: float = 0.0
    interval_us: int = 500000
    sample_count: int = 96
    boot_id: int = 1
    synthetic: bool = True
    seed: int = 8200


class TSW1Simulator:
    """Synthesizes authentic signed TSW1 binary frames using shared-cached C ts_analyze()+ts_encode()."""

    def __init__(
        self,
        *,
        key: Optional[bytes] = None,
        cache_dir: Optional[Path] = None,
        require_c_firmware: bool = False,
        compiler_finder=shutil.which,
    ) -> None:
        self.key = bytes(key) if key is not None else PUBLIC_FIXTURE_KEY
        if len(self.key) != 32:
            raise ValueError("Simulator key must be 32 bytes")
        self.cache_dir = Path(cache_dir) if cache_dir is not None else get_default_user_cache_dir()
        self._closed = False
        self._lock = threading.RLock()
        self._workers: List[threading.Thread] = []
        self._health_by_device: Dict[int, _TSHealth] = {}
        self._lib, self.dll_path, self.compiled_on_init = load_shared_window_dll(
            self.cache_dir,
            require_compiler=require_c_firmware,
            compiler_finder=compiler_finder,
        )

    def __enter__(self) -> "TSW1Simulator":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def register_worker(self, thread: threading.Thread) -> None:
        """Track a worker thread so close() joins it before shutting down simulator resources."""
        with self._lock:
            self._workers.append(thread)

    def close(self, timeout: float = 2.0) -> None:
        """Deterministically join worker threads and release instance references (never deletes DLL)."""
        with self._lock:
            workers = list(self._workers)
            self._workers.clear()
        for t in workers:
            if t.is_alive() and t.ident != threading.get_ident():
                t.join(timeout=timeout)
        with self._lock:
            self._closed = True
            self._health_by_device.clear()
            self._lib = None

    @property
    def is_closed(self) -> bool:
        return self._closed

    @property
    def uses_c_firmware(self) -> bool:
        """True when thermoseal/firmware/window.c compiled and loaded cleanly."""
        return self._lib is not None

    @staticmethod
    def synthesize_drive_adc_pairs(
        baseline_ohm: float,
        gain_ohm_per_mw: float,
        tau_s: float,
        *,
        seed: int,
        count: int = 96,
        interval_us: int = 500000,
        jitter: float = 0.0,
        dropout_index: Optional[int] = None,
    ) -> List[Tuple[int, int]]:
        """Generate (drive, adc) pairs matching thermoseal/host/preflight.py thermal model."""
        rng = random.Random(seed)
        heat = 0.0
        drive = 0
        dt = interval_us / 1_000_000.0
        pairs: List[Tuple[int, int]] = []
        for i in range(count):
            if i % 8 == 0:
                drive = rng.choice([1200, 1950, 2900, 3500])
            resistance = max(100.0, baseline_ohm - gain_ohm_per_mw * heat)
            volts = (3.3 * drive / 4095.0) * resistance / (10000.0 + resistance)
            adc_raw = volts / 3.3 * 4095.0 + (rng.uniform(-jitter, jitter) if jitter > 0 else 0.0)
            adc = max(1, min(4094, round(adc_raw)))
            if dropout_index is not None and i == dropout_index:
                adc = 0
            pairs.append((drive, adc))
            power_mw = 1000.0 * volts * volts / resistance
            heat += -math.expm1(-dt / max(0.01, tau_s)) * (power_mw - heat)
        return pairs

    def build_signed_frame(
        self,
        *,
        device: int,
        boot: int,
        seq: int,
        challenge: int,
        pairs: Sequence[Tuple[int, int]],
        interval_us: int = 500000,
        synthetic: bool = True,
        enrollment: Optional[Tuple[Tuple[float, float, float], Tuple[float, float, float], float]] = None,
        key: Optional[bytes] = None,
    ) -> bytes:
        """Analyze samples via C ts_analyze() (or fallback), encode TSW1 payload, and HMAC sign."""
        with self._lock:
            if self._closed:
                raise RuntimeError("TSW1Simulator is closed")
            signing_key = bytes(key) if key is not None else self.key
            count = len(pairs)
            if not 4 <= count <= 128:
                raise ValueError(f"TSW1 analysis requires 4..128 samples, got {count}")

            if self._lib is not None:
                payload = self._analyze_and_encode_c(
                    device=device,
                    boot=boot,
                    seq=seq,
                    challenge=challenge,
                    pairs=pairs,
                    interval_us=interval_us,
                    synthetic=synthetic,
                    enrollment=enrollment,
                )
            else:
                payload = self._analyze_and_encode_py(
                    device=device,
                    boot=boot,
                    seq=seq,
                    challenge=challenge,
                    pairs=pairs,
                    interval_us=interval_us,
                    synthetic=synthetic,
                    enrollment=enrollment,
                )

            tag = hmac.digest(signing_key, payload, "sha256")
            return payload + tag

    def build_fixed_resistor_attack_frame(
        self,
        *,
        device: int,
        boot: int,
        seq: int,
        challenge: int,
        resistor_ohm: float = 10000.0,
        seed: int = 8207,
        synthetic: bool = True,
        enrollment: Optional[Tuple[Tuple[float, float, float], Tuple[float, float, float], float]] = None,
        key: Optional[bytes] = None,
    ) -> bytes:
        """Generate an E1 fixed-resistor spoofing TSW1 frame (gain=0, zero self-heating)."""
        pairs = self.synthesize_drive_adc_pairs(
            baseline_ohm=resistor_ohm,
            gain_ohm_per_mw=0.0,
            tau_s=4.0,
            seed=seed,
            jitter=0.0,
        )
        return self.build_signed_frame(
            device=device,
            boot=boot,
            seq=seq,
            challenge=challenge,
            pairs=pairs,
            synthetic=synthetic,
            enrollment=enrollment,
            key=key,
        )

    def build_impostor_unit_frame(
        self,
        *,
        device: int,
        boot: int,
        seq: int,
        challenge: int,
        impostor_baseline_ohm: float = 10300.0,
        impostor_gain: float = 400.0,
        impostor_tau_s: float = 4.0,
        enrollment_center: Tuple[float, float, float] = (10000.0, 400.0, 4.0),
        enrollment_spread: Tuple[float, float, float] = (20.0, 70.0, 1.0),
        distance_limit: float = 4.0,
        seed: int = 8205,
        synthetic: bool = True,
        key: Optional[bytes] = None,
    ) -> bytes:
        """Generate an authenticated window from a swapped/impostor unit triggering TS_ID_MISMATCH."""
        pairs = self.synthesize_drive_adc_pairs(
            baseline_ohm=impostor_baseline_ohm,
            gain_ohm_per_mw=impostor_gain,
            tau_s=impostor_tau_s,
            seed=seed,
        )
        return self.build_signed_frame(
            device=device,
            boot=boot,
            seq=seq,
            challenge=challenge,
            pairs=pairs,
            synthetic=synthetic,
            enrollment=(enrollment_center, enrollment_spread, distance_limit),
            key=key,
        )

    def _analyze_and_encode_c(
        self,
        *,
        device: int,
        boot: int,
        seq: int,
        challenge: int,
        pairs: Sequence[Tuple[int, int]],
        interval_us: int,
        synthetic: bool,
        enrollment: Optional[Tuple[Tuple[float, float, float], Tuple[float, float, float], float]],
    ) -> bytes:
        assert self._lib is not None
        win = _TSWindow()
        win.device = int(device)
        win.boot = int(boot)
        win.sequence = int(seq)
        win.challenge = int(challenge)
        win.interval_us = int(interval_us)
        win.count = len(pairs)
        win.flags = TS_SYNTHETIC if synthetic else 0
        for idx, (drv, adc) in enumerate(pairs):
            win.samples[idx] = _TSSample(int(drv), int(adc))

        fit_cfg = _TSFitConfig(10000.0, 3.3, 12.0, 12.0)
        health = self._health_by_device.setdefault(int(device), _TSHealth(0.0, 0.0, 0))

        if enrollment is not None:
            center, spread, dist_lim = enrollment
            enr = _TSEnrollment(
                (ctypes.c_double * 3)(*center),
                (ctypes.c_double * 3)(*spread),
                float(dist_lim),
                0.5,
                3.0,
            )
            enr_ptr = ctypes.byref(enr)
        else:
            enr_ptr = ctypes.POINTER(_TSEnrollment)()

        self._lib.ts_analyze(
            ctypes.byref(win),
            ctypes.byref(fit_cfg),
            enr_ptr,
            ctypes.byref(health),
        )
        buf = (ctypes.c_uint8 * (HEADER.size + 4 * len(pairs)))()
        encoded_len = self._lib.ts_encode(ctypes.byref(win), buf, ctypes.sizeof(buf))
        if encoded_len == 0:
            raise ValueError("C ts_encode failed")
        return bytes(buf[:encoded_len])

    @staticmethod
    def _analyze_and_encode_py(
        *,
        device: int,
        boot: int,
        seq: int,
        challenge: int,
        pairs: Sequence[Tuple[int, int]],
        interval_us: int,
        synthetic: bool,
        enrollment: Optional[Tuple[Tuple[float, float, float], Tuple[float, float, float], float]],
    ) -> bytes:
        """Pure-Python fallback mirroring firmware/window.c ts_analyze() + ts_encode()."""
        flags = (TS_SYNTHETIC if synthetic else 0) | TS_PROBE | TS_UNENROLLED | TS_POOR_FIT
        base_mohm = gain_mohm = tau_ms = 0
        r_list: List[float] = []
        p_list: List[float] = []
        dropout = False
        for drv, adc in pairs:
            if adc == 0 or drv > 4095 or adc >= drv:
                flags |= TS_DROPOUT
                dropout = True
                break
            r = 10000.0 * adc / (drv - adc)
            v = adc * 3.3 / 4095.0
            p = 1000.0 * v * v / r
            r_list.append(r)
            p_list.append(p)

        if not dropout:
            dt = interval_us / 1_000_000.0
            best = float("inf")
            best_base = best_gain = best_tau = excursion = 0.0
            for k in range(33):
                tau = dt * (2.0 ** (k / 4.0 - 1.0))
                alpha = -math.expm1(-dt / tau)
                x = mean_x = mean_y = xx = xy = yy = xmax = 0.0
                for i, (r_val, p_val) in enumerate(zip(r_list, p_list)):
                    dx = x - mean_x
                    dy = r_val - mean_y
                    mean_x += dx / (i + 1)
                    mean_y += dy / (i + 1)
                    xx += dx * (x - mean_x)
                    xy += dx * (r_val - mean_y)
                    yy += dy * (r_val - mean_y)
                    xmax = max(xmax, x)
                    x += alpha * (p_val - x)
                if xx <= 0 or xy >= 0:
                    continue
                gain = -xy / xx
                rms = math.sqrt(max(0.0, yy + gain * xy) / len(pairs))
                if rms < best:
                    best = rms
                    best_gain = gain
                    best_base = mean_y + gain * mean_x
                    best_tau = tau
                    excursion = gain * xmax
            if (
                best <= 12.0
                and excursion >= 12.0
                and best_base > 0
                and best_gain > 0
                and best_tau > 0
                and max(best_base, best_gain, best_tau) <= 4294967.0
            ):
                base_mohm = int(best_base * 1000.0 + 0.5)
                gain_mohm = int(best_gain * 1000.0 + 0.5)
                tau_ms = int(best_tau * 1000.0 + 0.5)
                flags &= ~TS_POOR_FIT
                if enrollment is not None:
                    center, spread, dist_lim = enrollment
                    feats = (base_mohm / 1000.0, gain_mohm / 1000.0, tau_ms / 1000.0)
                    dist2 = sum(((f - c) / s) ** 2 for f, c, s in zip(feats, center, spread))
                    flags &= ~TS_UNENROLLED
                    if dist2 > dist_lim * dist_lim:
                        flags |= TS_ID_MISMATCH

        header = HEADER.pack(
            b"TSW1",
            1,
            flags,
            len(pairs),
            int(device),
            int(boot),
            int(seq),
            int(challenge),
            int(interval_us),
            base_mohm,
            gain_mohm,
            tau_ms,
        )
        body = b"".join(PAIR.pack(int(d), int(a)) for d, a in pairs)
        return header + body
