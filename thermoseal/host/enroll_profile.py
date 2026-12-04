"""Build, validate, and evaluate ThermoSeal ts_enrollment profiles from capture/feature CSVs.

Reuses thermoseal/host/identity.py (keeping its >= 2 sensor production evaluation rule
unchanged) and firmware/window.c (ts_analyze) for C-exact feature extraction and matching.
"""
from __future__ import annotations

import argparse
import csv
import ctypes
import hashlib
import json
import math
import os
import platform
import shutil
import statistics
import subprocess
import sys
import threading
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

HOST_DIR = Path(__file__).resolve().parent
THERMOSEAL_ROOT = HOST_DIR.parent
if str(HOST_DIR) not in sys.path:
    sys.path.insert(0, str(HOST_DIR))

from capture_time import validate_time
import identity  # noqa: E402

FEATURE_ORDER: Tuple[str, ...] = identity.FEATURES
FEATURE_UNITS: Tuple[str, ...] = ("ohm", "ohm_per_mw", "s")
TS_PROBE = 1
TS_POOR_FIT = 2
TS_DRIFT = 4
TS_DROPOUT = 8
TS_ID_MISMATCH = 16
TS_UNENROLLED = 32
TS_SYNTHETIC = 64

_DLL_CACHE_LOCK = threading.Lock()
_LOADED_DLL_CACHE: Dict[Path, ctypes.CDLL] = {}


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


def _get_cache_dir() -> Path:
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


def _load_window_lib() -> ctypes.CDLL:
    """Compile (if needed) and load window.c from a persistent user cache directory."""
    cc = shutil.which("gcc") or shutil.which("clang") or shutil.which("cc")
    if not cc:
        raise RuntimeError("a native C11 compiler (gcc or clang) must be on PATH")
    window_h = THERMOSEAL_ROOT / "firmware" / "window.h"
    window_c = THERMOSEAL_ROOT / "firmware" / "window.c"
    hasher = hashlib.sha256()
    for path in (window_h, window_c):
        if path.exists():
            hasher.update(path.read_bytes())
    src_hash = hasher.hexdigest()[:16]
    os_tag = platform.system().lower() or "unknown"
    arch_tag = (platform.machine() or "unknown").lower()
    cc_tag = Path(cc).stem.lower()
    dll_dir = _get_cache_dir() / "native" / f"{os_tag}-{arch_tag}-{cc_tag}-tsw1-enroll-v1-{src_hash}"
    ext = ".dll" if os.name == "nt" else ".so"
    lib_path = (dll_dir / f"window{ext}").resolve()

    with _DLL_CACHE_LOCK:
        if lib_path in _LOADED_DLL_CACHE:
            return _LOADED_DLL_CACHE[lib_path]
        if not lib_path.exists():
            dll_dir.mkdir(parents=True, exist_ok=True)
            cmd = [
                cc, "-shared", "-O2", "-std=c11", "-Wall", "-Wextra", "-Werror",
                str(window_c), "-lm", "-o", str(lib_path),
            ]
            if os.name != "nt":
                cmd.insert(2, "-fPIC")
            env = os.environ.copy()
            env["PATH"] = str(Path(cc).parent) + os.pathsep + env.get("PATH", "")
            subprocess.run(cmd, env=env, check=True)
        lib = ctypes.CDLL(str(lib_path))
        lib.ts_analyze.argtypes = [
            ctypes.POINTER(_TSWindow),
            ctypes.POINTER(_TSFitConfig),
            ctypes.POINTER(_TSEnrollment),
            ctypes.POINTER(_TSHealth),
        ]
        lib.ts_analyze.restype = None
        _LOADED_DLL_CACHE[lib_path] = lib
        return lib


