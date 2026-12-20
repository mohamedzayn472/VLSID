"""Regression tests for H021 Transition Profiles Rev 2.1.

Covers:
1. Secure busy flag address fix (0x20001698 32-bit == 0, ignoring non-zero 0x20001688 g_h021_boot_id) across all 3 profiles.
2. Profile 1 (H021 Rev 1 -> Rev 2) 7-state inspect-recovery classification.
3. Profile 3 (Interrupted Rev 1 -> Rev 2 recovery) positive and negative cases, plus --failed-attempt-dir evidence checks.
4. Profile 1 & Profile 2 two-phase install/rollback with SimulatedBoard and confirmation tokens.
"""

from hashlib import sha256
import importlib.util
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest import mock

PKG_ROOT = Path(__file__).resolve().parents[1]
P1_DIR = PKG_ROOT / "profile_1_h021_rev1_to_h021_rev2"
P2_DIR = PKG_ROOT / "profile_2_h021_rev2_to_h020"
P3_DIR = PKG_ROOT / "profile_3_interrupted_rev1_to_rev2_recovery"

# H017_40K_MIDSTATE-valid tail (all 0xFF from 0xA000..0x3FFFF) is accepted by verify_protected_tail
# only when matching ORIGINAL_HASH; build a 224 KiB tail that satisfies H017_40K_MIDSTATE?
# Wait: verify_protected_tail hashes tail with H017_40K_MIDSTATE and checks == ORIGINAL_HASH!
# So for unit tests of classify_flash_state / run_installation without the real 224 KiB tail,
# we patch c.verify_protected_tail to a no-op except when testing tail mismatch.


def _load_pkg_modules(profile_dir: Path, prefix: str):
    """Load installer_core, jlink_adapter, v33_fixtures, v33_live_wrapper cleanly."""
    for mod_name in ("installer_core", "jlink_adapter", "v33_fixtures", "v33_live_wrapper"):
        sys.modules.pop(mod_name, None)
    sys.path.insert(0, str(profile_dir))
    try:
        ic = importlib.import_module("installer_core")
        ja = importlib.import_module("jlink_adapter")
        fx = importlib.import_module("v33_fixtures")
        lw = importlib.import_module("v33_live_wrapper")
        return ic, ja, fx, lw
    finally:
        if sys.path and sys.path[0] == str(profile_dir):
            sys.path.pop(0)


def _digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def _make_image(seed: int) -> bytes:
    """Create a deterministic 40 KiB image with distinct 8 KiB sectors."""
    out = bytearray()
    for sec in range(5):
        val = (seed + sec * 17) & 0xFF
        out.extend(bytes([(val + i) & 0xFF for i in range(0x2000)]))
    return bytes(out)


class FakeQuiescentRaw:
    """Mock J-Link raw backend simulating H021 Rev 1 / Rev 2 idle RAM."""

    def __init__(self, *, boot_id_u32: int = 0xCAFEBABE, sec_busy_u32: int = 0, gw_addr: int | None = None):
        self.mem: dict[int, bytes] = {
            0x2000110C: b"\x00",  # g_r2_acq_busy
            0x20001688: struct.pack("<I", boot_id_u32),  # g_h021_boot_id (non-zero at runtime!)
            0x20001698: struct.pack("<I", sec_busy_u32),  # actual 32-bit Secure busy flag
            0x4016902C: struct.pack("<I", 0),  # GPT/AGT timer 0
            0x4016912C: struct.pack("<I", 0),  # GPT/AGT timer 1
            0x40171004: b"\x00",  # DAC0 control
            0x40080080: struct.pack("<I", 0),  # P408 PFS (buzzer off)
            0x407FE084: struct.pack("<H", 0),  # FENTRYR
            0x407FE010: b"\x00",  # FASTAT
            0xE000EDF0: struct.pack("<I", 0x00130003),  # DHCSR (S_HALT set)
            0xE000ED28: struct.pack("<I", 0),  # CFSR
            0xE000ED2C: struct.pack("<I", 0),  # HFSR
            0xE000EDE4: struct.pack("<I", 0),  # SFSR
        }
        if gw_addr is not None:
            self.mem[gw_addr] = struct.pack("<I", 0x00040001)

    def IsHalted(self) -> int:
        return 1

    def read(self, addr: int, length: int) -> bytes:
        data = self.mem.get(addr)
        if data is not None:
            return data[:length]
        for base, val in self.mem.items():
            if base <= addr < base + len(val):
                off = addr - base
                return val[off : off + length]
        return b"\x00" * length

    def u32(self, addr: int) -> int:
        return struct.unpack("<I", self.read(addr, 4))[0]

    def u16(self, addr: int) -> int:
        return struct.unpack("<H", self.read(addr, 2))[0]

    def u8(self, addr: int) -> int:
        return self.read(addr, 1)[0]


