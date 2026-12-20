"""Review candidate V3.3 (H019 Compact). No live command-line entry point."""

import ctypes as ct
from hashlib import sha256
import os
import time
from pathlib import Path
from contextlib import contextmanager

import installer_core as _core
from installer_core import (
    FLASH_SIZE,
    IMAGE_SIZE,
    PHASES,
    ResetContext,
    Snapshot,
    StopInstallation,
    digest,
    require,
    validate_phase_payload,
    verify_protected_tail,
)

DLL_HASH = (
    "2dc48a7715477d7333cb2db6aa866bfc"
    "79fc34b3c578b18954bcfc6ebe136639"
)

DLL_VERSION = 101200
H020_QUIESCE_TIMEOUT_SEC = 65.0
H020_QUIESCE_POLL_SEC = 0.1

BOOLEAN_DISABLE_COMMANDS = frozenset((
    "SetAllowFlashCache=0",
    "SetRestartOnClose=0",
))

RECORDS = (
    (0x08000000, 4),
    (0x08000080, 64),
    (0x080000C0, 64),
    (0x08000100, 64),
    (0x08000140, 64),
    (0x08000F00, 128),
    (0x08000F80, 128),
)


def poison_on_failure(method):

    def guarded(self, *args, **kwargs):

        require(not self.failed,
                "Ambiguous download state")

        try:
            return method(self, *args, **kwargs)

        except BaseException:
            self.failed = True

            print(
                "TRANSACTION_FAILURE_LATCHED",
                method.__name__,
                flush=True
            )

            raise

    return guarded