def analyze_samples_c(
    pairs: Sequence[Tuple[int, int]],
    *,
    interval_us: int = 500000,
    resistor_ohm: float = 10000.0,
    reference_v: float = 3.3,
    rms_limit_ohm: float = 12.0,
    min_excursion_ohm: float = 12.0,
    synthetic: bool = False,
    enrollment: Optional[Dict[str, Any]] = None,
    lib: Optional[ctypes.CDLL] = None,
) -> Dict[str, Any]:
    """Run C firmware/window.c ts_analyze() on one sample window."""
    if not 4 <= len(pairs) <= 128:
        raise ValueError(f"window sample count must be 4..128, got {len(pairs)}")

    def _run(clib: ctypes.CDLL) -> Dict[str, Any]:
        win = _TSWindow()
        win.device = 1
        win.boot = 1
        win.sequence = 1
        win.challenge = 1
        win.interval_us = int(interval_us)
        win.count = len(pairs)
        win.flags = TS_SYNTHETIC if synthetic else 0
        for i, (drv, adc) in enumerate(pairs):
            if not (0 <= drv <= 4095 and 0 <= adc <= 4095):
                raise ValueError(f"sample {i} out of 12-bit range: ({drv}, {adc})")
            win.samples[i] = _TSSample(int(drv), int(adc))

        cfg = _TSFitConfig(resistor_ohm, reference_v, rms_limit_ohm, min_excursion_ohm)
        health = _TSHealth(0.0, 0.0, 0)
        if enrollment is not None:
            ts_enr = enrollment["ts_enrollment"]
            validate_ts_enrollment(ts_enr)
            enr_struct = _TSEnrollment(
                (ctypes.c_double * 3)(*ts_enr["center"]),
                (ctypes.c_double * 3)(*ts_enr["spread"]),
                float(ts_enr["distance_limit"]),
                float(ts_enr["allowance"]),
                float(ts_enr["alarm_limit"]),
            )
            enr_ptr = ctypes.byref(enr_struct)
        else:
            enr_ptr = ctypes.POINTER(_TSEnrollment)()

        clib.ts_analyze(ctypes.byref(win), ctypes.byref(cfg), enr_ptr, ctypes.byref(health))
        flags = int(win.flags)
        return {
            "flags": flags,
            "poor_fit": bool(flags & TS_POOR_FIT),
            "drift": bool(flags & TS_DRIFT),
            "dropout": bool(flags & TS_DROPOUT),
            "id_mismatch": bool(flags & TS_ID_MISMATCH),
            "unenrolled": bool(flags & TS_UNENROLLED),
            "synthetic": bool(flags & TS_SYNTHETIC),
            "baseline_mohm": int(win.baseline_mohm),
            "gain_mohm_per_mw": int(win.gain_mohm_per_mw),
            "tau_ms": int(win.tau_ms),
            "baseline_ohm": round(win.baseline_mohm / 1000.0, 3),
            "gain_ohm_per_mw": round(win.gain_mohm_per_mw / 1000.0, 3),
            "tau_s": round(win.tau_ms / 1000.0, 3),
        }

    if lib is not None:
        return _run(lib)
    return _run(_load_window_lib())


def validate_ts_enrollment(ts_enr: Dict[str, Any]) -> None:
    """Validate ts_enrollment fields against firmware/window.c assess() invariants."""
    center = ts_enr.get("center")
    spread = ts_enr.get("spread")
    if not isinstance(center, list) or len(center) != 3:
        raise ValueError("center must have exactly 3 elements [baseline_ohm, gain_ohm_per_mw, tau_s]")
    if not isinstance(spread, list) or len(spread) != 3:
        raise ValueError("spread must have exactly 3 elements")
    for idx, val in enumerate(center):
        if not isinstance(val, (int, float)) or not math.isfinite(val) or val <= 0:
            raise ValueError(f"center[{idx}] must be positive and finite, got {val!r}")
    for idx, val in enumerate(spread):
        if not isinstance(val, (int, float)) or not math.isfinite(val) or val <= 0:
            raise ValueError(f"spread[{idx}] must be positive and finite, got {val!r}")
    for key in ("distance_limit", "alarm_limit"):
        val = ts_enr.get(key)
        if not isinstance(val, (int, float)) or not math.isfinite(val) or val <= 0:
            raise ValueError(f"{key} must be positive and finite, got {val!r}")
    allowance = ts_enr.get("allowance")
    if not isinstance(allowance, (int, float)) or not math.isfinite(allowance) or allowance < 0:
        raise ValueError(f"allowance must be finite and >= 0, got {allowance!r}")


