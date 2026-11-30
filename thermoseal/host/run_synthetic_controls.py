"""Generate and score labeled synthetic controls using the portable C analyzer."""
import argparse
import csv
import hashlib
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from identity import evaluate as evaluate_identity
from verifier import HEADER, PAIR

ROOT = Path(__file__).resolve().parents[1]

SYNTHETIC_UNITS = [
    ("N01", "SYN-LOT-A", 9860.0, 345.0, 3.3),
    ("N02", "SYN-LOT-A", 9940.0, 375.0, 3.6),
    ("N03", "SYN-LOT-A", 10020.0, 405.0, 3.9),
    ("N04", "SYN-LOT-A", 10100.0, 435.0, 4.2),
    ("N05", "SYN-LOT-B", 9900.0, 450.0, 3.4),
    ("N06", "SYN-LOT-B", 9980.0, 360.0, 4.4),
    ("N07", "SYN-LOT-B", 10060.0, 420.0, 3.7),
    ("N08", "SYN-LOT-B", 10150.0, 385.0, 4.6),
]


def synthesize_window(baseline, gain, tau_s, seed, *, jitter=0.0, dropout_idx=None):
    rng = random.Random(seed)
    heat = 0.0
    drive = 0
    pairs = []
    for i in range(96):
        if i % 8 == 0:
            drive = rng.choice([1200, 1950, 2900, 3500])
        resistance = baseline - gain * heat
        volts = (3.3 * drive / 4095.0) * resistance / (10000.0 + resistance)
        adc = round(volts / 3.3 * 4095.0 + (rng.uniform(-jitter, jitter) if jitter > 0 else 0.0))
        adc = max(1, min(4094, adc))
        pairs.append((drive, 0 if dropout_idx == i else adc))
        power_mw = 1000.0 * volts * volts / resistance
        heat += -math.expm1(-0.5 / tau_s) * (power_mw - heat)
    return pairs


def run_c_analyzer(exe_path, compiler_env, windows):
    lines = []
    for seq, pairs in enumerate(windows, 1):
        lines.append(f"{seq} {len(pairs)}")
        lines.extend(f"{d} {a}" for d, a in pairs)
    payloads = subprocess.run(
        [str(exe_path)],
        input=("\n".join(lines) + "\n").encode("ascii"),
        capture_output=True,
        env=compiler_env,
        check=True,
    ).stdout
    offset = 0
    results = []
    for pairs in windows:
        size = HEADER.size + PAIR.size * len(pairs)
        payload = payloads[offset:offset + size]
        offset += size
        magic, ver, flags, n, dev, boot, seq, chal, dt, base, gain, tau = HEADER.unpack_from(payload)
        assert magic == b"TSW1" and ver == 1 and n == len(pairs)
        results.append(dict(
            sequence=seq,
            flags=flags,
            poor_fit=bool(flags & 2),
            drift=bool(flags & 4),
            dropout=bool(flags & 8),
            id_mismatch=bool(flags & 16),
            unenrolled=bool(flags & 32),
            baseline_ohm=base / 1000.0,
            gain_ohm_per_mw=gain / 1000.0,
            tau_s=tau / 1000.0,
        ))
    assert offset == len(payloads)
    return results


