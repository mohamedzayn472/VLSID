"""Check a backup offline or provision a new identity on a prepared RA6E2."""
from __future__ import print_function

import argparse
import ctypes
import hashlib
import json
import os
import struct
import sys
import time
import zlib

BASE = 0x08000000
SIZE = 4096
KEY_A, KEY_B, BOOT_A, BOOT_B = 0xE00, 0xE40, 0xE80, 0xEC0
SLOT_SIZE = 64
MAILBOX_SIZE = 52
READY, BUSY, DONE, START = 0x52454144, 0x42555359, 0x444F4E45, 0x50525631
PARTITION = (0x8000, 0x7C00, 0x1000, 0x2000, 0x2000)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def read_file(path, length):
    with open(path, "rb") as stream:
        data = stream.read(length + 1)
    require(len(data) == length, "Unexpected file size for %s" % os.path.basename(path))
    return data


def check_backup(data):
    require(len(data) == SIZE, "Expected exactly 4 KiB of Data Flash")
    for offset in (KEY_A, KEY_B, BOOT_A, BOOT_B):
        require(data[offset:offset + SLOT_SIZE] == b"\xff" * SLOT_SIZE,
                "Signer block 0x%08X is occupied; stop for migration review" % (BASE + offset))


def request_bytes(device, key_version, initial_boot, key):
    require(0 < device <= 0xFFFFFFFF and 0 < key_version <= 0xFFFFFFFF and
            0 < initial_boot < 0xFFFFFFFE, "Invalid device ID, key version or initial boot ID")
    require(len(key) == 32 and key != b"\x00" * 32 and key != struct.pack("<32B", *range(32)),
            "Use a dedicated, nonzero 32-byte key")
    return struct.pack("<III32s", device, key_version, initial_boot, key)


def committed(payload, marker):
    return payload + struct.pack("<II", zlib.crc32(payload) & 0xFFFFFFFF, marker)


def verify_result(before, after, request):
    device, key_version, initial_boot, key = struct.unpack("<III32s", request)
    key_slot = committed(struct.pack("<I HBB II Q 32s", 0x54534B50, 1, 0, 0, device,
                                     key_version, 1, key), 0x4B434D54)
    boot_slot = committed(struct.pack("<I HH II Q 32x", 0x54534249, 1, 0, initial_boot,
                                      0, 1), 0x42434D54)
    require(len(after) == SIZE, "Incomplete Data Flash readback")
    require(after[:KEY_A] == before[:KEY_A] and after[KEY_B:BOOT_A] == before[KEY_B:BOOT_A] and
            after[BOOT_B:] == before[BOOT_B:], "Data Flash outside the two A slots changed")
    require(after[KEY_A:KEY_B] == key_slot, "Key record readback mismatch")
    require(after[BOOT_A:BOOT_B] == boot_slot, "Initial boot record readback mismatch")


def manifest_inputs(build):
    image = read_file(os.path.join(build, "thermoseal_demo_provision_code_only.bin"), 0x8000)
    with open(os.path.join(build, "provision-manifest.json"), "r") as stream:
        manifest = json.load(stream)
    require(manifest["format"] == 1 and
            hashlib.sha256(image).hexdigest().lower() == manifest["image_sha256"].lower(),
            "Provisioning image and manifest do not match")
    mailbox = manifest["mailbox"]
    require(mailbox % 4 == 0 and 0x20000000 <= mailbox <= 0x20001F80 - MAILBOX_SIZE,
            "Provisioning mailbox is outside the allowed Secure SRAM")
    return image, mailbox


class JLink(object):
    def __init__(self, dll_path, mailbox):
        require(os.name == "nt" and ctypes.sizeof(ctypes.c_void_p) == 4,
                "Use the bench's bundled 32-bit Python for J-Link")
        self.mailbox = mailbox
        self.dll = ctypes.CDLL(dll_path)
        signatures = {
            "OpenEx": (ctypes.c_char_p, [ctypes.c_void_p, ctypes.c_void_p]),
            "Close": (None, []),
            "ExecCommand": (ctypes.c_int, [ctypes.c_char_p, ctypes.c_void_p, ctypes.c_int]),
            "TIF_Select": (ctypes.c_int, [ctypes.c_int]),
            "SetSpeed": (None, [ctypes.c_int]),
            "Connect": (ctypes.c_int, []),
            "IsHalted": (ctypes.c_uint8, []),
            "ReadMemEx": (ctypes.c_int, [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]),
            "WriteMem": (ctypes.c_int, [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]),
        }
        for name, (result, args) in signatures.items():
            function = getattr(self.dll, "JLINKARM_" + name)
            function.restype = result
            function.argtypes = args
            setattr(self, name, function)

    def __enter__(self):
        require(not self.OpenEx(None, None), "J-Link open failed")
        try:
            for command in (b"device=R7FA6E2BB", b"SetAllowFlashCache=0", b"SetRestartOnClose=0"):
                output = ctypes.create_string_buffer(512)
                require(self.ExecCommand(command, output, len(output)) >= 0, "J-Link setup failed")
            require(self.TIF_Select(1) == 0, "SWD selection failed")
            self.SetSpeed(4000)
            require(self.Connect() == 0, "J-Link attach failed")
            self.require_running()
            return self
        except BaseException:
            self.Close()
            raise

    def __exit__(self, *unused):
        self.Close()

    def read(self, address, length):
        buf = ctypes.create_string_buffer(length)
        require(self.ReadMemEx(address, length, buf, 0) == length,
                "Short read at 0x%08X" % address)
        return buf.raw

    def require_running(self):
        cs, = struct.unpack("<I", self.read(0xE000EDF0, 4))
        require(not self.IsHalted() and not (cs & 0x20000), "Core is halted")

    def stage(self, offset, value):
        require(self.mailbox is not None and ((offset == 8 and len(value) == 44) or
                (offset == 4 and value == struct.pack("<I", START))), "Invalid mailbox write")
        buf = (ctypes.c_uint8 * len(value)).from_buffer_copy(value)
        try:
            require(self.WriteMem(self.mailbox + offset, len(value), buf) >= 0,
                    "Secure SRAM mailbox write failed")
        finally:
            ctypes.memset(buf, 0, len(value))


