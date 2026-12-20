from __future__ import annotations

import ctypes as ct
import hashlib
import hmac
import importlib
import json
import os
from pathlib import Path
import socket
import struct
import sys
import tempfile
import time
import types
import unittest
import zipfile

PKG_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PKG_ROOT / "host"))
sys.path.insert(0, str(PKG_ROOT / "tools"))

import h021_authenticated_receiver as rx  # noqa: E402
import h021_demo_harness as harness  # noqa: E402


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
    buf[0x8000:0x8010] = (tag + b"_NS").ljust(16, b"_")[:16]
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
            0x200034B0: 0x00030001,
            0x200034C0: 8,  # COOLDOWN
            0x2000357C: 0x00040001,
            0x40020000: 0,
            0x40030000: 0,
            0x40040000: 0,
            0x40060000: 0,
            0x40080000: 0,
            0x40010000: 0,
        }
        self.halted = True
        self.pc = 0x2880
        self.msp = 0x20001020
        self.xpsr = 0x01000000
        self.regs = {15: 0x2880, 16: 0x01000000, 17: 0x20001020, 22: 0x00010000}
        self.queued: list[tuple[int, int]] = []
        self.pending: list[tuple[int, bytes]] = []
        self.connects = 0
        self.halt_calls = 0
        self.reset_pc = 0x2880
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
                raw.regs[13] = raw.reset_msp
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
            def JLINKARM_WriteMem(addr: int, size: int, buf) -> int:
                data = bytes(buf[:size])
                raw.queued.append((addr, size))
                raw.pending.append((addr, data))
                return size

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


