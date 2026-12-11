"""End-to-end host test: C Secure capture handoff -> Python canonical TSW1Verifier."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERIF_PARENT = ROOT / "reference" / "VLSID"
sys.path.insert(0, str(VERIF_PARENT))

from verification.config import ProtocolConfig, SecurityConfig
from verification.database import DatabaseManager
from verification.protocol import TSW1Protocol
from verification.verifier import (
    CHALLENGE_FAILURE,
    REPLAY_FAILURE,
    TSW1Verifier,
    VerificationContext,
)

SENSOR_1_KEY = bytes(
    [
        0xA1, 0xB2, 0xC3, 0xD4, 0xE5, 0xF6, 0x07, 0x18,
        0x29, 0x3A, 0x4B, 0x5C, 0x6D, 0x7E, 0x8F, 0x90,
        0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, 0x88,
        0x99, 0xAA, 0xBB, 0xCC, 0xDD, 0xEE, 0xFF, 0x01,
    ]
)


def main() -> int:
    exe = ROOT / "build" / "test_challenge_handoff.exe"
    if not exe.exists():
        raise FileNotFoundError(f"Missing compiled executable: {exe}")

    with tempfile.TemporaryDirectory(prefix="ts-chal-e2e-") as td:
        tmp = Path(td)
        frame_path = tmp / "handoff_frame.bin"
        chal_path = tmp / "issued_challenge.txt"

        subprocess.run(
            [str(exe), "--emit", str(frame_path), str(chal_path)],
            check=True,
        )

        frame_bytes = frame_path.read_bytes()
        issued_challenge = int(chal_path.read_text(encoding="utf-8").strip())
        assert issued_challenge != 0

        with DatabaseManager(tmp / "trials.db") as db:
            fresh_db = tmp / "freshness.sqlite"
            verifier = TSW1Verifier(
                db,
                fresh_db,
                SecurityConfig(synthetic_mode=False),
                TSW1Protocol(ProtocolConfig()),
            )

            # 1. Wrong expected challenge rejected without advancing freshness
            res_wrong = verifier.verify_bytes(
                frame_bytes,
                expected_device=1,
                key=SENSOR_1_KEY,
                synthetic=False,
                context=VerificationContext(
                    run_id="CHAL-HANDOFF-E2E",
                    expected_challenge=issued_challenge ^ 1,
                ),
            )
            assert not res_wrong.accepted
            assert res_wrong.rejection_category == CHALLENGE_FAILURE

            # 2. Matching expected challenge accepted via canonical verifier.verify()
            res_ok = verifier.verify_bytes(
                frame_bytes,
                expected_device=1,
                key=SENSOR_1_KEY,
                synthetic=False,
                context=VerificationContext(
                    run_id="CHAL-HANDOFF-E2E",
                    expected_challenge=issued_challenge,
                ),
            )
            assert res_ok.accepted, f"Expected accept, got {res_ok.rejection_reason}"
            assert res_ok.challenge_id == issued_challenge
            assert res_ok.authentication_status == "AUTHENTICATED"

            # 3. Replay of same frame rejected
            res_replay = verifier.verify_bytes(
                frame_bytes,
                expected_device=1,
                key=SENSOR_1_KEY,
                synthetic=False,
                context=VerificationContext(
                    run_id="CHAL-HANDOFF-E2E",
                    expected_challenge=issued_challenge,
                ),
            )
            assert not res_replay.accepted
            assert res_replay.rejection_category == REPLAY_FAILURE

    print(
        f"PASS: test_challenge_handoff_e2e "
        f"(C Secure capture -> canonical Python TSW1Verifier, challenge={issued_challenge})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
