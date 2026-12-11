"""Verify the packet emitted by the native demo harness."""

import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "host"))
from verifier import verify


def expect_rejected(packet, key, database, reason):
    try:
        verify(packet, key, 42, database)
    except ValueError as error:
        assert str(error) == reason, str(error)
        return
    raise AssertionError(f"Expected rejection: {reason}")


def main(output):
    packet = (output / "uart.bin").read_bytes()
    size, = struct.unpack_from("<H", packet)
    frame = packet[2:]
    assert size == len(frame) == 456
    (output / "frame.tsw1").write_bytes(frame)
    key = (output / "offline-test.key").read_bytes()
    database = output / "freshness.sqlite"
    result = verify(frame, key, 42, database)
    assert result["boot"] == 11 and result["sequence"] == 0
    assert result["challenge"] == 0x12345678 and result["sample_count"] == 96
    assert result["interval_us"] == 500000 and result["flags"] == ["probe", "unenrolled"]
    expect_rejected(frame, key, database, "stale boot or sequence")
    expect_rejected(frame[:-1] + bytes([frame[-1] ^ 1]), key, database, "tag mismatch")
    result["wire_origin"] = result.pop("origin")
    result["source"] = "host simulation"
    result["replay"] = "rejected"
    result["tampered_frame"] = "rejected"
    (output / "verifier-result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("PASS PC verifier accepted the simulated SCI0 packet, rejected replay and rejected tag tampering")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
