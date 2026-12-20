from __future__ import annotations

import hashlib
import importlib
import os
from pathlib import Path
import struct
import sys
import tempfile
import types
import unittest
import zipfile

PKG_ROOT = Path(__file__).resolve().parent.parent


def load_profile(profile_name: str):
    pdir = PKG_ROOT / "profiles" / profile_name
    for mod_name in ("installer_core", "jlink_adapter", "v33_fixtures", "v33_live_wrapper"):
        sys.modules.pop(mod_name, None)
    sys.path.insert(0, str(pdir))
    try:
        core = importlib.import_module("installer_core")
        adapter = importlib.import_module("jlink_adapter")
        fixtures = importlib.import_module("v33_fixtures")
        wrapper = importlib.import_module("v33_live_wrapper")
        return core, adapter, fixtures, wrapper
    finally:
        sys.path.remove(str(pdir))


def make_synth_40k(tag: bytes) -> bytes:
    buf = bytearray([0xFF]) * 0xA000
    buf[0:16] = tag.ljust(16, b"_")[:16]
    buf[0x7C00:0x7C10] = (tag + b"_NSC").ljust(16, b"_")[:16]
    buf[0x8000:0x8400] = (tag + b"_NS").ljust(16, b"_")[:16] * 64
    return bytes(buf)


class MockRawJLink:
    def __init__(self, flash_bytes: bytes, opts: bytes, recs: tuple[bytes, ...], retained: bytes, dll_path: str) -> None:
        self.flash = bytearray(flash_bytes)
        self.opts = bytes(opts)
        self.recs = tuple(recs)
        self.retained = bytes(retained)
        self.mem: dict[int, int] = {
            0xE000EDF0: 0x00130003,
            0xE000ED28: 0,
            0xE000ED2C: 0,
            0xE000EDE4: 0,
            0xE000EE08: 0x00010000,
            0x400E0014: 0x00008000,
            0x400E0018: 0x00008000,
            0x400E001C: 0x00007C00,
            0x400E0020: 0x00000000,
            0x400E0024: 0x00002000,
            0x400E0028: 0x00002000,
            0x400E000C: 0x00000000,
            0x400E0010: 0x00000000,
            0x40008070: 0x0000000C,
            0x40006308: 0x00000181,
            0x4000630C: 0x00000182,
            0x407FE084: 0x0000,
            0x407FE010: 0x00,
            0x2000357C: 0x00040001,  # H021 Rev 1 gw / H021 Rev 2 state
            0x2000358C: 8,           # H021 Rev 1 state = COOLDOWN
            0x2000356C: 0x00040001,  # H021 Rev 2 gw
        }
        self.halted = True
        self.regs = {15: 0x3020, 16: 0x01000000, 17: 0x20001020, 22: 0x00010000}
        self.queued: list[tuple[int, int]] = []
        self.pending: list[tuple[int, bytes]] = []
        self.connects = 0
        self.halt_calls = 0
        self.reset_pc = 0x3020
        self.reset_msp = 0x20001020

        raw = self

        class DLL:
            _name = dll_path

            @staticmethod
            def JLINKARM_GetDLLVersion() -> int:
                return 101200

            @staticmethod
            def JLINKARM_Reset() -> int:
                raw.halted = True
                raw.mem[0xE000EDF0] = 0x00130003
                raw.regs[15] = raw.reset_pc
                raw.regs[17] = raw.reset_msp
                raw.regs[16] = 0x01000000
                return 0

            @staticmethod
            def JLINKARM_Halt() -> int:
                raw.halt_calls += 1
                raw.halted = True
                raw.mem[0xE000EDF0] = 0x00130003
                return 0

            @staticmethod
            def JLINKARM_ReadReg(idx: int) -> int:
                return raw.regs.get(idx, 0)

            @staticmethod
            def JLINKARM_GetRegisterList(ptr, count: int) -> int:
                reg_ids = (15, 16, 17, 22)
                n = min(len(reg_ids), count)
                for i in range(n):
                    ptr[i] = reg_ids[i]
                return n

            @staticmethod
            def JLINKARM_GetRegisterName(idx: int) -> bytes:
                return {15: b"R15 (PC)", 16: b"XPSR", 17: b"MSP_S", 22: b"DSCSR"}.get(int(idx), b"UNKNOWN")

            @staticmethod
            def JLINKARM_BeginDownload(flags: int) -> None:
                raw.pending.clear()

            @staticmethod
            def JLINKARM_EndDownload() -> int:
                total = 0
                for addr, data in raw.pending:
                    raw.flash[addr : addr + len(data)] = data
                    total += len(data)
                raw.pending.clear()
                return total

        self.dll = DLL()

    def OpenEx(self, _a, _b):
        return 0

    def Close(self):
        return 0

    def TIF_Select(self, _t):
        return 0

    def SetSpeed(self, _s):
        return 0

    def Connect(self):
        self.connects += 1
        return 0

    def IsHalted(self) -> int:
        return 1 if self.halted else 0

    def ExecCommand(self, cmd: bytes, reply, size: int) -> int:
        reply.raw = b"\x00" * size
        return 0

    def u32(self, addr: int) -> int:
        return self.mem.get(addr, 0)

    def u16(self, addr: int) -> int:
        return self.mem.get(addr, 0) & 0xFFFF

    def u8(self, addr: int) -> int:
        return self.mem.get(addr, 0) & 0xFF

    def read(self, addr: int, length: int) -> bytes:
        if addr == 0x0100A100:
            return self.opts[:length]
        if addr == 0x20001F80:
            return self.retained[:length]
        if addr in self.mem and length == 4:
            return struct.pack("<I", self.mem[addr])
        for (raddr, rlen), rdata in zip(
            ((0x08000000, 4), (0x08000080, 64), (0x080000C0, 64), (0x08000100, 64), (0x08000140, 64), (0x08000F00, 128), (0x08000F80, 128)),
            self.recs,
        ):
            if addr == raddr and length == rlen:
                return rdata
        if addr + length <= len(self.flash):
            return bytes(self.flash[addr : addr + length])
        return b"\x00" * length

    def write_mem(self, addr: int, a, b=None) -> int:
        data = bytes(b[:a]) if b is not None else bytes(a)
        self.queued.append((addr, len(data)))
        self.pending.append((addr, data))
        return len(data)

    WriteMem = write_mem