class SimulatedBoard:
    """In-memory RA6E2 flash/SRAM simulator for 2-phase installer_core tests."""

    def __init__(self, *, code: bytes, options: bytes, records: tuple, retained: bytes):
        self.code = bytearray(code)
        self.options = bytes(options)
        self.records = tuple(records)
        self.retained = bytes(retained)


class SimLink:
    """In-memory Link driver matching installer_core.run_installation() contract."""

    def __init__(self, ic_mod, board: SimulatedBoard, *, reset_pc: int = 0x3020):
        self.ic = ic_mod
        self.board = board
        self.reset_pc = reset_pc
        self._pending: list[tuple[int, bytes]] = []
        self._last_written = 0

    def attached(self):
        class _Ctx:
            def __enter__(self_ctx):
                return self

            def __exit__(self_ctx, exc_type, exc, tb):
                return False

        return _Ctx()

    def preflight(self) -> bool:
        return True

    def halted(self) -> bool:
        return True

    def fault_free(self) -> bool:
        return True

    def snapshot(self):
        return self.ic.Snapshot(
            code=bytes(self.board.code),
            options=self.board.options,
            records=self.board.records,
            retained=self.board.retained,
        )

    def preserve_retained(self, data: bytes) -> None:
        self.board.retained = bytes(data)

    def command(self, cmd: str) -> bool:
        return True

    def reset_and_halt(self):
        return self.ic.ResetContext(
            pc=self.reset_pc, msp=0x20001020, secure=True, exception=0, halted=True
        )

    def begin_download(self, phase_idx: int) -> None:
        self._pending = []

    def queue_write(self, start: int, payload: bytes) -> int:
        self._pending.append((start, payload))
        return len(payload)

    def end_download(self) -> int:
        total = 0
        for start, payload in self._pending:
            self.board.code[start : start + len(payload)] = payload
            total += len(payload)
        self._pending = []
        return total


class TestBusyFlagAddress(unittest.TestCase):
    """Verify all 3 profiles read 32-bit Secure busy flag at 0x20001698 instead of 0x20001688."""

    def test_all_profiles_accept_nonzero_boot_id_and_reject_nonzero_0x20001698(self):
        for pdir, gw_addr in (
            (P1_DIR, 0x2000357C),
            (P2_DIR, 0x2000356C),
            (P3_DIR, None),
        ):
            with self.subTest(profile=pdir.name):
                ic, ja, _, _ = _load_pkg_modules(pdir, pdir.name)
                # Non-zero boot_id at 0x20001688, zero busy flag at 0x20001698 -> PASS
                raw_idle = FakeQuiescentRaw(boot_id_u32=0x12345678, sec_busy_u32=0, gw_addr=gw_addr)
                adapter_idle = ja.Adapter.__new__(ja.Adapter)
                adapter_idle.raw = raw_idle
                self.assertTrue(adapter_idle._h020_is_quiescent_sample())
                adapter_idle.verify_idle()

                # Zero boot_id, non-zero upper byte in 32-bit busy flag at 0x20001698 -> FAIL
                raw_busy = FakeQuiescentRaw(boot_id_u32=0, sec_busy_u32=0x01000000, gw_addr=gw_addr)
                adapter_busy = ja.Adapter.__new__(ja.Adapter)
                adapter_busy.raw = raw_busy
                self.assertFalse(adapter_busy._h020_is_quiescent_sample())
                with self.assertRaisesRegex(ic.StopInstallation, "Secure busy flag is set"):
                    adapter_busy.verify_idle()


