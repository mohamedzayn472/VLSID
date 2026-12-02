"""Build portable C, run deterministic host checks, and optionally save synthetic evidence."""
import argparse
import csv
import hashlib
import hmac
import json
import math
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from verifier import HEADER, PAIR, PUBLIC_FIXTURE_KEY, verify

ROOT = Path(__file__).resolve().parents[1]
CASES = [("normal", 10000), ("jitter", 10000), ("series_step_1", 10020),
         ("series_step_2", 10040), ("series_step_3", 10060), ("different_unit", 10300),
         ("dropout", 10000), ("fixed_resistor", 10000), ("recovery", 10000)]


def samples(name, baseline, seed):
    rng = random.Random(seed)
    heat = 0.0
    drive = 0
    result = []
    for i in range(96):
        if i % 8 == 0:
            drive = rng.choice([1200, 1950, 2900, 3500])
        gain = 0 if name == "fixed_resistor" else 400
        resistance = baseline - gain * heat
        volts = (3.3 * drive / 4095) * resistance / (10000 + resistance)
        adc = round(volts / 3.3 * 4095 + (rng.uniform(-0.5, 0.5) if name == "jitter" else 0))
        result.append((drive, 0 if name == "dropout" and i == 32 else adc))
        power_mw = 1000 * volts * volts / resistance
        heat += -math.expm1(-0.5 / 4) * (power_mw - heat)
    return result


def expect_rejection(frame, key, db, message, *, synthetic=True):
    try:
        verify(frame, key, 1, db, synthetic=synthetic)
    except ValueError as exc:
        if message not in str(exc):
            raise AssertionError(f"expected {message}, got {exc}") from exc
    else:
        raise AssertionError(f"missing rejection: {message}")


def require(ok, label):
    if not ok:
        raise AssertionError(label)


def signed(payload):
    return payload + hmac.digest(PUBLIC_FIXTURE_KEY, payload, "sha256")


def run_fixture(exe, compiler_env, windows):
    lines = []
    for seq, pairs in enumerate(windows, 1):
        lines.append(f"{seq} {len(pairs)}")
        lines.extend(f"{drive} {adc}" for drive, adc in pairs)
    return subprocess.run([str(exe)], input=("\n".join(lines) + "\n").encode("ascii"),
                          capture_output=True, env=compiler_env, check=True).stdout


def check_uart_framing(exe, compiler_env, frame):
    for count in (1, 128):
        header = bytearray(frame[:HEADER.size])
        struct.pack_into("<H", header, 6, count)
        boundary = signed(bytes(header) + bytes(count * PAIR.size))
        packet = subprocess.run([str(exe)], input=boundary, capture_output=True,
                                env=compiler_env, check=True).stdout
        require(packet == struct.pack("<H", len(boundary)) + boundary,
                "UART frame length boundary and signed bytes")
    packet = subprocess.run([str(exe)], input=frame, capture_output=True,
                            env=compiler_env, check=True).stdout
    require(packet == struct.pack("<H", len(frame)) + frame, "UART canonical frame round trip")
    for malformed in (frame[:-1], b"junk" + frame[4:], frame[:4] + b"\x02" + frame[5:],
                      frame[:6] + b"\x00\x00" + frame[8:], frame + bytes(585)):
        result = subprocess.run([str(exe)], input=malformed, capture_output=True, env=compiler_env)
        require(result.returncode == 2 and not result.stdout, "UART malformed frame rejection")


