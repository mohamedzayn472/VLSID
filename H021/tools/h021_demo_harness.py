"""Isolated H021 Competition Demonstration Harness (TEST A1 through TEST A8).

Runs completely offline with its own disposable demo key, or optionally streams
isolated test fixtures over TCP to a running h021_authenticated_receiver.py
for competition dashboard rehearsal. Never touches hardware or bench keys.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import socket
import struct
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "host"))

from h021_authenticated_receiver import (  # noqa: E402
    AuthenticatedReceiverState,
    FLAG_ENV_VALID,
    FLAG_SECURE_ALARM_LED,
    FLAG_SENSOR_FAULT,
    H021_MAGIC_TSA2,
    H021_MAGIC_TSF2,
    H021_MSG_TSA2,
    H021_MSG_TSF2,
    H021_PROTO_VER,
    H021_SAMPLE_COUNT,
    HDR_STRUCT,
    SAMPLE_STRUCT,
)


def build_tsa2_frame(
    key: bytes,
    device_id: int,
    boot_id: int,
    seq: int,
    a0: int = 2760,
    a1: int = 1380,
    env_mc: int = 25500,
    env_mrh: int = 52000,
    env_valid: bool = True,
    sec_alarm: bool = False,
) -> bytes:
    flags = (FLAG_ENV_VALID if env_valid else 0) | (FLAG_SECURE_ALARM_LED if sec_alarm else 0)
    challenge = 0xA2100000 | (seq & 0x00FFFFFF)
    hdr = HDR_STRUCT.pack(
        H021_MAGIC_TSA2,
        H021_PROTO_VER,
        H021_MSG_TSA2,
        device_id,
        boot_id,
        seq,
        challenge,
        0,
        env_mc if env_valid else 0,
        env_mrh if env_valid else 0,
        flags,
        H021_SAMPLE_COUNT,
    )
    samples = b"".join(SAMPLE_STRUCT.pack(0, a0, a1) for _ in range(H021_SAMPLE_COUNT))
    body = hdr + samples
    tag = hmac.new(key, body, hashlib.sha256).digest()
    return body + tag


def build_tsf2_frame(
    key: bytes,
    device_id: int,
    boot_id: int,
    seq: int,
    env_mc: int = 25500,
    env_mrh: int = 52000,
    env_valid: bool = True,
) -> bytes:
    flags = FLAG_SECURE_ALARM_LED | FLAG_SENSOR_FAULT | (FLAG_ENV_VALID if env_valid else 0)
    challenge = 0xA2100000 | (seq & 0x00FFFFFF)
    hdr = HDR_STRUCT.pack(
        H021_MAGIC_TSF2,
        H021_PROTO_VER,
        H021_MSG_TSF2,
        device_id,
        boot_id,
        seq,
        challenge,
        -3,
        env_mc if env_valid else 0,
        env_mrh if env_valid else 0,
        flags,
        0,
    )
    tag = hmac.new(key, hdr, hashlib.sha256).digest()
    return hdr + tag


def send_tcp_frame(host: str, port: int, frame: bytes) -> None:
    wire = struct.pack("<H", len(frame)) + frame
    line = wire.hex().encode("ascii") + b"\n"
    with socket.create_connection((host, port), timeout=5.0) as s:
        s.sendall(line)


def run_isolated_demo_tests() -> dict[str, str]:
    demo_key = hashlib.sha256(b"H021_ISOLATED_DEMO_FIXTURE_KEY_ONLY").digest()
    wrong_key = hashlib.sha256(b"H021_WRONG_KEY_FIXTURE").digest()
    dev_id = 0x1122334455667788
    boot_1 = 0xAAAA000000000001
    boot_2 = 0xBBBB000000000002

    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        state = AuthenticatedReceiverState(
            demo_key,
            state_file=tdp / "state.json",
            log_file=tdp / "log.jsonl",
        )

        # TEST A1: Genuine measurement
        f1 = build_tsa2_frame(demo_key, dev_id, boot_1, seq=1, a0=2760, a1=1380)
        r1 = state.process_frame(f1)
        assert r1["accepted"] and r1["status"] == "AUTHENTICATED", r1

        # TEST A2: Previously accepted packet replay
        r2 = state.process_frame(f1)
        assert (not r2["accepted"]) and r2["status"] == "REPLAY_DETECTED", r2

        # TEST A3: Modified measurement (tamper ADC byte while keeping device_id)
        f3_base = bytearray(build_tsa2_frame(demo_key, dev_id, boot_1, seq=2, a0=2760, a1=1380))
        f3_base[52] ^= 0xFF
        r3 = state.process_frame(bytes(f3_base))
        assert (not r3["accepted"]) and r3["status"] == "HMAC_MISMATCH", r3

        # TEST A4: Incorrect key (different/untrusted device ID)
        f4 = build_tsa2_frame(wrong_key, dev_id ^ 0xFF, boot_1, seq=2)
        r4 = state.process_frame(f4)
        assert (not r4["accepted"]) and r4["status"] == "AUTHENTICATION_FAILED", r4

        # TEST A4B: Incorrect key using the SAME enrolled device ID
        f4b = build_tsa2_frame(wrong_key, dev_id, boot_1, seq=2)
        r4b = state.process_frame(f4b)
        assert (not r4b["accepted"]) and r4b["status"] == "HMAC_MISMATCH", r4b

        # TEST A5: Reboot freshness (new boot_id=boot_2 accepted; old boot_1 replay still rejected)
        f5 = build_tsa2_frame(demo_key, dev_id, boot_2, seq=1)
        r5 = state.process_frame(f5)
        assert r5["accepted"] and r5["status"] == "AUTHENTICATED", r5
        r5_old = state.process_frame(f1)
        assert (not r5_old["accepted"]) and r5_old["status"] == "REPLAY_DETECTED", r5_old

        # TEST A6: Recovery (next fresh report accepted)
        f6 = build_tsa2_frame(demo_key, dev_id, boot_2, seq=2)
        r6 = state.process_frame(f6)
        assert r6["accepted"] and r6["status"] == "AUTHENTICATED", r6

        # TEST A7: Authenticated sensor fault (TSF2)
        f7 = build_tsf2_frame(demo_key, dev_id, boot_2, seq=3)
        r7 = state.process_frame(f7)
        assert r7["accepted"] and r7["status"] == "AUTHENTICATED", r7
        assert r7["report"]["thermal_verdict"] == "SENSOR_FAULT"
        assert r7["report"]["secure_alarm_led"] is True
        assert r7["report"]["ntc_c"] is None

        # TEST A8: Receiver restart persistence (physical offline sensing/buzzer/hotspot recovery pending hardware)
        state_restarted = AuthenticatedReceiverState(
            demo_key,
            state_file=tdp / "state.json",
            log_file=tdp / "log.jsonl",
        )
        r8_replay = state_restarted.process_frame(f7)
        assert (not r8_replay["accepted"]) and r8_replay["status"] == "REPLAY_DETECTED", r8_replay
        f8 = build_tsa2_frame(demo_key, dev_id, boot_2, seq=4)
        r8_ok = state_restarted.process_frame(f8)
        assert r8_ok["accepted"] and r8_ok["status"] == "AUTHENTICATED", r8_ok

    return {
        "TEST_A1": "PASS (AUTHENTICATED)",
        "TEST_A2": "PASS (REPLAY_DETECTED)",
        "TEST_A3": "PASS (HMAC_MISMATCH)",
        "TEST_A4": "PASS (AUTHENTICATION_FAILED_DIFF_DEVICE)",
        "TEST_A4B": "PASS (HMAC_MISMATCH_SAME_DEVICE_WRONG_KEY)",
        "TEST_A5": "PASS (REBOOT_FRESHNESS)",
        "TEST_A6": "PASS (RECOVERY_AUTHENTICATED)",
        "TEST_A7": "PASS (AUTHENTICATED_TSF2_SENSOR_FAULT)",
        "TEST_A8": "PASS (RECEIVER_RESTART_PERSISTENCE_ONLY; OFFLINE_HARDWARE_PENDING)",
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Isolated H021 Competition Demo Harness")
    ap.add_argument("--verify-only", action="store_true", default=True)
    args = ap.parse_args()
    results = run_isolated_demo_tests()
    for k, v in results.items():
        print(f"{k}: {v}")


if __name__ == "__main__":
    main()