def _parse_capture_row(row: Dict[str, str], has_timestamp: bool, previous: dict) -> Tuple[Tuple[str, str, str, str, str, str, int], Tuple[int, int, int]]:
    origin = (row.get("origin") or "").strip()
    run_id = (row.get("run_id") or "").strip()
    session = (row.get("session") or "").strip()
    split = (row.get("split") or "").strip()
    sensor_id = (row.get("sensor_id") or "").strip()
    condition = (row.get("condition") or "").strip()
    if origin not in {"board", "synthetic"}:
        raise ValueError(f"invalid origin {origin!r} in run_id={run_id!r}")
    if split not in {"enroll", "test"}:
        raise ValueError(f"invalid split {split!r} in run_id={run_id!r}")
    if not all([run_id, session, sensor_id, condition]):
        raise ValueError(f"missing required metadata in capture CSV row for run_id={run_id!r}")
    if has_timestamp and not (row.get("timestamp_utc") or "").strip():
        raise ValueError(f"missing timestamp_utc in run_id={run_id!r}")
    try:
        interval_us = int((row.get("interval_us") or "").strip())
        sample_idx = int((row.get("sample_index") or "").strip())
        drive_code = int((row.get("drive_code") or "").strip())
        adc_code = int((row.get("adc_code") or "").strip())
    except ValueError as exc:
        raise ValueError(f"non-integer sample field in run_id={run_id!r}") from exc
    if interval_us <= 0:
        raise ValueError(f"interval_us must be > 0 in run_id={run_id!r}, got {interval_us}")
    if sample_idx < 0:
        raise ValueError(f"sample_index must be >= 0 in run_id={run_id!r}, got {sample_idx}")
    if not (0 <= drive_code <= 4095 and 0 <= adc_code <= 4095):
        raise ValueError(
            f"12-bit code out of range 0..4095 in run_id={run_id!r} sample {sample_idx}: "
            f"({drive_code}, {adc_code})"
        )
    if has_timestamp:
        validate_time(row, previous, run_id, sample_idx, interval_us)
    key = (origin, run_id, session, split, sensor_id, condition, interval_us)
    return key, (sample_idx, drive_code, adc_code)