class TestProfile1ClassifyFlashState(unittest.TestCase):
    """Verify Profile 1 (H021 Rev 1 -> Rev 2) 7-state inspect-recovery classification."""

    def setUp(self):
        self.ic, _, self.fx, self.lw = _load_pkg_modules(P1_DIR, "p1")
        self.rev1_40k = _make_image(0x11)
        self.rev2_40k = _make_image(0x55)
        self.tail = b"\xAA" * (self.ic.FLASH_SIZE - self.ic.IMAGE_SIZE)
        self.baseline = self.ic.Snapshot(
            code=self.rev1_40k + self.tail,
            options=self.fx.OPTIONS,
            records=self.fx.RECORDS,
            retained=self.fx.BASELINE.retained,
        )

    def _classify(self, code_40k: bytes, *, tail: bytes | None = None, options: bytes | None = None):
        snap = self.ic.Snapshot(
            code=code_40k + (tail if tail is not None else self.tail),
            options=options if options is not None else self.fx.OPTIONS,
            records=self.fx.RECORDS,
            retained=self.fx.BASELINE.retained,
        )
        with mock.patch.object(self.ic, "verify_protected_tail", return_value=None):
            return self.lw.classify_flash_state(snap, self.rev2_40k, self.baseline)["classification"]

    def test_all_seven_classifications(self):
        self.assertEqual(self._classify(self.rev1_40k), "H021_REV1_INTACT")
        self.assertEqual(self._classify(self.rev2_40k), "H021_REV2_COMPLETE")
        self.assertEqual(
            self._classify(self.rev2_40k[:0x8000] + self.rev1_40k[0x8000:0xA000]),
            "MIXED_PHASE0_REV2_SECURE_REV1_NS",
        )
        # Erased NS (0xFF)
        self.assertEqual(
            self._classify(self.rev2_40k[:0x8000] + b"\xFF" * 0x2000),
            "MIXED_PHASE0_REV2_SECURE_NS_PARTIAL",
        )
        # Sequential Rev 2 NS prefix + 0xFF
        partial_ns = self.rev2_40k[0x8000:0x9000] + b"\xFF" * 0x1000
        self.assertEqual(
            self._classify(self.rev2_40k[:0x8000] + partial_ns),
            "MIXED_PHASE0_REV2_SECURE_NS_PARTIAL",
        )
        # Interrupted Phase 0 (first 2 sectors Rev 2, 3rd sector erased, 4th sector Rev 1, NS Rev 1)
        partial_sec = (
            self.rev2_40k[:0x4000]
            + b"\xFF" * 0x2000
            + self.rev1_40k[0x6000:0x8000]
            + self.rev1_40k[0x8000:0xA000]
        )
        self.assertEqual(self._classify(partial_sec), "INTERRUPTED_PHASE0_SECURE_PARTIAL")

        # Unexpected non-FF garbage in NS with Rev 2 Secure
        self.assertEqual(
            self._classify(self.rev2_40k[:0x8000] + b"\x00" * 0x2000),
            "UNEXPECTED_IMAGE_STATE",
        )
        # Unexpected non-FF garbage in Secure with Rev 1 NS
        self.assertEqual(
            self._classify(b"\x00" * 0x8000 + self.rev1_40k[0x8000:0xA000]),
            "UNEXPECTED_IMAGE_STATE",
        )
        # Protected tail or options mismatch
        bad_tail = b"\x55" + self.tail[1:]
        self.assertEqual(self._classify(self.rev1_40k, tail=bad_tail), "PROTECTED_OR_OPTION_MISMATCH")
        bad_opts = b"\x55" + self.fx.OPTIONS[1:]
        self.assertEqual(self._classify(self.rev1_40k, options=bad_opts), "PROTECTED_OR_OPTION_MISMATCH")


