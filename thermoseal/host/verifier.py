"""Offline verification of one complete ThermoSeal v1 frame."""
import argparse
import hashlib
import hmac
import json
import sqlite3
import struct
from pathlib import Path

HEADER = struct.Struct("<4sBBH8I")
PAIR = struct.Struct("<HH")
PUBLIC_FIXTURE_KEY = bytes(range(32))
FLAGS = ("probe", "poor_fit", "drift", "dropout", "identity_mismatch", "unenrolled", "synthetic")


class StaleFrameError(ValueError):
    def __init__(self, previous):
        super().__init__("stale boot or sequence")
        self.previous = previous


def verify(frame, key, device, database, *, synthetic=False, expected_challenge=None):
    if len(key) != 32 or (not synthetic and key == PUBLIC_FIXTURE_KEY):
        raise ValueError("use a dedicated 32-byte key for this capture origin")
    if not HEADER.size + PAIR.size + 32 <= len(frame) <= HEADER.size + 128 * PAIR.size + 32:
        raise ValueError("invalid frame size")
    payload, tag = frame[:-32], frame[-32:]
    if not hmac.compare_digest(hmac.digest(key, payload, "sha256"), tag):
        raise ValueError("tag mismatch")
    magic, version, flags, n, unit, boot, seq, challenge, dt, base, gain, tau = HEADER.unpack_from(payload)
    if magic != b"TSW1" or version != 1 or flags & 128 or not 1 <= n <= 128 or dt == 0:
        raise ValueError("invalid header")
    if unit != device or bool(flags & 64) != synthetic:
        raise ValueError("wrong device or capture origin")
    if len(payload) != HEADER.size + n * PAIR.size:
        raise ValueError("sample count mismatch")
    samples = list(PAIR.iter_unpack(payload[HEADER.size:]))
    if any(max(pair) > 4095 for pair in samples):
        raise ValueError("sample outside 12-bit range")

    if expected_challenge is not None and challenge != expected_challenge:
        raise ValueError(f"Challenge mismatch: expected {expected_challenge}, got {challenge}")

    # Serialize the freshness decision and its update across verifier processes.
    db = sqlite3.connect(database, timeout=10)
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS freshness "
                       "(device INTEGER, synthetic INTEGER, boot INTEGER, seq INTEGER, "
                       "PRIMARY KEY(device, synthetic))")
            cursor = db.execute("SELECT boot, seq FROM freshness WHERE device=? AND synthetic=?",
                                (unit, synthetic))
            previous = cursor.fetchone()
            if previous is not None and (boot, seq) <= previous:
                raise StaleFrameError(previous)
            db.execute("INSERT OR REPLACE INTO freshness VALUES (?,?,?,?)",
                       (unit, synthetic, boot, seq))
    finally:
        db.close()
    return dict(origin="synthetic" if synthetic else "board", device=unit, boot=boot, sequence=seq,
                challenge=challenge, interval_us=dt, baseline_mohm=base, gain_mohm_per_mw=gain,
                tau_ms=tau, flags=[name for i, name in enumerate(FLAGS) if flags & (1 << i)],
                sample_count=n, sha256=hashlib.sha256(frame).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frame", type=Path)
    parser.add_argument("--database", type=Path, required=True, help="retained freshness database")
    parser.add_argument("--device", type=int, required=True)
    parser.add_argument("--expected-challenge", type=lambda value: int(value, 0),
                        help="expected challenge in decimal or 0x-prefixed hexadecimal")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--synthetic", action="store_true", help="use the published fixture key")
    group.add_argument("--key-file", type=Path, help="raw 32-byte board key held by the verifier")
    args = parser.parse_args()
    try:
        key = PUBLIC_FIXTURE_KEY if args.synthetic else args.key_file.read_bytes()
        with args.frame.open("rb") as stream:
            frame = stream.read(HEADER.size + 128 * PAIR.size + 33)
        result = verify(frame, key, args.device, args.database, synthetic=args.synthetic,
                        expected_challenge=args.expected_challenge)
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"Rejected: {error}\n")