def verify_target(link, image, options):
    require(link.read(0, len(image)) == image, "Loaded code is not the provisioning image")
    require(struct.unpack("<5I", link.read(0x400E0018, 20)) == PARTITION,
            "Board TrustZone partition differs from the H-017 baseline")
    for address, value in options:
        require(link.read(address, 4) == value, "Option word mismatch at 0x%08X" % address)


def send_request(link, mailbox, request):
    require(link.read(mailbox, MAILBOX_SIZE) == struct.pack("<i48x", READY),
            "Provisioning mailbox is not ready and empty")
    trigger_attempted = False
    try:
        link.stage(8, request)
        require(link.read(mailbox + 8, len(request)) == request, "Staged request readback failed")
        trigger_attempted = True
        link.stage(4, struct.pack("<I", START))
        stopwatch = getattr(time, "monotonic", time.time)
        deadline = stopwatch() + 15
        while stopwatch() < deadline:
            status, trigger = struct.unpack("<iI", link.read(mailbox, 8))
            if status == DONE:
                require(trigger == 0 and link.read(mailbox + 8, len(request)) == b"\x00" * len(request),
                        "Provisioning completed but request was not cleared")
                return
            require(status in (READY, BUSY), "Provisioning stopped with target status %d" % status)
            time.sleep(0.05)
        raise RuntimeError("Provisioning result timed out; preserve the board state and review readback")
    finally:
        if not trigger_attempted:
            link.stage(8, b"\x00" * len(request))


def apply(args, connect=JLink):
    # Input checks precede any debugger access.
    before = read_file(args.backup, SIZE)
    check_backup(before)
    image, mailbox = manifest_inputs(args.build)
    options = ((0x0100A100, read_file(args.ofs0, 4)), (0x0100A200, read_file(args.ofs1_sec, 4)))
    request = request_bytes(args.device, args.key_version, args.initial_boot, read_file(args.key_file, 32))
    with connect(args.dll, mailbox) as link:
        verify_target(link, image, options)
        require(link.read(BASE, SIZE) == before, "Current Data Flash differs from the approved backup")
        send_request(link, mailbox, request)
    with connect(args.dll, mailbox) as link:
        verify_target(link, image, options)
        verify_result(before, link.read(BASE, SIZE), request)
    print("PASS: device %d, key version %d, initial boot %d. Both A records verified; "
          "all other Data Flash bytes and both option words match preflight."
          % (args.device, args.key_version, args.initial_boot))


def backup_flash(args, connect=JLink):
    require(not os.path.lexists(args.output), "Use a new backup directory inside the protected parent")
    with connect(args.dll, None) as link:
        records = (
            ("data-flash.bin", link.read(BASE, SIZE)),
            ("ofs0.bin", link.read(0x0100A100, 4)),
            ("ofs1-sec.bin", link.read(0x0100A200, 4)),
        )
    os.mkdir(args.output)
    for name, data in records:
        with open(os.path.join(args.output, name), "wb") as stream:
            stream.write(data)
    print("PASS: saved a read-only 4 KiB Data Flash snapshot and both option words.")


def integer(text):
    return int(text, 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode")
    check = sub.add_parser("check-backup", help="offline check of a 4 KiB backup")
    check.add_argument("backup")
    backup = sub.add_parser("backup", help="passively save Data Flash and the option words")
    backup.add_argument("--dll", required=True)
    backup.add_argument("--output", required=True)
    write = sub.add_parser("apply", help="stage one request in the verified Secure provisioning image")
    for name in ("backup", "build", "ofs0", "ofs1-sec", "key-file", "dll"):
        write.add_argument("--" + name, required=True)
    write.add_argument("--device", type=integer, required=True)
    write.add_argument("--key-version", type=integer, default=1)
    write.add_argument("--initial-boot", type=integer, default=1)
    args = parser.parse_args()
    try:
        if args.mode == "check-backup":
            check_backup(read_file(args.backup, SIZE))
            print("PASS: the saved image contains four erased-byte signer slots; physical blank check is still required.")
        elif args.mode == "backup":
            backup_flash(args)
        elif args.mode == "apply":
            apply(args)
        else:
            parser.error("select check-backup, backup or apply")
    except (IOError, OSError, RuntimeError, ValueError, KeyError) as error:
        print("STOP: %s" % error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
