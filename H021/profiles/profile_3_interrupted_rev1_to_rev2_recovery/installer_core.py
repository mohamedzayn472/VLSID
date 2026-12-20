"""Installer V3.3 (H019 Compact) core: split two-domain download.

Offline candidate only. Keeps V3.2 Humidity-only reference untouched.
Splits 40 KiB download into:
  Phase 0: Secure + NSC (0x0000..0x7FFF, 32,768 B)
  Phase 1: Non-secure   (0x8000..0x9FFF,  8,192 B)
"""

from dataclasses import dataclass
from hashlib import sha256
import struct

IMAGE_SIZE = 0xA000
FLASH_SIZE = 0x40000
FLASH_SECTOR_SIZE = 0x2000

PROFILE_NAME = "H021_INTERRUPTED_REV1_TO_REV2_RECOVERY"
START_LABEL = "H021_REV1"
TARGET_LABEL = "H021_REV1"
IDLE_PROFILE = "INTERRUPTED_2PHASE_HALTED"
EXPECTED_RESET_PC = 0x2FE4
EXPECTED_RESET_MSP = 0x20001020
# Pinned exclusively to H020/H021 while Data Flash isolation remains pending.
# Must be restored to 0x00001000 in future production builds claiming Data Flash isolation.
EXPECTED_DFSAMON = 0x00000000
ALLOW_PRE_RESET_FAULT = False
INSTALL_PASS_RESULT = "RECOVERY_INTERRUPTED_REV2_TO_REV1_2PHASE_READBACK_PASS_STARTUP_NOT_AUTHORIZED"

START_40K_HASH = "b076ab77f3d0c9b3e48820cbc32e3791d82222f4b941f6b8f82c03922c8a91f1"

# Target virtual 40 KiB FF-padded code-only digest (H021 Rev 1)
IMAGE_HASH = "b076ab77f3d0c9b3e48820cbc32e3791d82222f4b941f6b8f82c03922c8a91f1"

PERMITTED_INTERRUPTED_STATES = frozenset((
    "MIXED_PHASE0_REV2_SECURE_REV1_NS",
    "MIXED_PHASE0_REV2_SECURE_NS_PARTIAL",
    "INTERRUPTED_PHASE0_SECURE_PARTIAL",
))

H021_REGIONS = (
    ("Secure", 0, 0x7C00, "fe61be044fefb7f3141db91a33ff9b0e93b16f487f7281928787e1960aabb888"),
    ("NSC", 0x7C00, 0x8000, "d915ca5b683d479b708e423c21789ba5aa2a2b8453660db6ee40f3d989ea71e4"),
    ("Non-secure", 0x8000, 0xA000, "b92907ebddf12408af3b6c5d1b3f8bd887ec9dca574ad78dc248feedcf6ca757"),
)

# SHA-256 midstate after H017 40 KiB prefix (32,768B S + 8,116B NS + 76x0xFF)
# Cryptographically pins protected flash tail (0xA000..0x3FFFF) to ORIGINAL_HASH.
H017_40K_MIDSTATE = (
    0x2F1A898D, 0xA40A752C, 0x7BEF696A, 0x28D4B076,
    0x4A00C09F, 0xA06C91C0, 0x57B3231B, 0x9DB47F5A,
)
PROTECTED_TAIL_HASH = None
EXPECTED_RETAINED_SHA256 = (
    "d9ef1d631c793dc33dcfceb051e77e24"
    "28bae08741a954c67dea711975b7e048"
)

ORIGINAL_HASH = (
    "06d5e44088b65c6ce29de456a91050e"
    "3b555087cc336cfcaa828d27543d9afa1"
)

OPTIONS_HASH = (
    "246267059b2d45c34af1dc2c41e44fa"
    "12e17a05209687e002307a012c6a3e4a9"
)

WORK_RAM = "SetWorkRAM 0x20000000-0x20001F7F"