def run(work, output):
    subprocess.run([sys.executable, "-B", str(ROOT / "host/check_identity.py")], check=True)
    cc = shutil.which("gcc") or shutil.which("clang") or shutil.which("cc")
    if not cc:
        raise RuntimeError("a native C11 compiler (gcc or clang) must be on PATH")
    exe = work / ("fixture.exe" if os.name == "nt" else "fixture")
    build = [cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", str(ROOT / "firmware/window.c"),
             str(ROOT / "host/fixture_driver.c"), "-lm", "-o", str(exe)]
    compiler_env = os.environ.copy()
    compiler_env["PATH"] = str(Path(cc).parent) + os.pathsep + compiler_env["PATH"]
    subprocess.run(build, env=compiler_env, check=True)
    uart_test = work / ("uart-fixture.exe" if os.name == "nt" else "uart-fixture")
    subprocess.run([cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                    str(ROOT / "ra6e2_trustzone/non_secure/uart_frame.c"),
                    str(ROOT / "host/uart_fixture.c"), "-o", str(uart_test)],
                   env=compiler_env, check=True)
    service_test = work / ("capture-check.exe" if os.name == "nt" else "capture-check")
    subprocess.run([cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                    str(ROOT / "firmware/window.c"), str(ROOT / "firmware/capture.c"),
                    str(ROOT / "host/check_capture.c"), "-lm", "-o", str(service_test)],
                   env=compiler_env, check=True)
    subprocess.run([str(service_test)], env=compiler_env, check=True)
    fault_test = work / ("fault-detection-check.exe" if os.name == "nt" else "fault-detection-check")
    subprocess.run([cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-I", str(ROOT / "firmware"),
                    str(ROOT / "firmware/fault_detection.c"),
                    str(ROOT / "host/tests/test_fault_detection.c"), "-o", str(fault_test)],
                   env=compiler_env, check=True)
    subprocess.run([str(fault_test)], env=compiler_env, check=True)
    # Proposed alarm policy + Secure-application adapter dry run (host/synthetic).
    alarm_test = work / ("alarm-policy-check.exe" if os.name == "nt" else "alarm-policy-check")
    subprocess.run([cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-I", str(ROOT / "firmware"),
                    str(ROOT / "firmware/fault_detection.c"),
                    str(ROOT / "firmware/alarm_policy.c"),
                    str(ROOT / "firmware/fault_monitor.c"),
                    str(ROOT / "host/tests/test_alarm_policy.c"), "-o", str(alarm_test)],
                   env=compiler_env, check=True)
    subprocess.run([str(alarm_test)], env=compiler_env, check=True)
    # The proposed Secure wiring must also compile warning-free.
    wiring_test = work / ("fault-wiring-check.exe" if os.name == "nt" else "fault-wiring-check")
    subprocess.run([cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-I", str(ROOT / "firmware"),
                    str(ROOT / "firmware/fault_detection.c"),
                    str(ROOT / "firmware/alarm_policy.c"),
                    str(ROOT / "firmware/fault_monitor.c"),
                    str(ROOT / "host/tests/check_fault_monitor_build.c"),
                    "-o", str(wiring_test)], env=compiler_env, check=True)
    subprocess.run([str(wiring_test)], env=compiler_env, check=True)
    firmware_test = work / ("firmware-check.exe" if os.name == "nt" else "firmware-check")
    subprocess.run([cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                    str(ROOT / "firmware/window.c"), str(ROOT / "firmware/capture.c"),
                    str(ROOT / "firmware/hmac_sha256.c"), str(ROOT / "firmware/gateway.c"),
                    str(ROOT / "host/check_firmware.c"), "-lm", "-o", str(firmware_test)],
                   env=compiler_env, check=True)
    isolation_test = work / ("isolation-check.exe" if os.name == "nt" else "isolation-check")
    subprocess.run([cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                    str(ROOT / "firmware/window.c"), str(ROOT / "firmware/capture.c"),
                    str(ROOT / "firmware/hmac_sha256.c"), str(ROOT / "firmware/gateway.c"),
                    str(ROOT / "isolation/isolation_test.c"), str(ROOT / "isolation/check_isolation.c"),
                    "-lm", "-o", str(isolation_test)],
                   env=compiler_env, check=True)
    inputs = [samples(name, baseline, 8200 + i) for i, (name, baseline) in enumerate(CASES)]
    data = run_fixture(exe, compiler_env, inputs)
    db = work / "freshness.sqlite"
    offset = 0
    reports, frames = [], []
    for seq, ((name, _), pairs) in enumerate(zip(CASES, inputs), 1):
        size = HEADER.size + PAIR.size * len(pairs)
        payload = data[offset:offset + size]
        offset += size
        frame = signed(payload)
        report = verify(frame, PUBLIC_FIXTURE_KEY, 1, db, synthetic=True)
        require(report["sequence"] == seq and report["challenge"] == seq, "sequence/challenge")
        require(pairs == list(PAIR.iter_unpack(payload[HEADER.size:])), "C/Python sample agreement")
        report["fixture"] = name
        reports.append(report)
        frames.append(frame)
    require(offset == len(data), "C payload lengths")
    normal = reports[0]
    check_uart_framing(uart_test, compiler_env, frames[0])
    ref_normal_path = work / "normal_ref.bin"
    ref_normal_path.write_bytes(frames[0])
    subprocess.run([str(firmware_test), str(ref_normal_path)], env=compiler_env, check=True)
    iso_run = subprocess.run([str(isolation_test)], capture_output=True, text=True, env=compiler_env, check=True)
    require("PASS: B1 (5/5 exposed), C1 (13/13 blocked + Secure canary & intact frame), and RAZ-WI verified." in iso_run.stdout,
            "isolation harness summary")
    require(normal["sha256"] == "ecf8958bcc905625a316afd60e14a9b2acafb81f7855f23f1b2de566ae93dbea",
            "version 1 reference frame digest")
    require(abs(normal["baseline_mohm"] / 1000 - 10000) < 10 and
            abs(normal["gain_mohm_per_mw"] / 1000 - 400) < 70 and
            abs(normal["tau_ms"] / 1000 - 4) < 1, "recovery of known synthetic parameters")
    require(set(normal["flags"]) == {"probe", "synthetic"}, "normal state")
    require("poor_fit" not in reports[1]["flags"], "jitter fit")
    require("drift" in reports[4]["flags"], "CUSUM series step")
    require(set(reports[5]["flags"]) == {"probe", "identity_mismatch", "synthetic"},
            "a mismatched window reports only the identity fault")
    require({"dropout", "poor_fit", "unenrolled"} <= set(reports[6]["flags"]), "dropout")
    require("poor_fit" in reports[7]["flags"], "no thermal dynamics")
    require("poor_fit" not in reports[8]["flags"], "fit after dropout")
    require("drift" in reports[8]["flags"], "an identity mismatch must preserve prior genuine drift")
    case_inputs = {name: pairs for (name, _), pairs in zip(CASES, inputs)}
    clean_sequence = [case_inputs[name] for name in ("normal", "different_unit", "recovery")]
    clean_data = run_fixture(exe, compiler_env, clean_sequence)
    recovery_offset = sum(HEADER.size + PAIR.size * len(pairs) for pairs in clean_sequence[:2])
    clean_normal_flags = HEADER.unpack_from(clean_data)[2]
    clean_recovery_flags = HEADER.unpack_from(clean_data, recovery_offset)[2]
    require(clean_recovery_flags == clean_normal_flags, "a mismatch alone must leave genuine recovery clean")
    require(hmac.digest(bytes([11])*20, b"Hi There", "sha256").hex() ==
            "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7",
            "RFC 4231 case 1")
    frame = frames[-1]
    expect_rejection(frame, PUBLIC_FIXTURE_KEY, db, "stale")
    changed = bytearray(frame)
    changed[5] ^= 4
    expect_rejection(changed, PUBLIC_FIXTURE_KEY, db, "tag mismatch")
    expect_rejection(frame[:19], PUBLIC_FIXTURE_KEY, db, "frame size")
    expect_rejection(frame, bytes(32), db, "tag mismatch")
    expect_rejection(frame, PUBLIC_FIXTURE_KEY, db, "dedicated", synthetic=False)
    fresh = bytearray(frame[:-32])
    struct.pack_into("<II", fresh, 12, 2, 0)
    malformed = bytearray(fresh)
    struct.pack_into("<H", malformed, 6, 1)
    expect_rejection(signed(malformed), PUBLIC_FIXTURE_KEY, db, "count mismatch")
    verify(signed(fresh), PUBLIC_FIXTURE_KEY, 1, db, synthetic=True)
    expect_rejection(frame, PUBLIC_FIXTURE_KEY, db, "stale")
    print("PASS: native C build, portable fault detector, proposed alarm policy + Secure wiring, "
          "nine synthetic windows, feature and fault checks, "
          "wire agreement, UART framing, C RFC 4231 HMAC, CMSE gateway bounds, C1/B1 isolation harness, "
          "invalid input, restart freshness and reboot ordering.")
    if output:
        output.mkdir(parents=True, exist_ok=False)
        for (name, _), record in zip(CASES, frames):
            (output / (name + ".bin")).write_bytes(record)
        with (output / "samples.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["origin", "fixture", "sample_index", "drive_code", "adc_code"])
            for (name, _), pairs in zip(CASES, inputs):
                writer.writerows(("synthetic", name, i, *pair) for i, pair in enumerate(pairs))
        files = sorted(output.iterdir())
        manifest = dict(origin="synthetic", compiler=subprocess.check_output(
            [cc, "--version"], text=True).splitlines()[0], seed_first=8200,
            model="first-order toy, deliberately enlarged thermal gain", windows=reports,
            sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files})
        (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        print("Saved synthetic evidence to", output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="new directory for synthetic evidence")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="thermoseal-") as tmp:
        run(Path(tmp), args.output)
