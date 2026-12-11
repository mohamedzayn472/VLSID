"""Exercise the board command against the records made by the C mock Flash."""

import contextlib
import io
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import provision_board as provision


class MockBoard:
    def __init__(self, args):
        self.before = Path(args.backup).read_bytes()
        self.after = (Path(args.backup).parent / "mock-after.bin").read_bytes()
        self.image, self.mailbox = provision.manifest_inputs(args.build)
        self.options = {0x0100A100: Path(args.ofs0).read_bytes(),
                        0x0100A200: Path(args.ofs1_sec).read_bytes()}
        self.dflash = self.before
        self.status = provision.READY
        self.request = b"\0" * 44
        self.sessions = 0
        self.writes = []

    def connect(self, dll, mailbox):
        assert mailbox is None or mailbox == self.mailbox
        return self

    def __enter__(self):
        self.sessions += 1
        return self

    def __exit__(self, *unused):
        return False

    def read(self, address, size):
        if address == self.mailbox:
            memory = struct.pack("<iI", self.status, 0) + self.request
            return memory[:size]
        if address == self.mailbox + 8:
            return self.request
        memory = {provision.BASE: self.dflash, 0: self.image,
                  0x400E0018: struct.pack("<5I", *provision.PARTITION), **self.options}
        result = memory[address]
        assert len(result) == size
        return result

    def stage(self, offset, value):
        self.writes.append(offset)
        if offset == 8:
            self.request = value
        else:
            assert offset == 4 and value == struct.pack("<I", provision.START)
            assert struct.unpack("<III", self.request[:12]) == (42, 7, 21)
            provision.verify_result(self.before, self.after, self.request)
            self.request = bytes(44)
            self.dflash = self.after
            self.status = provision.DONE


class OfflineProvisionCheck(unittest.TestCase):
    def setUp(self):
        host = HOST
        self.args = SimpleNamespace(backup=host / "mock-before.bin", build=BUILD,
                                    ofs0=host / "mock-ofs0.bin", ofs1_sec=host / "mock-ofs1sec.bin",
                                    key_file=host / "test-only.key", dll="no-real-dll",
                                    device=42, key_version=7, initial_boot=21)
        self.args.ofs0.write_bytes(bytes(4))
        self.args.ofs1_sec.write_bytes(b"\x12\x34\x56\x78")
        self.board = MockBoard(self.args)

    def test_apply_with_fresh_readback_and_no_key_output(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            provision.apply(self.args, self.board.connect)
        self.assertEqual(self.board.sessions, 2)
        self.assertEqual(self.board.writes, [8, 4])
        self.assertIn("Both A records verified", output.getvalue())
        self.assertNotIn(self.args.key_file.read_bytes().hex(), output.getvalue())

    def test_wrong_target_or_changed_flash_refuses_to_stage(self):
        original = self.board.image
        self.board.image = b"\0" * len(original)
        with self.assertRaisesRegex(RuntimeError, "Loaded code"):
            provision.apply(self.args, self.board.connect)
        self.board.image = original
        self.board.dflash = bytes(provision.SIZE)
        with self.assertRaisesRegex(RuntimeError, "differs from the approved backup"):
            provision.apply(self.args, self.board.connect)
        self.assertEqual(self.board.writes, [])

    def test_occupied_backup_refuses_before_opening_probe(self):
        self.args.backup = Path(self.args.backup).with_name("mock-after.bin")
        with self.assertRaisesRegex(RuntimeError, "occupied"):
            provision.apply(self.args, self.board.connect)
        self.assertEqual(self.board.sessions, 0)

    def test_backup_is_passive_and_never_replaces_files(self):
        with tempfile.TemporaryDirectory(dir=HOST) as parent:
            self.args.output = Path(parent) / "snapshot"
            with contextlib.redirect_stdout(io.StringIO()):
                provision.backup_flash(self.args, self.board.connect)
            self.assertEqual((self.args.output / "data-flash.bin").read_bytes(), self.board.before)
            self.assertEqual((self.args.output / "ofs0.bin").read_bytes(), self.args.ofs0.read_bytes())
            self.assertEqual((self.args.output / "ofs1-sec.bin").read_bytes(), self.args.ofs1_sec.read_bytes())
            with self.assertRaisesRegex(RuntimeError, "new backup directory"):
                provision.backup_flash(self.args, self.board.connect)
        self.assertEqual(self.board.sessions, 1)
        self.assertEqual(self.board.writes, [])

    def test_wrong_readback_catches_each_protected_region(self):
        request = provision.request_bytes(42, 7, 21, Path(self.args.key_file).read_bytes())
        for offset in (0, 0x80, provision.KEY_B, provision.BOOT_B, 0xF00, 0xFFF):
            data = bytearray(self.board.after)
            data[offset] ^= 1
            with self.assertRaisesRegex(RuntimeError, "outside the two A slots"):
                provision.verify_result(self.board.before, data, request)


if __name__ == "__main__":
    BUILD = Path(sys.argv.pop(1)).resolve()
    HOST = Path(sys.argv.pop(1)).resolve()
    unittest.main()