class StopInstallation(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise StopInstallation(message)


def digest(data):
    return sha256(data).hexdigest()


@dataclass(frozen=True)
class Snapshot:
    code: bytes
    options: bytes
    records: tuple
    retained: bytes


@dataclass(frozen=True)
class ResetContext:
    pc: int
    msp: int
    secure: bool
    exception: int
    halted: bool


START_REGIONS = (
    ("Secure", 0, 0x7C00, "0a43ee981b4606b19adabcd0fd7c9acc6659abc7271a0e8d005ec6d2658c5a51"),
    ("NSC", 0x7C00, 0x8000, "7c98a5aec56e6e584523a95fb586834444bff892885210e1ca3cd14dec251012"),
    ("Non-secure", 0x8000, 0xA000, "e18f50f822cfee2c1a1546a5330063510d37e830219b3dc85009a26681908d0c"),
)

REGIONS = (
    ("Secure", 0, 0x7C00, "0a43ee981b4606b19adabcd0fd7c9acc6659abc7271a0e8d005ec6d2658c5a51"),
    ("NSC", 0x7C00, 0x8000, "7c98a5aec56e6e584523a95fb586834444bff892885210e1ca3cd14dec251012"),
    ("Non-secure", 0x8000, 0xA000, "e18f50f822cfee2c1a1546a5330063510d37e830219b3dc85009a26681908d0c"),
)

PHASES = (
    ("Secure+NSC", 0x0000, 0x8000),
    ("Non-secure", 0x8000, 0xA000),
)

RECORD_HASHES = (
    "806d2bc6f4332ddf639aa94478dec65c01648e27da6911cd6f3073f49e40f1a9",
    "6c4bae2913062939a6c59b7dc8a7a9e1c60c9778abe54aa6022cbc144804bc35",
    "d279a00826db0e83097d85972a14b124ba06e9c0882a4877124e1b2e9941822e",
    "fff7be0fdd56ad983a447e996db63079e495f19ed7ec7e89a4d375ac6e67f1e9",
    "76cdc351cb4a689d1563a02a32eeb9588ea2e0d6cf6dfc123032931795088d62",
    "42a1229615e3dd70277f6ff5eb33ddf806a56c1ee704f848a026f7183dfc0663",
    "45a55a6ede00d097fbca142dab3810a922133130bbfa5a4ee56bee5bf805fe9a",
)



_SHA256_K = (
    0x428A2F98, 0x71374491, 0xB5C0FBCF, 0xE9B5DBA5, 0x3956C25B, 0x59F111F1, 0x923F82A4, 0xAB1C5ED5,
    0xD807AA98, 0x12835B01, 0x243185BE, 0x550C7DC3, 0x72BE5D74, 0x80DEB1FE, 0x9BDC06A7, 0xC19BF174,
    0xE49B69C1, 0xEFBE4786, 0x0FC19DC6, 0x240CA1CC, 0x2DE92C6F, 0x4A7484AA, 0x5CB0A9DC, 0x76F988DA,
    0x983E5152, 0xA831C66D, 0xB00327C8, 0xBF597FC7, 0xC6E00BF3, 0xD5A79147, 0x06CA6351, 0x14292967,
    0x27B70A85, 0x2E1B2138, 0x4D2C6DFC, 0x53380D13, 0x650A7354, 0x766A0ABB, 0x81C2C92E, 0x92722C85,
    0xA2BFE8A1, 0xA81A664B, 0xC24B8B70, 0xC76C51A3, 0xD192E819, 0xD6990624, 0xF40E3585, 0x106AA070,
    0x19A4C116, 0x1E376C08, 0x2748774C, 0x34B0BCB5, 0x391C0CB3, 0x4ED8AA4A, 0x5B9CCA4F, 0x682E6FF3,
    0x748F82EE, 0x78A5636F, 0x84C87814, 0x8CC70208, 0x90BEFFFA, 0xA4506CEB, 0xBEF9A3F7, 0xC67178F2,
)
_SHA256_IV = (
    0x6A09E667, 0xBB67AE85, 0x3C6EF372, 0xA54FF53A,
    0x510E527F, 0x9B05688C, 0x1F83D9AB, 0x5BE0CD19,
)


def _sha256_compress(state, data):
    h0, h1, h2, h3, h4, h5, h6, h7 = state
    K = _SHA256_K
    unpack = struct.Struct(">16I").unpack_from
    for off in range(0, len(data), 64):
        w = list(unpack(data, off))
        w.extend([0] * 48)
        for i in range(16, 64):
            w0 = w[i - 15]
            w1 = w[i - 2]
            s0 = ((w0 >> 7) | (w0 << 25)) ^ ((w0 >> 18) | (w0 << 14)) ^ (w0 >> 3)
            s1 = ((w1 >> 17) | (w1 << 15)) ^ ((w1 >> 19) | (w1 << 13)) ^ (w1 >> 10)
            w[i] = (w[i - 16] + s0 + w[i - 7] + s1) & 0xFFFFFFFF
        a, b, c, d, e, f, g, h = h0, h1, h2, h3, h4, h5, h6, h7
        for i in range(64):
            S1 = ((e >> 6) | (e << 26)) ^ ((e >> 11) | (e << 21)) ^ ((e >> 25) | (e << 7))
            ch = (e & f) ^ ((~e & 0xFFFFFFFF) & g)
            t1 = (h + S1 + ch + K[i] + w[i]) & 0xFFFFFFFF
            S0 = ((a >> 2) | (a << 30)) ^ ((a >> 13) | (a << 19)) ^ ((a >> 22) | (a << 10))
            maj = (a & b) ^ (a & c) ^ (b & c)
            t2 = (S0 + maj) & 0xFFFFFFFF
            h, g, f, e, d, c, b, a = (
                g, f, e, (d + t1) & 0xFFFFFFFF, c, b, a, (t1 + t2) & 0xFFFFFFFF
            )
        h0 = (h0 + a) & 0xFFFFFFFF
        h1 = (h1 + b) & 0xFFFFFFFF
        h2 = (h2 + c) & 0xFFFFFFFF
        h3 = (h3 + d) & 0xFFFFFFFF
        h4 = (h4 + e) & 0xFFFFFFFF
        h5 = (h5 + f) & 0xFFFFFFFF
        h6 = (h6 + g) & 0xFFFFFFFF
        h7 = (h7 + h) & 0xFFFFFFFF
    return (h0, h1, h2, h3, h4, h5, h6, h7)


def sha256_midstate_blocks(prefix_blocks: bytes):
    require(len(prefix_blocks) % 64 == 0, "Prefix must be 64-byte aligned")
    return _sha256_compress(_SHA256_IV, prefix_blocks)


def sha256_continue(midstate, prefix_len: int, tail: bytes) -> str:
    total_bits = (prefix_len + len(tail)) * 8
    pad_len = (55 - len(tail)) % 64
    padded = tail + b"\x80" + (b"\x00" * pad_len) + struct.pack(">Q", total_bits)
    h = _sha256_compress(midstate, padded)
    return "".join(f"{x:08x}" for x in h)



def expected_programmed_bytes(before_slice: bytes, payload: bytes) -> int:
    total = 0
    for off in range(0, len(payload), FLASH_SECTOR_SIZE):
        if before_slice[off : off + FLASH_SECTOR_SIZE] != payload[off : off + FLASH_SECTOR_SIZE]:
            total += FLASH_SECTOR_SIZE
    return total


def verify_protected_tail(tail: bytes) -> str:
    require(len(tail) == FLASH_SIZE - IMAGE_SIZE, "Incorrect protected tail size")
    reconstructed_256k = sha256_continue(H017_40K_MIDSTATE, IMAGE_SIZE, tail)
    require(
        reconstructed_256k == ORIGINAL_HASH,
        "Protected flash tail (0xA000..0x3FFFF) does not match pinned H017 baseline",
    )
    tail_hash = digest(tail)
    if PROTECTED_TAIL_HASH is not None:
        require(tail_hash == PROTECTED_TAIL_HASH, "Protected tail direct hash mismatch")
    return tail_hash


def validate_regions(image):
    for name, start, end, expected in REGIONS:
        actual = digest(image[start:end])
        require(actual == expected, name + " image mismatch")
        print("REGION_PASS", name, actual)


def validate_image(image):
    require(len(image) == IMAGE_SIZE,
            "Incorrect image size")
    require(digest(image) == IMAGE_HASH,
            "Incorrect image hash")
    validate_regions(image)


def validate_phase_payload(address, payload):
    if address == 0:
        require(len(payload) == 0x8000, "Incorrect Secure+NSC phase size")
        for name, start, end, expected in REGIONS[:2]:
            require(digest(payload[start:end]) == expected, name + " phase mismatch")
    elif address == 0x8000:
        require(len(payload) == 0x2000, "Incorrect Non-secure phase size")
        name, _, _, expected = REGIONS[2]
        require(digest(payload) == expected, name + " phase mismatch")
    else:
        raise StopInstallation("Incorrect phase address")


def validate_baseline(state):
    require(len(state.code) == FLASH_SIZE,
            "Incorrect baseline size")
    require(digest(state.code[:IMAGE_SIZE]) == START_40K_HASH,
            f"Incorrect {START_LABEL} 40 KiB starting code hash")
    for name, start, end, expected in START_REGIONS:
        require(digest(state.code[start:end]) == expected,
                f"Starting {name} region mismatch")
    verify_protected_tail(state.code[IMAGE_SIZE:])
    require(len(state.options) == 512,
            "Incorrect option snapshot size")
    require(digest(state.options) == OPTIONS_HASH,
            "Incorrect option hash")
    require(tuple(map(len, state.records)) ==
            (4, 64, 64, 64, 64, 128, 128),
            "Incorrect protected records")
    require(tuple(map(digest, state.records)) == RECORD_HASHES,
            "Historical protected-record hash mismatch")
    if state.retained is not None:
        require(len(state.retained) == 128,
                "Incorrect retained SRAM size")


def compare(actual, expected):
    for name, start, end in (
        ("Secure", 0, 0x7C00),
        ("NSC", 0x7C00, 0x8000),
        ("Non-secure window", 0x8000, 0xA000),
        ("Protected remaining flash", 0xA000, 0x40000),
    ):
        require(actual.code[start:end] == expected.code[start:end],
                name + " readback mismatch")
    require(actual.code == expected.code,
            "Complete code flash mismatch")
    require(actual.options == expected.options,
            "Option settings changed")
    require(actual.records == expected.records,
            "Protected data records changed")
    require(actual.retained == expected.retained,
            "Retained SRAM changed")


def verify_reset(ctx):
    require(ctx.halted, "CPU not halted")
    require(ctx.pc == EXPECTED_RESET_PC,
            f"Incorrect reset PC (expected 0x{EXPECTED_RESET_PC:08X}, got 0x{ctx.pc:08X})")
    require(ctx.msp == EXPECTED_RESET_MSP,
            f"Incorrect Secure MSP (expected 0x{EXPECTED_RESET_MSP:08X}, got 0x{ctx.msp:08X})")
    require(ctx.secure,
            "Incorrect security context")
    require(ctx.exception == 0,
            "Unexpected CPU exception")


def is_valid_partial_sector(actual: bytes, start_sec: bytes, target_sec: bytes) -> bool:
    """True iff actual is unchanged start_sec, complete target_sec, erased 0xFF, or sequential target_sec prefix + 0xFF."""
    n = len(actual)
    if len(start_sec) != n or len(target_sec) != n:
        return False
    if actual == start_sec or actual == target_sec:
        return True
    if actual == (b"\xFF" * n):
        return True
    last_non_ff = -1
    for idx in range(n - 1, -1, -1):
        if actual[idx] != 0xFF:
            last_non_ff = idx
            break
    if last_non_ff < 0:
        return True
    return actual[: last_non_ff + 1] == target_sec[: last_non_ff + 1]


def classify_interrupted_code_40k(code_40k: bytes, rev1_40k: bytes, rev2_40k: bytes) -> str:
    sec_nsc = code_40k[:0x8000]
    ns = code_40k[0x8000:0xA000]
    rev1_sec_nsc = rev1_40k[:0x8000]
    rev1_ns = rev1_40k[0x8000:0xA000]
    rev2_sec_nsc = rev2_40k[:0x8000]
    rev2_ns = rev2_40k[0x8000:0xA000]

    is_rev1_sec = (sec_nsc == rev1_sec_nsc)
    is_rev1_ns = (ns == rev1_ns)
    is_rev2_sec = (sec_nsc == rev2_sec_nsc)
    is_rev2_ns = (ns == rev2_ns)

    if is_rev1_sec and is_rev1_ns:
        return "H021_REV1_INTACT"
    if is_rev2_sec and is_rev2_ns:
        return "H021_REV2_COMPLETE"
    if is_rev2_sec and is_rev1_ns:
        return "MIXED_PHASE0_REV2_SECURE_REV1_NS"
    if is_rev2_sec and is_valid_partial_sector(ns, rev1_ns, rev2_ns):
        return "MIXED_PHASE0_REV2_SECURE_NS_PARTIAL"
    if is_rev1_ns and all(
        is_valid_partial_sector(
            code_40k[off : off + FLASH_SECTOR_SIZE],
            rev1_40k[off : off + FLASH_SECTOR_SIZE],
            rev2_40k[off : off + FLASH_SECTOR_SIZE],
        )
        for off in range(0, 0x8000, FLASH_SECTOR_SIZE)
    ):
        return "INTERRUPTED_PHASE0_SECURE_PARTIAL"
    return "UNEXPECTED_IMAGE_STATE"


def validate_h021_reference(h021_image: bytes) -> None:
    require(h021_image is not None and len(h021_image) == IMAGE_SIZE, "Verified 40 KiB H021 reference image required")
    for name, start, end, expected in H021_REGIONS:
        require(digest(h021_image[start:end]) == expected, f"H021 reference {name} region mismatch")


def run_installation(link, image, baseline, h021_image=None):

    validate_image(image)
    validate_baseline(baseline)
    validate_h021_reference(h021_image)

    # Session contract:
    # flash cache disabled, restart on close disabled.
    with link.attached():

        require(link.preflight() is True,
                f"{START_LABEL} preflight failed")
        require(link.halted(), "Target not halted after preflight")

        before = link.snapshot()
        require(link.halted(), "Target lost halt after baseline snapshot")
        effective_baseline = (
            baseline
            if baseline.retained is not None
            else Snapshot(
                code=baseline.code,
                options=baseline.options,
                records=baseline.records,
                retained=before.retained,
            )
        )
        require(len(effective_baseline.retained) == 128, "Incorrect retained SRAM size")
        actual_retained_sha = digest(effective_baseline.retained)
        require(
            actual_retained_sha == EXPECTED_RETAINED_SHA256,
            f"Retained SRAM SHA-256 mismatch before reset: {actual_retained_sha} != {EXPECTED_RETAINED_SHA256}",
        )
        print(f"RETAINED_PRE_RESET_MATCH sha256={actual_retained_sha}", flush=True)

        # Protected tail, options, and 7 historical Data Flash records must be intact.
        verify_protected_tail(before.code[IMAGE_SIZE:])
        require(before.code[IMAGE_SIZE:] == effective_baseline.code[IMAGE_SIZE:],
                "PROTECTED_OR_OPTION_MISMATCH: Protected remaining flash mismatch")
        require(before.options == effective_baseline.options,
                "PROTECTED_OR_OPTION_MISMATCH: Option settings changed")
        require(before.records == effective_baseline.records,
                "PROTECTED_OR_OPTION_MISMATCH: Protected data records changed")

        interrupted_state = classify_interrupted_code_40k(before.code[:IMAGE_SIZE], image, h021_image)
        print(f"INTERRUPTED_RECOVERY_STATE={interrupted_state}", flush=True)
        require(
            interrupted_state in PERMITTED_INTERRUPTED_STATES,
            f"Refusing interrupted recovery for state: {interrupted_state}",
        )
        link.preserve_retained(before.retained)

        if interrupted_state != "INTERRUPTED_PHASE0_SECURE_PARTIAL":
            require(link.command("SetResetType=0") is True,
                    "Reset strategy rejected")
            require(link.halted(), "Target lost halt before reset_and_halt")
            verify_reset(link.reset_and_halt())
            require(link.fault_free(), "Fault registers not clear after reset")
        else:
            print("SKIP_RESET_FOR_PARTIAL_SECURE_RECOVERY halted=True", flush=True)

        require(link.command(WORK_RAM) is True,
                "Work RAM configuration rejected")

        require(link.halted(),
                "CPU not halted before download")

        # Phase 0: Secure + NSC (0x0000..0x7FFF, 32 KiB)
        # Phase 1: Non-secure   (0x8000..0x9FFF,  8 KiB)
        current_code = before.code
        for phase_idx, (label, start, end) in enumerate(PHASES):
            payload = image[start:end]
            link.begin_download(phase_idx)
            queued = link.queue_write(start, payload)
            require(queued == len(payload),
                    f"Short download queue ({label})")
            rc = link.end_download()
            exp_bytes = expected_programmed_bytes(current_code[start:end], payload)
            require(
                rc in (0, exp_bytes, len(payload)),
                f"Download failed ({label}): rc={rc}, expected_changed={exp_bytes}, len={len(payload)}",
            )
            require(link.halted(),
                    f"CPU not halted after download ({label})")
            require(link.fault_free(),
                    f"Unexpected post-download fault ({label})")

            current_code = (
                current_code[:start] + payload + current_code[end:]
            )
            expected_step = Snapshot(
                code=current_code,
                options=before.options,
                records=before.records,
                retained=before.retained,
            )
            compare(link.snapshot(), expected_step)

        expected = Snapshot(
            code=image + before.code[IMAGE_SIZE:],
            options=before.options,
            records=before.records,
            retained=before.retained,
        )

    # Independent physical readback connection.
    with link.attached():

        require(link.halted(),
                "CPU not halted on reconnect")

        require(link.fault_free(),
                "Unexpected fault on reconnect")

        compare(link.snapshot(), expected)

    # Deliberately no reset, Go, provisioning or retry.
    return INSTALL_PASS_RESULT