def mock_dll_loader(path):
    class Lib:
        _name = str(path)
        JLINKARM_GetDLLVersion = staticmethod(lambda: 101200)
    return Lib()


class TestH021Rev2Suite(unittest.TestCase):
    def test_wifi_at_trtrm_fix_and_fast_cadence_sources(self) -> None:
        sci9 = (PKG_ROOT / "firmware_ns" / "src" / "sci9_transport.c").read_text(encoding="utf-8")
        net = (PKG_ROOT / "firmware_ns" / "src" / "net_core.c").read_text(encoding="utf-8")
        cfg = (PKG_ROOT / "firmware_ns" / "src" / "h020_net_config.h").read_text(encoding="utf-8")
        logic = (PKG_ROOT / "firmware_s" / "src" / "demo_headers" / "demo_logic.h").read_text(encoding="utf-8")

        # Verify sci9_transport.c accepts ERROR / ERROR: as terminal without latching sci9.failed
        self.assertIn('"ERROR:"', sci9)
        self.assertIn("(ok||err)&&(!cid||got||err)", sci9)
        # Verify net_core.c uses best_effort_cleanup (resets sci9 on timeout without failing net_session)
        self.assertIn("best_effort_cleanup", net)
        self.assertIn("sci9_reset(s->ctx)", net)
        # Verify fast cadence & key redaction
        self.assertIn("#define DEMO_SAMPLE_PERIOD_US 20000U", logic)
        self.assertIn("#define H020_BOOT_SETTLE_MS 5000U", cfg)
        self.assertIn("#define H020_COOLDOWN_MS    500U", cfg)
        self.assertFalse((PKG_ROOT / "firmware_s" / "src" / "h021_key_table.h").exists())

    def test_h021_rev1_to_rev2_and_rollback_to_h020(self) -> None:
        h20 = make_synth_40k(b"H020")
        h21_r1 = make_synth_40k(b"H21A")
        h21_r2 = make_synth_40k(b"H21B")
        tail = b"\xFF" * (0x40000 - 0xA000)
        opts = b"\xAA" * 512
        recs = (b"\x01" * 4, b"\x02" * 64, b"\x03" * 64, b"\x04" * 64, b"\x05" * 64, b"\x06" * 128, b"\x07" * 128)
        retained = b"\x7A" * 128

        def pin(core, start_img, target_img):
            core.START_40K_HASH = hashlib.sha256(start_img).hexdigest()
            core.IMAGE_HASH = hashlib.sha256(target_img).hexdigest()
            core.START_REGIONS = (
                ("Secure", 0, 0x7C00, hashlib.sha256(start_img[:0x7C00]).hexdigest()),
                ("NSC", 0x7C00, 0x8000, hashlib.sha256(start_img[0x7C00:0x8000]).hexdigest()),
                ("Non-secure", 0x8000, 0xA000, hashlib.sha256(start_img[0x8000:0xA000]).hexdigest()),
            )
            core.REGIONS = (
                ("Secure", 0, 0x7C00, hashlib.sha256(target_img[:0x7C00]).hexdigest()),
                ("NSC", 0x7C00, 0x8000, hashlib.sha256(target_img[0x7C00:0x8000]).hexdigest()),
                ("Non-secure", 0x8000, 0xA000, hashlib.sha256(target_img[0x8000:0xA000]).hexdigest()),
            )
            core.ORIGINAL_HASH = hashlib.sha256(start_img + tail).hexdigest()
            core.H017_40K_MIDSTATE = core.sha256_midstate_blocks(start_img)
            core.OPTIONS_HASH = hashlib.sha256(opts).hexdigest()
            core.RECORD_HASHES = tuple(hashlib.sha256(r).hexdigest() for r in recs)
            core.EXPECTED_RETAINED_SHA256 = hashlib.sha256(retained).hexdigest()

        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            bdir = tdp / "base"
            rdir = tdp / "recs"
            bdir.mkdir(); rdir.mkdir()
            (bdir / "options_before.bin").write_bytes(opts)
            for idx, r in enumerate(recs):
                (rdir / f"record_{idx}.bin").write_bytes(r)

            dll = tdp / "libjlinkarm.so"
            dll.write_bytes(b"MOCK_DLL")

            def make_h021_zip(name, img):
                zp = tdp / name
                with zipfile.ZipFile(zp, "w") as zf:
                    zf.writestr("H021_combined_48k.bin", img + (b"\xFF" * 0x2000))
                    zf.writestr("H021_s_32k.bin", img[:0x8000])
                    zf.writestr("H021_ns_16k.bin", img[0x8000:0xA000] + (b"\xFF" * 0x2000))
                return zp

            z_r1 = make_h021_zip("h21_r1.zip", h21_r1)
            z_r2 = make_h021_zip("h21_r2.zip", h21_r2)
            z_20 = tdp / "h20.zip"
            with zipfile.ZipFile(z_20, "w") as zf:
                zf.writestr("H020_combined_40k.bin", h20)
                zf.writestr("H020_ns_8k.bin", h20[0x8000:0xA000])

            orig_stat = Path.stat
            if os.name == "nt":
                class FakeStat:
                    def __init__(self, st):
                        self._st = st
                        self.st_mode = st.st_mode & ~0o077
                    def __getattr__(self, name):
                        return getattr(self._st, name)
                Path.stat = lambda p, *a, **kw: FakeStat(orig_stat(p, *a, **kw))
            try:
                # Profile 1: H021 Rev 1 -> H021 Rev 2 (with quiescence wait on 0x2000358C)
                c1, a1, _, w1 = load_profile("profile_1_h021_rev1_to_h021_rev2")
                a1.DLL_HASH = hashlib.sha256(b"MOCK_DLL").hexdigest()
                a1.H020_QUIESCE_POLL_SEC = 0.01
                a1.H020_QUIESCE_TIMEOUT_SEC = 0.15
                pin(c1, h21_r1, h21_r2)
                (bdir / "secure_before.bin").write_bytes(h21_r1[:0x8000])
                (bdir / "nonsecure_before.bin").write_bytes(h21_r1[0x8000:] + tail)
                raw1 = MockRawJLink(h21_r1 + tail, opts, recs, retained, str(dll))
                raw1.halted = False
                raw1.mem[0xE000EDF0] = 0x01100001
                att1 = tdp / "att1"
                att1.mkdir(mode=0o700); os.chmod(att1, 0o700)
                rc1 = w1.execute_wrapper(
                    mode="install", dll_path=dll, attempt_dir=att1, baseline_dir=bdir, records_dir=rdir,
                    elf_zip=z_r2, start_elf_zip=z_r1,
                    confirm_flash="H021-REV1-TO-H021-REV2", halt_if_running=True,
                    provider_factory=lambda _p: (raw1, types.SimpleNamespace()), dll_loader=mock_dll_loader,
                )
                self.assertEqual(rc1, 0)
                self.assertEqual(raw1.queued, [(0x0000, 0x8000), (0x8000, 0x2000)])
                self.assertEqual(raw1.halt_calls, 1)
                self.assertEqual(bytes(raw1.flash[:0xA000]), h21_r2)

                # Profile 2: H021 Rev 2 -> H020 rollback (with quiescence wait on 0x2000357C)
                c2, a2, _, w2 = load_profile("profile_2_h021_rev2_to_h020")
                a2.DLL_HASH = hashlib.sha256(b"MOCK_DLL").hexdigest()
                a2.H020_QUIESCE_POLL_SEC = 0.01
                a2.H020_QUIESCE_TIMEOUT_SEC = 0.15
                pin(c2, h21_r2, h20)
                (bdir / "secure_before.bin").write_bytes(h21_r2[:0x8000])
                (bdir / "nonsecure_before.bin").write_bytes(h21_r2[0x8000:] + tail)
                raw2 = MockRawJLink(h21_r2 + tail, opts, recs, retained, str(dll))
                raw2.reset_pc = 0x2FE4
                raw2.regs[15] = 0x2FE4
                raw2.mem[0x2000357C] = 8  # H021 Rev 2 state = COOLDOWN
                att2 = tdp / "att2"
                att2.mkdir(mode=0o700); os.chmod(att2, 0o700)
                rc2 = w2.execute_wrapper(
                    mode="install", dll_path=dll, attempt_dir=att2, baseline_dir=bdir, records_dir=rdir,
                    elf_zip=z_20, start_elf_zip=z_r2,
                    confirm_flash="H021-REV2-TO-H020-STANDALONE", halt_if_running=True,
                    provider_factory=lambda _p: (raw2, types.SimpleNamespace()), dll_loader=mock_dll_loader,
                )
                self.assertEqual(rc2, 0)
                self.assertEqual(raw2.queued, [(0x0000, 0x8000), (0x8000, 0x2000)])
                self.assertEqual(bytes(raw2.flash[:0xA000]), h20)
            finally:
                Path.stat = orig_stat


if __name__ == "__main__":
    unittest.main(verbosity=2)