def extract_features_from_capture_csv(
    capture_csv: Path,
    *,
    resistor_ohm: float = 10000.0,
    reference_v: float = 3.3,
    rms_limit_ohm: float = 12.0,
    min_excursion_ohm: float = 12.0,
) -> List[Dict[str, str]]:
    """Convert raw sample-level capture CSV rows into identity.csv-compatible feature rows."""
    grouped: Dict[Tuple[str, str, str, str, str, str, int], List[Tuple[int, int, int]]] = defaultdict(list)
    run_keys: Dict[str, Tuple[str, str, str, str, str, str, int]] = {}
    with capture_csv.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        fieldnames = set(reader.fieldnames or [])
        required = {
            "origin", "run_id", "session", "split", "sensor_id",
            "condition", "sample_index", "interval_us", "drive_code", "adc_code",
        }
        missing = required - fieldnames
        if missing:
            raise ValueError(f"capture CSV missing required columns: {sorted(missing)}")
        previous = {}
        has_timestamp = "timestamp_utc" in fieldnames
        for row in reader:
            if None in row:
                raise ValueError("malformed CSV row with extra delimiter fields")
            key, sample = _parse_capture_row(row, has_timestamp, previous)
            run_id = key[1]
            prev_key = run_keys.setdefault(run_id, key)
            if prev_key != key:
                raise ValueError(f"conflicting metadata within run_id={run_id!r}")
            grouped[key].append(sample)

    if not grouped:
        raise ValueError("capture CSV contains no sample rows")

    lib = _load_window_lib()
    out_rows: List[Dict[str, str]] = []
    for (origin, run_id, session, split, sensor_id, condition, interval_us), samples in grouped.items():
        samples.sort(key=lambda item: item[0])
        indices = [s[0] for s in samples]
        if indices != list(range(len(samples))):
            raise ValueError(f"non-contiguous sample_index sequence in run_id={run_id}")
        pairs = [(d, a) for _, d, a in samples]
        res = analyze_samples_c(
            pairs,
            interval_us=interval_us,
            resistor_ohm=resistor_ohm,
            reference_v=reference_v,
            rms_limit_ohm=rms_limit_ohm,
            min_excursion_ohm=min_excursion_ohm,
            synthetic=(origin == "synthetic"),
            lib=lib,
        )
        valid = not res["poor_fit"] and not res["dropout"]
        out_rows.append({
            "origin": origin,
            "run_id": run_id,
            "session": session,
            "split": split,
            "sensor": sensor_id,
            "condition": condition,
            "quality": "valid" if valid else "invalid",
            "baseline_ohm": f"{res['baseline_ohm']:.3f}",
            "gain_ohm_per_mw": f"{res['gain_ohm_per_mw']:.3f}",
            "tau_s": f"{res['tau_s']:.3f}",
        })
    return out_rows


def build_profile_from_feature_rows(
    rows: List[Dict[str, str]],
    *,
    sensor_id: str,
    floors: Tuple[float, float, float],
    distance_limit: float,
    allowance: float,
    alarm_limit: float,
    profile_version: int = 1,
    single_sensor_bench: bool = False,
) -> Dict[str, Any]:
    """Compute a validated ts_enrollment profile reusing identity.py math."""
    if len(floors) != 3 or any(not math.isfinite(f) or f <= 0 for f in floors):
        raise ValueError("three positive finite spread floors required")
    origins = {r["origin"].strip() for r in rows}
    if len(origins) != 1 or not origins.issubset({"board", "synthetic"}):
        raise ValueError("rows must have exactly one valid origin ('board' or 'synthetic')")
    origin = next(iter(origins))

    sensors_in_enroll = {r["sensor"].strip() for r in rows if r["split"].strip() == "enroll"}
    eval_report = None
    if not single_sensor_bench and len(sensors_in_enroll) >= 2 and any(
        r["split"].strip() == "test" for r in rows
    ):
        eval_report = identity.evaluate(rows, distance_limit, floors)
        if sensor_id not in eval_report["templates"]:
            raise ValueError(f"sensor {sensor_id!r} not found in identity.py templates")
        center, spread = eval_report["templates"][sensor_id]
        enroll_rows = [
            r for r in rows
            if r["sensor"].strip() == sensor_id and r["split"].strip() == "enroll" and r["quality"].strip() == "valid"
        ]
    else:
        if not single_sensor_bench and len(sensors_in_enroll) < 2:
            raise ValueError(
                "production identity evaluation requires >= 2 enrolled sensors; "
                "pass --single-sensor-bench for initial 1-sensor bench enrollment"
            )
        enroll_rows = []
        seen_runs = set()
        for r in rows:
            run_id = r["run_id"].strip()
            if run_id in seen_runs:
                raise ValueError(f"duplicate run_id {run_id!r}")
            seen_runs.add(run_id)
            if r["sensor"].strip() == sensor_id and r["split"].strip() == "enroll" and r["quality"].strip() == "valid":
                feats = tuple(float(r[k]) for k in FEATURE_ORDER)
                if any(not math.isfinite(v) or v <= 0 for v in feats):
                    raise ValueError(f"invalid enrollment feature in run_id={run_id}")
                enroll_rows.append(r)
        if len(enroll_rows) < 2:
            raise ValueError("each sensor needs at least two valid enrollment windows")
        obs = [tuple(float(r[k]) for k in FEATURE_ORDER) for r in enroll_rows]
        cols = list(zip(*obs))
        center = [statistics.mean(col) for col in cols]
        spread = [max(statistics.stdev(col), floor) for col, floor in zip(cols, floors)]

    ts_enr = {
        "center": [round(x, 6) for x in center],
        "spread": [round(x, 6) for x in spread],
        "distance_limit": float(distance_limit),
        "allowance": float(allowance),
        "alarm_limit": float(alarm_limit),
    }
    validate_ts_enrollment(ts_enr)
    c_init = (
        f"static const ts_enrollment TS_ENROLL_{sensor_id.replace('-', '_')} = {{\n"
        f"    .center = {{{ts_enr['center'][0]:.6f}, {ts_enr['center'][1]:.6f}, {ts_enr['center'][2]:.6f}}},\n"
        f"    .spread = {{{ts_enr['spread'][0]:.6f}, {ts_enr['spread'][1]:.6f}, {ts_enr['spread'][2]:.6f}}},\n"
        f"    .distance_limit = {ts_enr['distance_limit']:.6f},\n"
        f"    .allowance = {ts_enr['allowance']:.6f},\n"
        f"    .alarm_limit = {ts_enr['alarm_limit']:.6f}\n"
        f"}};"
    )
    return {
        "test_data": origin == "synthetic",
        "origin": origin,
        "sensor_id": sensor_id,
        "profile_version": profile_version,
        "mode": "single_sensor_bench" if single_sensor_bench else "multi_sensor_identity",
        "feature_order": list(FEATURE_ORDER),
        "units": list(FEATURE_UNITS),
        "spread_floors": list(floors),
        "enrollment_window_count": len(enroll_rows),
        "enrollment_run_ids": [r["run_id"].strip() for r in enroll_rows],
        "ts_enrollment": ts_enr,
        "c_struct_initializer": c_init,
        "identity_eval_summary": eval_report["conditions"] if eval_report else None,
    }