class TestH021AuthSuite(unittest.TestCase):
    def test_wire_sizes_and_key_redaction(self) -> None:
        self.assertEqual(rx.HDR_STRUCT.size, 48)
        self.assertEqual(rx.H021_TSA2_BYTES, 656)
        self.assertEqual(rx.H021_TSF2_BYTES, 80)
        # Ensure public package contains no private key file or generated h021_key_table.h
        self.assertFalse((PKG_ROOT / "firmware_s" / "src" / "h021_key_table.h").exists())
        self.assertTrue((PKG_ROOT / "firmware_s" / "src" / "h021_key_table.h.example").is_file())

    def test_competition_a1_to_a8_and_trusted_preservation(self) -> None:
        results = harness.run_isolated_demo_tests()
        self.assertEqual(len(results), 9)
        for k, v in results.items():
            self.assertTrue(v.startswith("PASS"), f"{k} -> {v}")

        # Verify rejected packets never overwrite trusted telemetry or leak key
        key = hashlib.sha256(b"PRESERVATION_TEST_KEY").digest()
        st = rx.AuthenticatedReceiverState(key)
        f_ok = harness.build_tsa2_frame(key, 0xABCDEF0123456789, 0x1111, seq=1, a0=2760, a1=1380)
        st.process_frame(f_ok, now=100.0)
        snap_before = st.snapshot(now=101.0)
        self.assertEqual(snap_before["trusted"]["ntc_c"], 26.427)

        # Replay + tampered + wrong key
        st.process_frame(f_ok, now=102.0)
        bad = bytearray(harness.build_tsa2_frame(key, 0xABCDEF0123456789, 0x1111, seq=2, a0=2760, a1=600))
        bad[60] ^= 0x55
        st.process_frame(bytes(bad), now=103.0)
        st.process_frame(harness.build_tsa2_frame(b"\x00" * 32, 0x9999, 0x1111, seq=2), now=104.0)

        snap_after = st.snapshot(now=105.0)
        self.assertEqual(snap_after["trusted"], snap_before["trusted"])
        self.assertEqual(snap_after["accepted_count"], 1)
        self.assertEqual(snap_after["rejected_count"], 3)
        self.assertEqual(snap_after["replay_count"], 1)
        self.assertEqual(snap_after["hmac_mismatch_count"], 1)
        self.assertEqual(snap_after["auth_failure_count"], 2)
        self.assertNotIn(key.hex(), json.dumps(snap_after))

    def test_warming_substitution_and_tcp_restart_persistence(self) -> None:
        key = hashlib.sha256(b"TCP_PERSIST_KEY").digest()
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            state_file = tdp / "state.json"
            st = rx.AuthenticatedReceiverState(key, state_file=state_file, log_file=tdp / "log.jsonl")
            srv = rx.start_tcp_server("127.0.0.1", 0, st)
            port = srv.getsockname()[1]
            try:
                f1 = harness.build_tsa2_frame(key, 0x42, 0xAA, seq=1, a0=2760, a1=1380)
                harness.send_tcp_frame("127.0.0.1", port, f1)
                deadline = time.time() + 3.0
                while time.time() < deadline and st.snapshot()["accepted_count"] < 1:
                    time.sleep(0.02)
                self.assertEqual(st.snapshot()["accepted_count"], 1)

                # Warming challenge: flat R_NTC -> SUBSTITUTION_SUSPECTED
                st.start_warming_challenge()
                for s_idx in (2, 3, 4):
                    harness.send_tcp_frame("127.0.0.1", port, harness.build_tsa2_frame(key, 0x42, 0xAA, seq=s_idx, a0=2760, a1=1380))
                deadline = time.time() + 3.0
                while time.time() < deadline and st.snapshot()["accepted_count"] < 4:
                    time.sleep(0.02)
                self.assertEqual(st.snapshot()["trusted"]["sensor_health"], "SUBSTITUTION_SUSPECTED")
            finally:
                srv.close()

            # Restart state from state_file and verify replay of seq=4 is rejected
            st2 = rx.AuthenticatedReceiverState(key, state_file=state_file)
            res = st2.process_frame(harness.build_tsa2_frame(key, 0x42, 0xAA, seq=4))
            self.assertFalse(res["accepted"])
            self.assertEqual(res["status"], "REPLAY_DETECTED")

    def test_replay_state_fail_closed_and_first_init(self) -> None:
        key = hashlib.sha256(b"REPLAY_STATE_FAIL_CLOSED_KEY").digest()
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            # First-time init when state_file does not exist
            missing = tdp / "nonexistent_state.json"
            st = rx.AuthenticatedReceiverState(key, state_file=missing)
            self.assertEqual(st.snapshot()["accepted_count"], 0)

            # Corrupted JSON must fail closed
            corrupt = tdp / "corrupt.json"
            corrupt.write_text("{not valid json", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                rx.AuthenticatedReceiverState(key, state_file=corrupt)

            # Invalid schema must fail closed
            bad_schema = tdp / "bad_schema.json"
            bad_schema.write_text(json.dumps({"boot_last_seq": "bad"}), encoding="utf-8")
            with self.assertRaises(RuntimeError):
                rx.AuthenticatedReceiverState(key, state_file=bad_schema)

            # Directory instead of file must fail closed
            dir_state = tdp / "dir_state"
            dir_state.mkdir()
            with self.assertRaises(RuntimeError):
                rx.AuthenticatedReceiverState(key, state_file=dir_state)

    def test_wrong_key_same_device_id_rejected(self) -> None:
        key = hashlib.sha256(b"RIGHT_KEY").digest()
        wrong_key = hashlib.sha256(b"WRONG_KEY").digest()
        st = rx.AuthenticatedReceiverState(key)
        dev_id = 0x1122334455667788
        f_ok = harness.build_tsa2_frame(key, dev_id, 0xAAAA, seq=1, a0=2760, a1=1380)
        self.assertTrue(st.process_frame(f_ok, now=10.0)["accepted"])
        snap_before = st.snapshot(now=11.0)["trusted"]

        # Same device_id signed with wrong key -> rejected without overwriting trusted state
        f_wrong_same_dev = harness.build_tsa2_frame(wrong_key, dev_id, 0xAAAA, seq=2, a0=2760, a1=600)
        res = st.process_frame(f_wrong_same_dev, now=12.0)
        self.assertFalse(res["accepted"])
        self.assertEqual(res["status"], "HMAC_MISMATCH")
        self.assertEqual(st.snapshot(now=13.0)["trusted"], snap_before)

if __name__ == "__main__":
    unittest.main(verbosity=2)