def build_controls(work, output):
    cc = shutil.which("gcc") or shutil.which("clang") or shutil.which("cc")
    if not cc:
        raise RuntimeError("a native C11 compiler (gcc or clang) must be on PATH")
    compiler_env = os.environ.copy()
    compiler_env["PATH"] = str(Path(cc).parent) + os.pathsep + compiler_env["PATH"]
    exe = work / ("fixture.exe" if os.name == "nt" else "fixture")
    subprocess.run(
        [cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
         str(ROOT / "firmware/window.c"), str(ROOT / "host/fixture_driver.c"),
         "-lm", "-o", str(exe)],
        env=compiler_env,
        check=True,
    )

    # 1. Labeled 8-unit synthetic identity dataset across enroll and two test conditions.
    base_seed = 9100
    window_specs = []
    raw_windows = []
    for u_idx, (unit, lot, base_r, gain, tau) in enumerate(SYNTHETIC_UNITS):
        # Enrollment sessions (2 windows each in S1 and S2 -> 4 per unit)
        for sess_idx, sess in enumerate(("syn-enroll-S1", "syn-enroll-S2")):
            for rep in range(2):
                s = base_seed + u_idx * 100 + sess_idx * 10 + rep
                raw_windows.append(synthesize_window(base_r, gain, tau, s, jitter=0.5))
                window_specs.append((unit, lot, sess, "enroll", "room", "nominal"))
        # Held-out room test session (2 valid + 1 dropout + 1 fixed-resistor per unit)
        for rep in range(2):
            s = base_seed + 1000 + u_idx * 10 + rep
            raw_windows.append(synthesize_window(base_r, gain, tau, s, jitter=0.5))
            window_specs.append((unit, lot, "syn-test-room-S3", "test", "room", "nominal"))
        raw_windows.append(synthesize_window(base_r, gain, tau, base_seed + 1200 + u_idx, dropout_idx=32))
        window_specs.append((unit, lot, "syn-test-room-S3", "test", "room", "dropout"))
        raw_windows.append(synthesize_window(base_r, 0.0, tau, base_seed + 1300 + u_idx, jitter=0.5))
        window_specs.append((unit, lot, "syn-test-room-S3", "test", "room", "fixed_resistor"))
        # Held-out shifted temperature condition (model NTC cooling shift: +45 Ohm, valid windows)
        for rep in range(2):
            s = base_seed + 2000 + u_idx * 10 + rep
            raw_windows.append(synthesize_window(base_r + 45.0, gain, tau, s, jitter=0.5))
            window_specs.append((unit, lot, "syn-test-temp2-S4", "test", "temp2_shifted", "shifted"))

    analyzed = run_c_analyzer(exe, compiler_env, raw_windows)
    rows = []
    for idx, ((unit, lot, sess, split, cond, kind), res) in enumerate(zip(window_specs, analyzed), 1):
        valid = not res["poor_fit"] and not res["dropout"]
        rows.append(dict(
            origin="synthetic",
            run_id=f"SYN-CTL-ID-{idx:03d}",
            session=sess,
            split=split,
            sensor=unit,
            condition=cond,
            quality="valid" if valid else "invalid",
            baseline_ohm=f"{res['baseline_ohm']:.3f}",
            gain_ohm_per_mw=f"{res['gain_ohm_per_mw']:.3f}",
            tau_s=f"{res['tau_s']:.3f}",
        ))

    # Evaluate using identity.py with two thresholds (valid-only vs full including invalid rows).
    id_report_full = evaluate_identity(rows, threshold=3.5, floors=(15.0, 25.0, 0.35))
    valid_only_rows = [r for r in rows if r["split"] == "enroll" or r["quality"] == "valid"]
    id_report_valid_only = evaluate_identity(valid_only_rows, threshold=3.5, floors=(15.0, 25.0, 0.35))

    # Negative check: split leakage and mixed origin must raise ValueError.
    leak_rows = [dict(r) for r in rows]
    leak_rows[-1]["session"] = "syn-enroll-S1"
    leakage_rejected = False
    try:
        evaluate_identity(leak_rows, threshold=3.5, floors=(15.0, 25.0, 0.35))
    except ValueError:
        leakage_rejected = True
    assert leakage_rejected

    mixed_rows = [dict(r) for r in rows]
    mixed_rows[-1]["origin"] = "board"
    mixed_rejected = False
    try:
        evaluate_identity(mixed_rows, threshold=3.5, floors=(15.0, 25.0, 0.35))
    except ValueError:
        mixed_rejected = True
    assert mixed_rejected

    # 2. Trace A: 1,000-window clean synthetic stability trace (synthetic <= 1/1000 FA check).
    clean_trace = [synthesize_window(10000.0, 400.0, 4.0, 9500 + i, jitter=0.5) for i in range(1000)]
    clean_res = run_c_analyzer(exe, compiler_env, clean_trace)
    clean_false_alarms = sum(1 for r in clean_res if r["drift"] or r["id_mismatch"] or r["poor_fit"])

    # 3. Trace B: Slow series-resistance drift (+10 Ohm/step after 10 clean windows), CUSUM vs fixed threshold.
    drift_trace = [synthesize_window(10000.0, 400.0, 4.0, 9800 + i, jitter=0.5) for i in range(10)]
    for step in range(1, 16):
        drift_trace.append(synthesize_window(10000.0 + 10.0 * step, 400.0, 4.0, 9850 + step, jitter=0.5))
    drift_res = run_c_analyzer(exe, compiler_env, drift_trace)
    cusum_first = next((i + 1 for i, r in enumerate(drift_res) if r["drift"]), None)
    fixed_50_first = next((i + 1 for i, r in enumerate(drift_res) if abs(r["baseline_ohm"] - 10000.0) >= 50.0), None)
    fixed_100_first = next((i + 1 for i, r in enumerate(drift_res) if abs(r["baseline_ohm"] - 10000.0) >= 100.0), None)

    # 4. Trace C: Identity-gated CUSUM verification (replaces old T-01 poisoning behavior).
    #    (a) Clean history -> impostor (different_unit) -> genuine recovery:
    #        different_unit sets TS_ID_MISMATCH only and must NOT latch TS_DRIFT into recovery.
    gated_clean = [
        synthesize_window(10000.0, 400.0, 4.0, 9900, jitter=0.5),   # 1: genuine baseline
        synthesize_window(10300.0, 400.0, 4.0, 9901, jitter=0.5),   # 2: impostor / swapped unit
        synthesize_window(10000.0, 400.0, 4.0, 9902, jitter=0.5),   # 3: genuine recovery
    ]
    gated_control = [
        synthesize_window(10000.0, 400.0, 4.0, 9900, jitter=0.5),
        synthesize_window(10000.0, 400.0, 4.0, 9903, jitter=0.5),
        synthesize_window(10000.0, 400.0, 4.0, 9902, jitter=0.5),
    ]
    c_gated = run_c_analyzer(exe, compiler_env, gated_clean)
    c_ctrl = run_c_analyzer(exe, compiler_env, gated_control)
    assert c_gated[1]["id_mismatch"] and not c_gated[1]["drift"]
    assert not c_gated[2]["drift"] and not c_gated[2]["id_mismatch"]
    assert not c_ctrl[2]["drift"] and not c_ctrl[2]["id_mismatch"]

    #    (b) Prior genuine drift -> impostor -> dropout -> fixed_resistor -> recovery:
    #        different_unit flags mismatch without drift, and genuine prior drift is preserved.
    prior_drift_seq = [
        synthesize_window(10000.0, 400.0, 4.0, 8200, jitter=0.0),
        synthesize_window(10020.0, 400.0, 4.0, 8202, jitter=0.0),
        synthesize_window(10040.0, 400.0, 4.0, 8203, jitter=0.0),
        synthesize_window(10060.0, 400.0, 4.0, 8204, jitter=0.0),
        synthesize_window(10300.0, 400.0, 4.0, 8205, jitter=0.0),
        synthesize_window(10000.0, 400.0, 4.0, 8206, dropout_idx=32),
        synthesize_window(10000.0, 0.0,   4.0, 8207, jitter=0.0),
        synthesize_window(10000.0, 400.0, 4.0, 8208, jitter=0.0),
    ]
    c_prior = run_c_analyzer(exe, compiler_env, prior_drift_seq)
    assert c_prior[3]["drift"]
    assert c_prior[4]["id_mismatch"] and not c_prior[4]["drift"]
    assert c_prior[5]["dropout"] and c_prior[6]["poor_fit"]
    assert c_prior[7]["drift"] and not c_prior[7]["id_mismatch"]

    health_summary = dict(
        origin="synthetic",
        disclaimer="Software pipeline verification only; enlarged 400 Ohm/mW synthetic gain provides no physical separation evidence.",
        clean_1000_windows=dict(
            windows=1000,
            false_alarms=clean_false_alarms,
            false_alarm_rate=clean_false_alarms / 1000.0,
        ),
        series_drift_10ohm_per_step=dict(
            onset_window=11,
            cusum_detect_window=cusum_first,
            fixed_50ohm_detect_window=fixed_50_first,
            fixed_100ohm_detect_window=fixed_100_first,
        ),
        identity_gated_cusum_check=dict(
            clean_history_impostor_id_mismatch=c_gated[1]["id_mismatch"],
            clean_history_impostor_drift=c_gated[1]["drift"],
            clean_history_recovery_drift_latched=c_gated[2]["drift"],
            clean_control_recovery_drift_latched=c_ctrl[2]["drift"],
            prior_drift_impostor_id_mismatch=c_prior[4]["id_mismatch"],
            prior_drift_impostor_drift=c_prior[4]["drift"],
            prior_drift_preserved_on_recovery=c_prior[7]["drift"],
            note="assess() in firmware/window.c returns on TS_ID_MISMATCH before updating CUSUM, preventing impostor poisoning while preserving genuine prior drift.",
        ),
    )

    output.mkdir(parents=True, exist_ok=True)
    csv_path = output / "identity_controls.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    id_report = dict(
        origin="synthetic",
        disclaimer="Synthetic 8-unit dataset (enlarged toy gains) scored via host/identity.py after C ts_analyze() extraction.",
        negative_checks=dict(split_leakage_rejected=leakage_rejected, mixed_origin_rejected=mixed_rejected),
        full_with_invalid_controls=id_report_full,
        valid_windows_only=id_report_valid_only,
    )
    (output / "identity_report.json").write_text(json.dumps(id_report, indent=2) + "\n", encoding="utf-8")
    (output / "health_and_ticket_t01.json").write_text(json.dumps(health_summary, indent=2) + "\n", encoding="utf-8")

    files = sorted(p for p in output.iterdir() if p.name != "manifest.json")
    manifest = dict(
        origin="synthetic",
        run_id="SYN-CTL-V1",
        compiler=subprocess.check_output([cc, "--version"], text=True).splitlines()[0],
        seed_base=base_seed,
        disclaimer="Synthetic software controls only; provides no evidence of physical bead separability or board isolation.",
        sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
    )
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("PASS: synthetic controls evaluated and saved to", output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="thermoseal-ctl-") as tmp:
        build_controls(Path(tmp), args.output)