def validate_profile_metadata(profile: Dict[str, Any]) -> None:
    """Verify profile schema version, feature order, units, and ts_enrollment fields."""
    if not isinstance(profile, dict):
        raise ValueError("profile must be a JSON object")
    if profile.get("profile_version") != 1:
        raise ValueError(f"unsupported profile_version: {profile.get('profile_version')!r}")
    if tuple(profile.get("feature_order") or ()) != FEATURE_ORDER:
        raise ValueError(
            f"feature_order mismatch: expected {list(FEATURE_ORDER)}, got {profile.get('feature_order')!r}"
        )
    if tuple(profile.get("units") or ()) != FEATURE_UNITS:
        raise ValueError(
            f"units mismatch: expected {list(FEATURE_UNITS)}, got {profile.get('units')!r}"
        )
    if not isinstance(profile.get("sensor_id"), str) or not profile["sensor_id"].strip():
        raise ValueError("profile missing valid sensor_id")
    if profile.get("origin") not in {"board", "synthetic"}:
        raise ValueError(f"profile has invalid origin: {profile.get('origin')!r}")
    ts_enr = profile.get("ts_enrollment")
    if not isinstance(ts_enr, dict):
        raise ValueError("profile missing ts_enrollment")
    validate_ts_enrollment(ts_enr)