class TestProfile3InterruptedRecovery(unittest.TestCase):
    """Verify Profile 3 (Interrupted Rev 1 -> Rev 2 recovery) restores Rev 1 and refuses invalid states."""

    def setUp(self):
        self.ic, _, self.fx, self.lw = _load_pkg_modules(P3_DIR, "p3")
        self.rev1_40k = _make_image(0x21)
        self.rev2_40k = _make_image(0x73)
        self.tail = b"\xAA" * (self.ic.FLASH_SIZE - self.ic.IMAGE_SIZE)
        self.retained = self.fx.BASELINE.retained

    def _regions_for(self, img: bytes):
        return (
            ("Secure", 0, 0x7C00, _digest(img[:0x7C00])),
            ("NSC", 0x7C00, 0x8000, _digest(img[0x7C00:0x8000])),
            ("Non-secure", 0x8000, 0xA000, _digest(img[0x8000:0xA000])),
        )

    def _run_recovery(self, start_40k: bytes, *, skip_reset_expected: bool = False):
        baseline = self.ic.Snapshot(
            code=self.rev1_40k + self.tail,
            options=self.fx.OPTIONS,
            records=self.fx.RECORDS,
            retained=self.retained,
        )
        board = SimulatedBoard(
            code=start_40k + self.tail,
            options=self.fx.OPTIONS,
            records=self.fx.RECORDS,
            retained=self.retained,
        )
        link = SimLink(self.ic, board, reset_pc=0x2FE4)
        with (
            mock.patch.object(self.ic, "IMAGE_HASH", _digest(self.rev1_40k)),
            mock.patch.object(self.ic, "START_40K_HASH", _digest(self.rev1_40k)),
            mock.patch.object(self.ic, "REGIONS", self._regions_for(self.rev1_40k)),
            mock.patch.object(self.ic, "START_REGIONS", self._regions_for(self.rev1_40k)),
            mock.patch.object(self.ic, "H021_REGIONS", self._regions_for(self.rev2_40k)),
            mock.patch.object(self.ic, "OPTIONS_HASH", _digest(self.fx.OPTIONS)),
            mock.patch.object(self.ic, "RECORD_HASHES", tuple(_digest(r) for r in self.fx.RECORDS)),
            mock.patch.object(self.ic, "EXPECTED_RETAINED_SHA256", _digest(self.retained)),
            mock.patch.object(self.ic, "verify_protected_tail", return_value=None),
        ):
            res = self.ic.run_installation(link, self.rev1_40k, baseline, h021_image=self.rev2_40k)
        return res, board

    def test_positive_interrupted_states_restore_rev1(self):
        # 1. Phase 0 Rev 2 Secure + Rev 1 NS
        res, board = self._run_recovery(self.rev2_40k[:0x8000] + self.rev1_40k[0x8000:0xA000])
        self.assertEqual(res, self.ic.INSTALL_PASS_RESULT)
        self.assertEqual(board.code[:0xA000], self.rev1_40k)

        # 2. Phase 0 Rev 2 Secure + erased NS
        res, board = self._run_recovery(self.rev2_40k[:0x8000] + b"\xFF" * 0x2000)
        self.assertEqual(res, self.ic.INSTALL_PASS_RESULT)
        self.assertEqual(board.code[:0xA000], self.rev1_40k)

        # 3. Interrupted Phase 0 Secure partial (skips reset_and_halt)
        partial_sec = (
            self.rev2_40k[:0x2000]
            + b"\xFF" * 0x2000
            + self.rev1_40k[0x4000:0x8000]
            + self.rev1_40k[0x8000:0xA000]
        )
        res, board = self._run_recovery(partial_sec, skip_reset_expected=True)
        self.assertEqual(res, self.ic.INSTALL_PASS_RESULT)
        self.assertEqual(board.code[:0xA000], self.rev1_40k)

    def test_negative_states_refused_without_flash_write(self):
        for bad_40k, expected_state in (
            (self.rev1_40k, "H021_REV1_INTACT"),
            (self.rev2_40k, "H021_REV2_COMPLETE"),
            (b"\x00" * 0x8000 + self.rev1_40k[0x8000:0xA000], "UNEXPECTED_IMAGE_STATE"),
            (self.rev2_40k[:0x8000] + b"\x00" * 0x2000, "UNEXPECTED_IMAGE_STATE"),
        ):
            with self.subTest(expected_state=expected_state):
                with self.assertRaisesRegex(self.ic.StopInstallation, expected_state):
                    self._run_recovery(bad_40k)

    def test_failed_attempt_evidence_validation(self):
        self.assertEqual(self.lw.CONFIRM_TOKEN, "H021-INTERRUPTED-REV1-TO-REV2-RECOVERY")
        with tempfile.TemporaryDirectory() as td:
            fdir = Path(td)
            (fdir / "attempt.lock").write_text("locked", encoding="utf-8")
            (fdir / "launch.lock").write_text("launched", encoding="utf-8")
            (fdir / "retained_before.bin").write_bytes(self.retained)
            log_path = fdir / "install.log"
            log_path.write_text("PROFILE=H021_REV1_TO_H021_REV2\nEND_DOWNLOAD_RC phase=1 rc=4096\n", encoding="utf-8")
            sums = (
                f"{_digest(log_path.read_bytes())}  install.log\n"
                f"{_digest(self.retained)}  retained_before.bin\n"
            )
            (fdir / "SHA256SUMS").write_text(sums, encoding="utf-8")
            self.lw.verify_failed_attempt_evidence(fdir, _digest(self.retained))

            # Completed Profile 1 log must be rejected
            log_path.write_text(
                "PROFILE=H021_REV1_TO_H021_REV2\nINSTALL_H021_REV1_TO_REV2_2PHASE_READBACK_PASS_STARTUP_NOT_AUTHORIZED\n",
                encoding="utf-8",
            )
            (fdir / "SHA256SUMS").write_text(
                f"{_digest(log_path.read_bytes())}  install.log\n", encoding="utf-8"
            )
            with self.assertRaisesRegex(self.ic.StopInstallation, "already completed cleanly"):
                self.lw.verify_failed_attempt_evidence(fdir, _digest(self.retained))