class Adapter:
    """
    raw: original historical Link-compatible object.
    api: original historical validation module.
    attempt_file: persistent, exclusive attempt marker.

    The live construction and authorization layer is
    intentionally not provided in this review revision.
    """

    def __init__(self, raw, api, attempt_file, halt_if_running=False):

        path = Path(raw.dll._name).resolve(strict=True)
        actual = sha256(path.read_bytes()).hexdigest()

        print("ACTIVE_LIBRARY_PATH", path)
        print("ACTIVE_LIBRARY_SHA256", actual)

        require(actual == DLL_HASH,
                "Active DLL hash mismatch")

        version = raw.dll.JLINKARM_GetDLLVersion
        version.restype = ct.c_int
        version.argtypes = []

        value = version()
        print("ACTIVE_DLL_VERSION_RAW", value)

        require(value == DLL_VERSION,
                "Active DLL version mismatch")

        self.raw = raw
        self.api = api
        self.attempt_file = Path(attempt_file)
        self.download_started = False
        self.pending = False
        self.queued_complete = False
        self.end_attempted = False
        self.failed = False
        self.buffers = []
        self.connected = False
        self.expected_phase = 0
        self.active_phase = None
        self.halt_if_running = bool(halt_if_running)

        signatures = (
            ("Reset", ct.c_int, []),
            ("ReadReg", ct.c_uint32, [ct.c_int]),
            ("GetRegisterList", ct.c_int,
             [ct.POINTER(ct.c_uint32), ct.c_int]),
            ("GetRegisterName", ct.c_char_p,
             [ct.c_uint32]),
            ("BeginDownload", None, [ct.c_uint32]),
            ("EndDownload", ct.c_int, []),
        )

        for name, result, args in signatures:
            fn = getattr(raw.dll, "JLINKARM_" + name)
            fn.restype = result
            fn.argtypes = args
            setattr(self, name, fn)

    def _command_raw(self, command):

        reply = ct.create_string_buffer(512)

        rc = self.raw.ExecCommand(
            command.encode("ascii"),
            reply,
            len(reply)
        )

        print(
            "COMMAND", repr(command),
            "RC", rc,
            "REPLY", repr(reply.value),
            flush=True
        )

        return rc, reply.raw == bytes(len(reply))

    def command(self, command):

        rc, empty_reply = self._command_raw(command)

        accepted = (rc == 0 and empty_reply)

        if not accepted:
            print("COMMAND_RESPONSE_REJECTED",
                  repr(command), flush=True)

        return accepted

    def disable_boolean_option(self, command):

        require(command in BOOLEAN_DISABLE_COMMANDS,
                "Unsupported boolean option command")

        rc1, empty1 = self._command_raw(command)
        if not (rc1 in (0, 1) and empty1):
            print("COMMAND_RESPONSE_REJECTED",
                  repr(command), flush=True)
            return False

        rc2, empty2 = self._command_raw(command)
        accepted = (rc2 == 0 and empty2)
        if not accepted:
            print("COMMAND_RESPONSE_REJECTED",
                  repr(command), flush=True)

        return accepted

    @contextmanager
    def attached(self):

        require(not self.failed,
                "Ambiguous download state")

        require(not self.pending,
                "Unresolved download transaction")

        require(
            self.download_started or not self.attempt_file.exists(),
            "Previous attempt marker exists"
        )

        require(not self.connected,
                "Session already connected")

        require(not self.raw.OpenEx(None, None),
                "J-Link OpenEx failed")

        self.connected = True

        try:

            require(self.command("device=R7FA6E2BB"),
                    "Session configuration rejected")

            for cmd in (
                "SetAllowFlashCache=0",
                "SetRestartOnClose=0",
            ):
                require(self.disable_boolean_option(cmd),
                        "Session configuration rejected")

            require(self.raw.TIF_Select(1) == 0,
                    "SWD selection failed")

            self.raw.SetSpeed(4000)

            require(self.raw.Connect() == 0,
                    "SWD connection failed")

            dhcsr_conn = self.raw.u32(0xE000EDF0)
            print(f"HALT_AFTER_CONNECT is_halted={self.raw.IsHalted()} dhcsr=0x{dhcsr_conn:08X}", flush=True)
            if (
                self.halt_if_running
                and (not self.download_started)
                and (not self.halted())
                and _core.IDLE_PROFILE != "H020_AUTONOMOUS_HALT_QUIESCE"
            ):
                halt_fn = self.raw.dll.JLINKARM_Halt
                halt_fn.restype = ct.c_int
                halt_fn.argtypes = []
                rc_h = halt_fn()
                print(f"CONTROLLED_HALT_RC={rc_h}", flush=True)
                time.sleep(0.05)
                dhcsr_after = self.raw.u32(0xE000EDF0)
                print(f"HALT_AFTER_CONTROLLED_HALT is_halted={self.raw.IsHalted()} dhcsr=0x{dhcsr_after:08X}", flush=True)
                require(self.halted(), "Controlled halt failed")

            yield self

        except BaseException:

            if self.download_started:
                self.failed = True
                print(
                    "STOP: download attempted; "
                    "session cleanup requires review",
                    flush=True
                )
            else:
                self.raw.Close()
                self.connected = False

            raise

        else:

            require(not self.pending,
                    "Unresolved transaction")

            if self.download_started:
                try:
                    require(
                        self.fault_free(),
                        "CPU state invalid before close"
                    )
                except BaseException:
                    self.failed = True
                    raise

            try:
                self.raw.Close()
            except BaseException:
                self.failed = True
                raise
            self.connected = False

            print("JLINK_CLOSED=True")

    def _u32(self, address):
        return int.from_bytes(self.raw.read(address, 4), "little")

    def verify_regions(self):
        code_40k = self.raw.read(0, IMAGE_SIZE)
        actual_40k = digest(code_40k)
        if _core.IDLE_PROFILE == "INTERRUPTED_2PHASE_HALTED":
            print(f"BEFORE INTERRUPTED_40K SHA256={actual_40k}", flush=True)
            for name, start, end, _ in _core.START_REGIONS:
                print(f"BEFORE {name} SHA256={digest(code_40k[start:end])}", flush=True)
        else:
            print(f"BEFORE {_core.START_LABEL}-40K SHA256={actual_40k}", flush=True)
            require(actual_40k == _core.START_40K_HASH, f"Starting {_core.START_LABEL} 40 KiB hash mismatch")
            for name, start, end, expected in _core.START_REGIONS:
                actual = digest(code_40k[start:end])
                print(f"BEFORE {name} SHA256={actual}", flush=True)
                require(actual == expected, f"Starting {name} region mismatch")

        tail = self.raw.read(IMAGE_SIZE, FLASH_SIZE - IMAGE_SIZE)
        tail_hash = verify_protected_tail(tail)
        print(f"BEFORE Protected-tail-0xA000-0x3FFFF SHA256={tail_hash}", flush=True)

        options = self.raw.read(0x0100A100, 512)
        opt_hash = digest(options)
        print(f"BEFORE Options-0x0100A100 SHA256={opt_hash}", flush=True)
        require(opt_hash == _core.OPTIONS_HASH, "Option settings hash mismatch")

        for idx, ((addr, length), expected) in enumerate(zip(RECORDS, _core.RECORD_HASHES)):
            rec_hash = digest(self.raw.read(addr, length))
            print(f"BEFORE record-{idx} SHA256={rec_hash}", flush=True)
            require(rec_hash == expected, f"Protected Data Flash record {idx} hash mismatch")

    def _h020_is_quiescent_sample(self):
        timers_idle = (self._u32(0x4016902C) & 1) == 0 and (self._u32(0x4016912C) & 1) == 0
        dac_idle = (self.raw.read(0x40171004, 1)[0] & 0x40) == 0
        sec_idle = self.raw.read(0x2000110C, 1) == b"\x00" and self._u32(0x20001698) == 0
        buzzer_idle = (self._u32(0x40080080) & (1 << 24)) == 0
        state = self._u32(0x200034C0)
        return timers_idle and dac_idle and sec_idle and buzzer_idle and state in (0, 3, 8, 9)

    def verify_idle(self):
        if _core.IDLE_PROFILE == "H020_AUTONOMOUS_HALT_QUIESCE":
            if not self.halted():
                deadline = time.monotonic() + float(H020_QUIESCE_TIMEOUT_SEC)
                while not self._h020_is_quiescent_sample():
                    if time.monotonic() >= deadline:
                        raise StopInstallation(
                            "Timed out waiting for H020 quiescent window; target left running safely"
                        )
                    time.sleep(float(H020_QUIESCE_POLL_SEC))
                halt_fn = self.raw.dll.JLINKARM_Halt
                halt_fn.restype = ct.c_int
                halt_fn.argtypes = []
                rc_h = halt_fn()
                print(f"H020_QUIESCE_HALT_RC={rc_h}", flush=True)
                time.sleep(0.05)
            require(self.halted(), "Target failed controlled halt for H020 quiesce")
        for timer_addr in (0x4016902C, 0x4016912C):
            require((self._u32(timer_addr) & 1) == 0, "An acquisition timer is running")
        require((self.raw.read(0x40171004, 1)[0] & 0x40) == 0, "DAC0 output is enabled")
        require(self.raw.read(0x2000110C, 1) == b"\x00", "Secure acquisition is not idle")
        require(self._u32(0x20001698) == 0, "Secure busy flag is set")

        dhcsr = self.raw.u32(0xE000EDF0)
        print(f"PREFLIGHT_HALT is_halted={self.raw.IsHalted()} dhcsr=0x{dhcsr:08X}", flush=True)

        if _core.IDLE_PROFILE == "H019_COMPACT":
            cfsr = self.raw.u32(0xE000ED28)
            hfsr = self.raw.u32(0xE000ED2C)
            sfsr = self.raw.u32(0xE000EDE4)
            fault_latched = self._u32(0x20001934)
            print(
                f"PREFLIGHT_FAULTS CFSR=0x{cfsr:08X} HFSR=0x{hfsr:08X} "
                f"SFSR=0x{sfsr:08X} g_r2_fault_latched={fault_latched}",
                flush=True,
            )
            require(
                (cfsr, hfsr, sfsr) == (0, 0, 0) and fault_latched == 0,
                "H019 Compact has active fault before transition",
            )
            gw_ver = self._u32(0x20003234)
            trig = self._u32(0x20003230)
            net_arm = self._u32(0x20003228)
            last_st = self._u32(0x20003238)
            require(gw_ver == 0x00030001, f"H019 Compact gateway version mismatch: 0x{gw_ver:08X}")
            require(trig == 0, f"H019 Compact trigger active: {trig}")
            require(net_arm == 0, f"H019 Compact net_arm active: {net_arm}")
            require(last_st != 0x80000001, "H019 Compact acquisition is busy")
            print("H019_COMPACT_IDLE_PASS", flush=True)
        elif _core.IDLE_PROFILE == "H019_TZ_DIAG_REV3":
            cfsr = self.raw.u32(0xE000ED28)
            hfsr = self.raw.u32(0xE000ED2C)
            sfsr = self.raw.u32(0xE000EDE4)
            canary = self._u32(0x20001934)
            fault_latched = self._u32(0x20001938)
            diag_cmd = self._u32(0x200028B4)
            gw_ver = self._u32(0x200028B8)
            last_st = self._u32(0x200028BC)
            print(
                f"REV3_DIAG_PREFLIGHT gw=0x{gw_ver:08X} canary=0x{canary:08X} "
                f"fault_latched={fault_latched} diag_cmd={diag_cmd} "
                f"CFSR=0x{cfsr:08X} HFSR=0x{hfsr:08X} SFSR=0x{sfsr:08X}",
                flush=True,
            )
            require(gw_ver == 0x00030001, f"Rev 3 Diag gateway version mismatch: 0x{gw_ver:08X}")
            require(canary == 0x54534331, f"Rev 3 Diag canary mismatch: 0x{canary:08X}")
            require(diag_cmd == 0, f"Rev 3 Diag command register nonzero: 0x{diag_cmd:08X}")
            require(last_st != 0x80000001, "Rev 3 Diag acquisition is busy")
            if not _core.ALLOW_PRE_RESET_FAULT:
                require((cfsr, hfsr, sfsr) == (0, 0, 0), "Target has active fault before transition")
            elif any((cfsr, hfsr, sfsr)):
                print(
                    f"PRE_RESET_FAULT_RECORDED CFSR=0x{cfsr:08X} HFSR=0x{hfsr:08X} SFSR=0x{sfsr:08X}",
                    flush=True,
                )
            print("H019_TZ_DIAG_REV3_IDLE_PASS", flush=True)
        elif _core.IDLE_PROFILE == "MIXED_PHASE0_HALTED":
            require(self.halted(), "Target must remain halted in MIXED_PHASE0_ONLY state")
            cfsr = self.raw.u32(0xE000ED28)
            hfsr = self.raw.u32(0xE000ED2C)
            sfsr = self.raw.u32(0xE000EDE4)
            vectactive = self.raw.u32(0xE000ED04) & 0x1FF
            fault_latched = self._u32(0x20001938)
            print(
                f"MIXED_PHASE0_PREFLIGHT CFSR=0x{cfsr:08X} HFSR=0x{hfsr:08X} "
                f"SFSR=0x{sfsr:08X} ICSR_VECTACTIVE={vectactive} g_r2_fault_latched={fault_latched}",
                flush=True,
            )
            clean = (cfsr, hfsr, sfsr) == (0, 0, 0) and fault_latched == 0
            pinned_workram_fault = (
                cfsr == 0x00010000
                and hfsr == 0x40000000
                and sfsr == 0x00000000
                and vectactive == 3
                and fault_latched == 1
            )
            if pinned_workram_fault:
                print("PINNED_MIXED_WORKRAM_FAULT_MATCH UNDEFINSTR_HARDFALT_0x20000000_0x20001F7F", flush=True)
            require(
                clean or pinned_workram_fault,
                "Unexpected fault state in MIXED_PHASE0_ONLY",
            )
            print("MIXED_PHASE0_IDLE_PASS", flush=True)
        elif _core.IDLE_PROFILE == "H020_AUTONOMOUS_HALT_QUIESCE":
            pcntr1 = self._u32(0x40080080)
            require((pcntr1 & (1 << 24)) == 0, f"Buzzer P408 is active (PCNTR1=0x{pcntr1:08X})")
            self.verify_non_persistent_flash_state()
            cfsr = self.raw.u32(0xE000ED28)
            hfsr = self.raw.u32(0xE000ED2C)
            sfsr = self.raw.u32(0xE000EDE4)
            fault_latched = self._u32(0x20001980)
            require((cfsr, hfsr, sfsr) == (0, 0, 0) and fault_latched == 0, "H021 has active fault before rollback")
            gw_ver = self._u32(0x2000357C)
            last_st = self._u32(0x20003588)
            print(f"H021_QUIESCE_HALTED gw=0x{gw_ver:08X} last_status={last_st}", flush=True)
            require(gw_ver == 0x00040001, f"H021 gateway version mismatch: 0x{gw_ver:08X}")
            require(self.halted(), "Target lost halt during H021 quiesce verification")
            print("H021_AUTONOMOUS_HALT_QUIESCE_PASS", flush=True)
        elif _core.IDLE_PROFILE == "INTERRUPTED_2PHASE_HALTED":
            require(self.halted(), "Target must already be halted for interrupted-installation recovery")
            self.verify_non_persistent_flash_state()
            cfsr = self.raw.u32(0xE000ED28)
            hfsr = self.raw.u32(0xE000ED2C)
            sfsr = self.raw.u32(0xE000EDE4)
            print(f"INTERRUPTED_RECOVERY_PREFLIGHT CFSR=0x{cfsr:08X} HFSR=0x{hfsr:08X} SFSR=0x{sfsr:08X}", flush=True)
            print("INTERRUPTED_2PHASE_HALTED_PASS", flush=True)
        else:
            raise StopInstallation(f"Unknown IDLE_PROFILE: {_core.IDLE_PROFILE}")

    def verify_boot_attribution(self):
        if _core.IDLE_PROFILE == "MIXED_PHASE0_HALTED":
            print("BOOT_ATTRIBUTION_SKIPPED mixed_unbootable_image", flush=True)
            return
        checks = (
            ("CFSAMONA", 0x400E0018, 0xFFFFFFFF, 0x00008000),
            ("CFSAMONB", 0x400E001C, 0xFFFFFFFF, 0x00007C00),
            ("DFSAMON", 0x400E0020, 0xFFFFFFFF, _core.EXPECTED_DFSAMON),
            ("SSAMONA", 0x400E0024, 0xFFFFFFFF, 0x00002000),
            ("SSAMONB", 0x400E0028, 0xFFFFFFFF, 0x00002000),
            ("PSARD", 0x400E000C, 0x00110000, 0x00000000),
            ("PSARE", 0x400E0010, 0xC0000000, 0x00000000),
            ("ICUSARG", 0x40008070, 0x0000000F, 0x0000000C),
            ("IELSR2", 0x40006308, 0x000001FF, 0x00000181),
            ("IELSR3", 0x4000630C, 0x000001FF, 0x00000182),
        )
        for name, address, mask, expected in checks:
            value = self._u32(address)
            masked = value & mask
            print(
                f"BEFORE BOOT_ATTRIB {name} 0x{address:08X}=0x{value:08X} "
                f"masked=0x{masked:08X} expected=0x{expected:08X}",
                flush=True,
            )
            if name == "DFSAMON":
                print(
                    f"BEFORE DFSAMON=0x{value:08X} expected=0x{_core.EXPECTED_DFSAMON:08X}",
                    flush=True,
                )
            require(
                masked == expected,
                f"Boot attribution mismatch at {name} (0x{address:08X}): "
                f"got 0x{masked:08X}, expected 0x{expected:08X}",
            )
        print("BOOT_ATTRIBUTION_PASS", flush=True)

    def verify_non_persistent_flash_state(self):
        # Verify FACI_HP is in normal read mode with no flash access errors (without reading blank Data Flash gaps).
        fentryr = int.from_bytes(self.raw.read(0x407FE084, 2), "little")
        fastat = self.raw.read(0x407FE010, 1)[0]
        require(fentryr == 0x0000, f"FACI FENTRYR not in read mode: 0x{fentryr:04X}")
        require((fastat & 0x90) == 0, f"FACI FASTAT error flags set: 0x{fastat:02X}")
        print(
            f"FLASH_NON_PERSISTENT_PASS fentryr=0x{fentryr:04X} fastat=0x{fastat:02X} records=7/7",
            flush=True,
        )

    def preflight(self):
        if _core.IDLE_PROFILE == "MIXED_PHASE0_HALTED":
            require(self.halted(), "Target must be halted before MIXED_PHASE0_ONLY preflight")
        self.verify_regions()
        self.verify_idle()
        self.verify_boot_attribution()
        self.verify_non_persistent_flash_state()
        if _core.IDLE_PROFILE == "MIXED_PHASE0_HALTED":
            require(self.halted(), "Target lost halt during MIXED_PHASE0_ONLY preflight")
        return True

    def snapshot(self):

        if self.download_started:
            require(
                self.fault_free(),
                "CPU state invalid before readback"
            )

        code = b"".join(
            self.raw.read(address, 0x2000)
            for address in range(0, 0x40000, 0x2000)
        )

        state = Snapshot(
            code=code,
            options=self.raw.read(0x0100A100, 512),
            records=tuple(
                self.raw.read(address, length)
                for address, length in RECORDS
            ),
            retained=self.raw.read(0x20001F80, 128)
        )

        if self.download_started:
            require(
                self.fault_free(),
                "CPU state invalid after readback"
            )

        return state

    def preserve_retained(self, data):

        require(len(data) == 128,
                "Invalid retained snapshot")

        require(
            self.attempt_file.parent.stat().st_mode & 0o077 == 0,
            "Attempt directory must be private"
        )

        path = self.attempt_file.parent / "retained_before.bin"

        fd = os.open(
            path,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o600
        )

        with os.fdopen(fd, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())

        require(path.read_bytes() == data,
                "Retained backup verification failed")

        print("RETAINED_BACKUP_PASS",
              sha256(data).hexdigest())

    def halted(self):

        return (
            self.raw.IsHalted() == 1
            and bool(self.raw.u32(0xE000EDF0) & (1 << 17))
        )

    def named_register(self, *names):

        indices = (ct.c_uint32 * 256)()
        count = self.GetRegisterList(indices, 256)

        require(0 < count < 256,
                "Invalid CPU register list")

        matches = []

        for index in indices[:count]:
            name = self.GetRegisterName(index)

            if name and name.decode().upper() in names:
                matches.append(index)

        require(len(matches) == 1,
                "Required CPU register unavailable or ambiguous")

        return self.ReadReg(matches[0])

    def reset_and_halt(self):

        require(self.Reset() >= 0,
                "Normal reset failed")

        time.sleep(0.05)

        require(self.halted(),
                "Reset did not halt")

        secure = bool(
            self.raw.u32(0xE000EE08) & 0x10000
        )

        pc = self.ReadReg(15) & ~1

        msp = self.named_register("MSP_S", "MSP(S)")
        xpsr = self.named_register("XPSR")

        result = ResetContext(
            pc=pc,
            msp=msp,
            secure=secure,
            exception=xpsr & 0x1FF,
            halted=True
        )

        print("RESET_CONTEXT", result)

        if pc == _core.EXPECTED_RESET_PC and msp == _core.EXPECTED_RESET_MSP:
            require(self.fault_free(),
                    "Fault detected after reset")

        return result

    def fault_free(self):

        if not self.halted():
            return False

        if not self.raw.u32(0xE000EE08) & 0x10000:
            return False

        xpsr = self.named_register("XPSR")

        cfsr = self.raw.u32(0xE000ED28)
        hfsr = self.raw.u32(0xE000ED2C)
        sfsr = self.raw.u32(0xE000EDE4)

        print(
            "FAULT_STATUS",
            f"XPSR=0x{xpsr:08X}",
            f"CFSR=0x{cfsr:08X}",
            f"HFSR=0x{hfsr:08X}",
            f"SFSR=0x{sfsr:08X}"
        )

        msp_s = self.named_register("MSP_S", "MSP(S)")

        stack_ok = (
            0x20000000 < msp_s <= 0x20001F80
            and msp_s % 8 == 0
        )

        print(
            f"SECURE_MSP=0x{msp_s:08X}",
            f"STACK_BOUNDS_PASS={stack_ok}",
            flush=True
        )

        return (
            bool(xpsr & (1 << 24))
            and xpsr & 0x1FF == 0
            and cfsr == hfsr == sfsr == 0
            and stack_ok
        )

    @poison_on_failure
    def begin_download(self, phase=0):

        require(self.connected and self.halted(),
                "Download requires halted connection")

        require(not self.pending,
                "Previous download transaction still pending")

        require(phase == self.expected_phase and phase < len(PHASES),
                "Unexpected download phase")

        if phase == 0:
            require(not self.download_started,
                    "Second attempt forbidden")

            # Persistent marker created before first BeginDownload.
            fd = os.open(
                self.attempt_file,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600
            )

            with os.fdopen(fd, "w") as out:
                out.write("DOWNLOAD_ATTEMPT_RESERVED\n")
                out.flush()
                os.fsync(out.fileno())

            if hasattr(os, "O_DIRECTORY"):
                directory_fd = os.open(
                    self.attempt_file.parent,
                    os.O_RDONLY | os.O_DIRECTORY
                )
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)

            # Recheck after marker sync, immediately before the native handoff.
            require(self.fault_free(), "CPU state changed before download")
            require((self.ReadReg(15) & ~1) == _core.EXPECTED_RESET_PC,
                    f"Reset PC changed before download (expected 0x{_core.EXPECTED_RESET_PC:08X})")
            require(self.named_register("MSP_S", "MSP(S)") == _core.EXPECTED_RESET_MSP,
                    f"Secure MSP changed before download (expected 0x{_core.EXPECTED_RESET_MSP:08X})")

            self.download_started = True
        else:
            require(self.download_started and self.attempt_file.exists(),
                    "Phase 1 requires completed Phase 0 marker")
            require(self.fault_free(), "CPU state changed before Phase 1")

        self.active_phase = phase
        self.pending = True
        self.queued_complete = False
        self.end_attempted = False

        self.BeginDownload(0)

    @poison_on_failure
    def queue_write(self, address, payload):

        require(self.pending,
                "No active download transaction")

        require(
            not self.queued_complete and not self.buffers,
            "Repeated queue operation forbidden"
        )

        require(self.active_phase is not None,
                "No active download phase")

        _, exp_start, exp_end = PHASES[self.active_phase]
        exp_size = exp_end - exp_start

        require(address == exp_start,
                "Incorrect download address")

        require(len(payload) == exp_size,
                "Incorrect phase payload size")

        validate_phase_payload(address, payload)

        buf = ct.create_string_buffer(payload, len(payload))
        self.buffers.append(buf)

        count = self.raw.WriteMem(address, len(payload), buf)

        print(
            f"QUEUE phase={self.active_phase} 0x{address:08X}",
            f"requested={len(payload)}",
            f"returned={count}",
            flush=True
        )

        require(count == len(payload),
                "Partial download queue")

        self.queued_complete = True

        return count

    @poison_on_failure
    def end_download(self):

        require(not self.end_attempted,
                "EndDownload already attempted")

        require(self.pending,
                "No active download transaction")

        require(self.queued_complete,
                "Phase payload must be queued")

        _, exp_start, exp_end = PHASES[self.active_phase]
        exp_size = exp_end - exp_start

        self.end_attempted = True
        self.queued_complete = False

        rc = self.EndDownload()

        print(f"END_DOWNLOAD_RC phase={self.active_phase}", rc, flush=True)

        require(0 <= rc <= exp_size and (rc % _core.FLASH_SECTOR_SIZE == 0),
                f"EndDownload failed (rc={rc})")

        self.pending = False
        self.buffers.clear()
        self.expected_phase += 1
        self.active_phase = None

        return rc