def check_window_against_profile(
    profile: Dict[str, Any],
    *,
    capture_csv: Optional[Path] = None,
    run_id: Optional[str] = None,
    features: Optional[Tuple[float, float, float]] = None,
) -> Dict[str, Any]:
    """Evaluate a window against a saved ts_enrollment profile (C ts_analyze if CSV given)."""
    validate_profile_metadata(profile)
    ts_enr = profile["ts_enrollment"]
    c_res = None
    if capture_csv is not None:
        selected: List[Tuple[int, int, int]] = []
        selected_key: Optional[Tuple[str, str, str, str, str, str, int]] = None
        with capture_csv.open(newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            fieldnames = set(reader.fieldnames or [])
            required = {
                "origin", "run_id", "session", "split", "sensor_id",
                "condition", "sample_index", "interval_us", "drive_code", "adc_code",
            }
            missing = required - fieldnames
            if missing:
                raise ValueError(f"capture CSV missing required columns: {sorted(missing)}")
            previous = {}
            has_timestamp = "timestamp_utc" in fieldnames
            for row in reader:
                if None in row:
                    raise ValueError("malformed CSV row with extra delimiter fields")
                row_run_id = (row.get("run_id") or "").strip()
                if run_id is None or row_run_id == run_id:
                    key, sample = _parse_capture_row(row, has_timestamp, previous)
                    if selected_key is None:
                        run_id = key[1]
                        selected_key = key
                    elif key != selected_key:
                        if key[1] != run_id:
                            continue
                        raise ValueError(f"conflicting metadata within run_id={run_id!r}")
                    selected.append(sample)
        if not selected or selected_key is None:
            raise ValueError(f"no samples found in {capture_csv} for run_id={run_id!r}")
        selected.sort(key=lambda item: item[0])
        if [s[0] for s in selected] != list(range(len(selected))):
            raise ValueError(f"non-contiguous sample_index sequence in run_id={run_id!r}")
        origin = selected_key[0]
        interval_us = selected_key[6]
        if origin != profile["origin"]:
            raise ValueError(
                f"origin mismatch: profile expects {profile['origin']!r}, CSV has {origin!r}"
            )
        c_res = analyze_samples_c(
            [(d, a) for _, d, a in selected],
            interval_us=interval_us,
            synthetic=(origin == "synthetic"),
            enrollment=profile,
        )
        feat_vec = (c_res["baseline_ohm"], c_res["gain_ohm_per_mw"], c_res["tau_s"])
    elif features is not None:
        if len(features) != 3 or any(not math.isfinite(v) or v <= 0 for v in features):
            raise ValueError(f"features must be 3 positive finite numbers, got {features!r}")
        feat_vec = features
    else:
        raise ValueError("supply either --capture-csv or --features")

    lim = float(ts_enr["distance_limit"])
    if c_res is not None and (c_res["dropout"] or c_res["poor_fit"]):
        return {
            "sensor_id": profile["sensor_id"],
            "origin": profile["origin"],
            "run_id": run_id,
            "features": dict(zip(FEATURE_ORDER, feat_vec)),
            "z_scores": None,
            "distance": None,
            "distance_limit": lim,
            "verdict": "INVALID",
            "c_ts_analyze": c_res,
        }
    if c_res is not None and c_res["unenrolled"]:
        return {
            "sensor_id": profile["sensor_id"],
            "origin": profile["origin"],
            "run_id": run_id,
            "features": dict(zip(FEATURE_ORDER, feat_vec)),
            "z_scores": None,
            "distance": None,
            "distance_limit": lim,
            "verdict": "UNENROLLED",
            "c_ts_analyze": c_res,
        }

    z = [(v - c) / s for v, c, s in zip(feat_vec, ts_enr["center"], ts_enr["spread"])]
    dist2 = sum(zi * zi for zi in z)
    dist = math.sqrt(dist2)
    verdict = "MISMATCH" if dist2 > lim * lim else "MATCH"
    if c_res is not None and c_res["id_mismatch"] != (verdict == "MISMATCH"):
        raise AssertionError("C assess() and Python distance check disagreed")
    return {
        "sensor_id": profile["sensor_id"],
        "origin": profile["origin"],
        "run_id": run_id,
        "features": dict(zip(FEATURE_ORDER, feat_vec)),
        "z_scores": [round(zi, 6) for zi in z],
        "distance": round(dist, 6),
        "distance_limit": lim,
        "verdict": verdict,
        "c_ts_analyze": c_res,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ext = sub.add_parser("extract-csv", help="Extract identity.csv rows from raw capture CSV via window.c")
    p_ext.add_argument("capture_csv", type=Path)
    p_ext.add_argument("--out-csv", type=Path, required=True)

    p_bld = sub.add_parser("build-profile", help="Build and validate ts_enrollment JSON profile")
    p_bld.add_argument("input_csv", type=Path, help="identity.csv-format or raw capture CSV (with --raw)")
    p_bld.add_argument("--raw", action="store_true", help="Input CSV contains raw samples to analyze via window.c")
    p_bld.add_argument("--sensor", required=True, help="Target sensor_id to enroll")
    p_bld.add_argument("--spread-floors", type=float, nargs=3, required=True)
    p_bld.add_argument("--distance-limit", type=float, required=True)
    p_bld.add_argument("--allowance", type=float, default=0.5)
    p_bld.add_argument("--alarm-limit", type=float, default=3.0)
    p_bld.add_argument("--single-sensor-bench", action="store_true")
    p_bld.add_argument("--out-json", type=Path, required=True)
    p_bld.add_argument("--out-identity-csv", type=Path, help="Optional extracted identity.csv path")

    p_chk = sub.add_parser("check-window", help="Check a capture window or feature vector against a profile")
    p_chk.add_argument("profile_json", type=Path)
    p_chk.add_argument("--capture-csv", type=Path)
    p_chk.add_argument("--run-id")
    p_chk.add_argument("--features", type=float, nargs=3)

    args = parser.parse_args(argv)
    try:
        if args.cmd == "extract-csv":
            rows = extract_features_from_capture_csv(args.capture_csv)
            args.out_csv.parent.mkdir(parents=True, exist_ok=True)
            with args.out_csv.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
                writer.writeheader()
                writer.writerows(rows)
            print(json.dumps({"extracted_rows": len(rows), "out_csv": str(args.out_csv)}, indent=2))
            return 0

        if args.cmd == "build-profile":
            if args.raw:
                rows = extract_features_from_capture_csv(args.input_csv)
                if args.out_identity_csv:
                    args.out_identity_csv.parent.mkdir(parents=True, exist_ok=True)
                    with args.out_identity_csv.open("w", newline="", encoding="utf-8") as fh:
                        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
                        writer.writeheader()
                        writer.writerows(rows)
            else:
                with args.input_csv.open(newline="", encoding="utf-8-sig") as fh:
                    reader = csv.DictReader(fh)
                    req = {"origin", "run_id", "session", "split", "sensor", "condition", "quality", *FEATURE_ORDER}
                    missing = req - set(reader.fieldnames or [])
                    if missing:
                        raise ValueError(f"feature CSV missing required columns: {sorted(missing)}")
                    rows = list(reader)
                if not rows:
                    raise ValueError("feature CSV contains no rows")
            profile = build_profile_from_feature_rows(
                rows,
                sensor_id=args.sensor,
                floors=tuple(args.spread_floors),
                distance_limit=args.distance_limit,
                allowance=args.allowance,
                alarm_limit=args.alarm_limit,
                single_sensor_bench=args.single_sensor_bench,
            )
            profile["source_csv_sha256"] = hashlib.sha256(args.input_csv.read_bytes()).hexdigest()
            args.out_json.parent.mkdir(parents=True, exist_ok=True)
            args.out_json.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
            print(json.dumps(profile, indent=2))
            return 0

        if args.cmd == "check-window":
            profile = json.loads(args.profile_json.read_text(encoding="utf-8"))
            res = check_window_against_profile(
                profile,
                capture_csv=args.capture_csv,
                run_id=args.run_id,
                features=tuple(args.features) if args.features else None,
            )
            print(json.dumps(res, indent=2))
            return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