class TestProfile1And2TokensAndCore(unittest.TestCase):
    """Verify Profile 1 & Profile 2 confirmation tokens and 2-phase install/rollback."""

    def test_profile1_and_profile2_tokens_and_install(self):
        for pdir, expected_token, start_pc in (
            (P1_DIR, "H021-REV1-TO-H021-REV2", 0x3020),
            (P2_DIR, "H021-REV2-TO-H020-STANDALONE", 0x2FE4),
        ):
            with self.subTest(profile=pdir.name):
                ic, _, fx, lw = _load_pkg_modules(pdir, pdir.name)
                self.assertEqual(lw.CONFIRM_TOKEN, expected_token)
                start_40k = _make_image(0x31)
                target_40k = _make_image(0x61)
                tail = b"\xAA" * (ic.FLASH_SIZE - ic.IMAGE_SIZE)
                retained = fx.BASELINE.retained
                baseline = ic.Snapshot(
                    code=start_40k + tail,
                    options=fx.OPTIONS,
                    records=fx.RECORDS,
                    retained=retained,
                )
                board = SimulatedBoard(
                    code=start_40k + tail,
                    options=fx.OPTIONS,
                    records=fx.RECORDS,
                    retained=retained,
                )
                link = SimLink(ic, board, reset_pc=start_pc)
                start_regs = (
                    ("Secure", 0, 0x7C00, _digest(start_40k[:0x7C00])),
                    ("NSC", 0x7C00, 0x8000, _digest(start_40k[0x7C00:0x8000])),
                    ("Non-secure", 0x8000, 0xA000, _digest(start_40k[0x8000:0xA000])),
                )
                target_regs = (
                    ("Secure", 0, 0x7C00, _digest(target_40k[:0x7C00])),
                    ("NSC", 0x7C00, 0x8000, _digest(target_40k[0x7C00:0x8000])),
                    ("Non-secure", 0x8000, 0xA000, _digest(target_40k[0x8000:0xA000])),
                )
                with (
                    mock.patch.object(ic, "START_40K_HASH", _digest(start_40k)),
                    mock.patch.object(ic, "IMAGE_HASH", _digest(target_40k)),
                    mock.patch.object(ic, "START_REGIONS", start_regs),
                    mock.patch.object(ic, "REGIONS", target_regs),
                    mock.patch.object(ic, "OPTIONS_HASH", _digest(fx.OPTIONS)),
                    mock.patch.object(ic, "RECORD_HASHES", tuple(_digest(r) for r in fx.RECORDS)),
                    mock.patch.object(ic, "EXPECTED_RETAINED_SHA256", _digest(retained)),
                    mock.patch.object(ic, "verify_protected_tail", return_value=None),
                ):
                    res = ic.run_installation(link, target_40k, baseline)
                self.assertEqual(res, ic.INSTALL_PASS_RESULT)
                self.assertEqual(board.code[:0xA000], target_40k)


if __name__ == "__main__":
    unittest.main()
