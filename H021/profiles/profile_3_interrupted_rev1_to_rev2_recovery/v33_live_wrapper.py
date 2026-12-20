"""Transition Profile (Rev 3 TrustZone Diagnostic -> H019 Compact) live execution wrapper.

Provides:
  - --mode dry-run          : verifies DLL, H019_COMPACT payload, H019_TZ_DIAG_REV3 + tail baseline, and attempt dir.
  - --mode inspect-recovery : read-only halted snapshot + strict region classification in a separate
                              0700 --output-dir (never deletes or blocks on failed launch.lock/attempt.lock).
  - --mode install          : guarded split two-domain transition requiring --confirm-flash H020-STANDALONE-TO-H019-COMPACT,
                              persistent launch.lock reservation, --historical-sha256 pinning, and
                              subprocess isolation bounded by a hard-kill watchdog timeout.
"""

import argparse
import contextlib
import ctypes as ct
import importlib.util
import io
import json
import os
import subprocess
import sys
import time
from hashlib import sha256
from pathlib import Path

import installer_core as c
import jlink_adapter as j
import v33_fixtures as fx

DEFAULT_DLL_PATH = "/opt/SEGGER/JLink_V1012/libjlinkarm.so"
CONFIRM_TOKEN = "H021-INTERRUPTED-REV1-TO-REV2-RECOVERY"
PARENT_GUARD_ENV = "V33_WATCHDOG_PARENT"
EXIT_WATCHDOG_TIMEOUT = 124
REQUIRED_API_FUNCTIONS = (
    "package_manifest",
    "verify_regions",
    "verify_idle",
    "verify_boot_attribution",
    "blank_report",
)


def _digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def verify_dll_before_load(dll_path: Path, dll_loader=ct.CDLL) -> str:
    """Verify exact SHA-256 of libjlinkarm.so before loading, then verify DLL version."""
    resolved = Path(dll_path).resolve(strict=True)
    actual_hash = _digest(resolved.read_bytes())
    c.require(actual_hash == j.DLL_HASH, f"DLL hash mismatch before load: {actual_hash}")
    dll = dll_loader(str(resolved))
    ver_fn = dll.JLINKARM_GetDLLVersion
    ver_fn.restype = ct.c_int
    ver_fn.argtypes = []
    ver = ver_fn()
    c.require(ver == j.DLL_VERSION, f"DLL version mismatch: {ver}")
    return actual_hash


def verify_private_dir(directory: Path, label: str = "Directory") -> None:
    """Enforce directory exists and has 0700 permissions (no group/other bits)."""
    c.require(directory.is_dir(), f"{label} does not exist: {directory}")
    mode = directory.stat().st_mode
    c.require((mode & 0o077) == 0, f"{label} must be 0700 (got {oct(mode & 0o777)})")


def verify_no_overwrite(evidence_dir: Path, required_files: tuple[str, ...]) -> None:
    """Refuse to overwrite any existing evidence log, report, or SHA256SUMS."""
    for name in (*required_files, "SHA256SUMS"):
        target = evidence_dir / name
        c.require(not target.exists(), f"Refusing to overwrite existing evidence: {target}")


def reserve_launch_marker(attempt_dir: Path) -> Path:
    """Create and fsync persistent launch.lock before spawning install worker."""
    launch_lock = attempt_dir / "launch.lock"
    attempt_lock = attempt_dir / "attempt.lock"
    c.require(not launch_lock.exists(), f"Previous launch reservation exists: {launch_lock}")
    c.require(not attempt_lock.exists(), f"Previous attempt marker exists: {attempt_lock}")

    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    fd = os.open(launch_lock, flags, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        out.write("INSTALL_LAUNCH_RESERVED\n")
        out.flush()
        os.fsync(out.fileno())

    if hasattr(os, "O_DIRECTORY"):
        dir_fd = os.open(attempt_dir, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)

    return launch_lock


def load_baseline_from_dirs(
    baseline_dir: Path,
    records_dir: Path,
    start_image: bytes | None = None,
) -> c.Snapshot:
    """Load starting 40 KiB + protected tail + options + 7 historical Data Flash records."""
    raw_code = (
        (baseline_dir / "secure_before.bin").read_bytes()
        + (baseline_dir / "nonsecure_before.bin").read_bytes()
    )
    c.require(len(raw_code) == c.FLASH_SIZE, "Incorrect baseline code size")
    if _digest(raw_code[:c.IMAGE_SIZE]) == c.START_40K_HASH:
        code = raw_code
    elif _digest(raw_code) == c.ORIGINAL_HASH:
        if start_image is None:
            start_image = fx.load_start_image()
        c.require(
            start_image is not None,
            f"Baseline dir contains H017 original 40 KiB; supply --start-elf-zip / --start-elf-dir for {c.START_LABEL}",
        )
        c.require(
            _digest(start_image) == c.START_40K_HASH,
            f"Supplied starting image does not match {c.START_LABEL} 40 KiB hash",
        )
        code = start_image + raw_code[c.IMAGE_SIZE:]
    else:
        raise c.StopInstallation(
            f"Baseline code does not match {c.START_LABEL} 40 KiB or pinned H017 baseline"
        )
    options = (baseline_dir / "options_before.bin").read_bytes()
    rec_files = sorted(records_dir.glob("*.bin"))
    c.require(len(rec_files) == 7, f"Expected 7 record .bin files, found {len(rec_files)}")
    records = tuple(p.read_bytes() for p in rec_files)
    baseline = c.Snapshot(code=code, options=options, records=records, retained=bytes(128))
    c.validate_baseline(baseline)
    return baseline


def _is_sha256_hex(value: str) -> bool:
    v = (value or "").strip().lower()
    return len(v) == 64 and all(ch in "0123456789abcdef" for ch in v)


def load_historical_provider(
    module_path: Path,
    expected_sha256: str,
    receiver_sha256: str = "",
):
    """Verify SHA-256 of Rohan's historical provider and sibling receiver.py before importing."""
    resolved = Path(module_path).resolve(strict=True)
    expected = (expected_sha256 or "").strip().lower()
    c.require(
        _is_sha256_hex(expected),
        "Valid 64-hex --historical-sha256 is required before importing provider",
    )
    actual = _digest(resolved.read_bytes())
    c.require(actual == expected, f"Historical provider SHA-256 mismatch: {actual} != {expected}")

    sibling_receiver = resolved.parent / "receiver.py"
    if sibling_receiver.is_file():
        exp_rx = (receiver_sha256 or "").strip().lower()
        c.require(
            _is_sha256_hex(exp_rx),
            "Valid 64-hex --receiver-sha256 is required when sibling receiver.py is present",
        )
        act_rx = _digest(sibling_receiver.read_bytes())
        c.require(act_rx == exp_rx, f"Sibling receiver.py SHA-256 mismatch: {act_rx} != {exp_rx}")

    spec = importlib.util.spec_from_file_location("h017_historical_provider", str(resolved))
    if spec is None or spec.loader is None:
        raise c.StopInstallation(f"Unable to load historical provider: {resolved}")
    mod = importlib.util.module_from_spec(spec)
    parent_str = str(resolved.parent)
    added_to_path = parent_str not in sys.path
    if added_to_path:
        sys.path.insert(0, parent_str)
    try:
        spec.loader.exec_module(mod)
    finally:
        if added_to_path and parent_str in sys.path:
            sys.path.remove(parent_str)
    return mod


def validate_historical_provider(mod):
    """Validate Link class and all 5 required API callables (supporting api = mod or mod.api)."""
    link_cls = getattr(mod, "Link", None)
    c.require(callable(link_cls), "Historical provider missing callable Link")
    api = getattr(mod, "api", mod)
    for fn_name in REQUIRED_API_FUNCTIONS:
        c.require(
            callable(getattr(api, fn_name, None)),
            f"Historical provider missing required callable: {fn_name}",
        )
    return link_cls, api


class ReadOnlyRawProxy:
    """Read-only proxy for inspect-recovery; blocks any flash write, erase, reset, or go."""

    def __init__(self, raw):
        self._raw = raw
        self.dll = _ReadOnlyDllProxy(raw.dll)

    def __getattr__(self, name):
        if name in ("WriteMem", "Reset", "Go"):
            raise c.StopInstallation(f"Read-only inspection forbids {name}")
        return getattr(self._raw, name)


class _ReadOnlyDllProxy:
    def __init__(self, dll):
        self._dll = dll

    def __getattr__(self, name):
        if name in ("JLINKARM_BeginDownload", "JLINKARM_EndDownload", "JLINKARM_Reset", "JLINKARM_Go"):
            def _blocked(*_args, **_kwargs):
                raise c.StopInstallation(f"Read-only inspection forbids {name}")
            return _blocked
        return getattr(self._dll, name)


def _log_halt_indicators(label: str, ro_raw) -> None:
    is_halted = ro_raw.IsHalted()
    dhcsr = ro_raw.u32(0xE000EDF0)
    s_halt = bool(dhcsr & (1 << 17))
    print(f"{label} is_halted={is_halted} dhcsr=0x{dhcsr:08X} s_halt={s_halt}", flush=True)


def verify_failed_attempt_evidence(failed_dir: Path, expected_retained_sha256: str) -> None:
    """Verify authentic failed Profile 1 (H020->H021) attempt evidence before allowing interrupted recovery."""
    c.require(failed_dir is not None and failed_dir.is_dir(), "Profile 3 requires an existing --failed-attempt-dir")
    c.require((failed_dir / "attempt.lock").is_file(), "Failed attempt dir missing attempt.lock")
    c.require((failed_dir / "launch.lock").is_file(), "Failed attempt dir missing launch.lock")

    ret_file = failed_dir / "retained_before.bin"
    c.require(ret_file.is_file(), "Failed attempt dir missing retained_before.bin")
    ret_bytes = ret_file.read_bytes()
    c.require(len(ret_bytes) == 128, "Failed attempt retained_before.bin must be 128 bytes")
    c.require(
        _digest(ret_bytes) == expected_retained_sha256,
        f"Failed attempt retained_before.bin SHA-256 mismatch: {_digest(ret_bytes)} != {expected_retained_sha256}",
    )

    sums_file = failed_dir / "SHA256SUMS"
    c.require(sums_file.is_file(), "Failed attempt dir missing SHA256SUMS")
    sum_entries: dict[str, str] = {}
    for line in sums_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        c.require(len(parts) == 2 and _is_sha256_hex(parts[0]), f"Invalid SHA256SUMS line in failed attempt: {line!r}")
        sum_entries[parts[1]] = parts[0]
    c.require("install.log" in sum_entries, "Failed attempt SHA256SUMS missing install.log")
    for rel_name, expected_h in sum_entries.items():
        fp = failed_dir / rel_name
        c.require(fp.is_file(), f"Failed attempt evidence file missing: {rel_name}")
        c.require(_digest(fp.read_bytes()) == expected_h, f"Failed attempt SHA256SUMS mismatch for {rel_name}")

    log_txt = (failed_dir / "install.log").read_text(encoding="utf-8")
    c.require("H021_REV2" in log_txt, "Failed attempt install.log does not record an H021 Rev 2 transition attempt")
    c.require(
        "INSTALL_H021_REV1_TO_REV2_2PHASE_READBACK_PASS_STARTUP_NOT_AUTHORIZED" not in log_txt,
        "Failed attempt install.log indicates installation already completed cleanly; use Profile 2 instead",
    )
    print(f"FAILED_ATTEMPT_EVIDENCE_VERIFIED dir={failed_dir}", flush=True)


def load_h021_reference_40k(start_elf_zip: Path | None, start_elf_dir: Path | None) -> bytes:
    """Load the 40 KiB H021 reference image from --start-elf-zip / --start-elf-dir and validate against H021_REGIONS."""
    c.require(start_elf_zip is not None or start_elf_dir is not None, "Profile 3 requires --start-elf-zip or --start-elf-dir (H021 reference)")
    if start_elf_zip is not None:
        zp = Path(start_elf_zip)
        c.require(zp.is_file(), f"H021 reference archive missing: {zp}")
        if zp.suffix.lower() == ".bin":
            raw = zp.read_bytes()
        else:
            import zipfile
            with zipfile.ZipFile(zp) as zf:
                c.require("H021_combined_48k.bin" in zf.namelist(), "H021 reference ZIP missing H021_combined_48k.bin")
                raw = zf.read("H021_combined_48k.bin")
    else:
        dp = Path(start_elf_dir)
        c.require((dp / "H021_combined_48k.bin").is_file(), f"H021 reference dir missing H021_combined_48k.bin: {dp}")
        raw = (dp / "H021_combined_48k.bin").read_bytes()
    if len(raw) == 0xC000:
        c.require(raw[0xA000:] == b"\xFF" * 0x2000, "H021_combined_48k.bin has non-FF bytes above 0xA000")
        raw = raw[:0xA000]
    c.validate_h021_reference(raw)
    return raw


def classify_flash_state(snap: c.Snapshot, target_image: bytes, baseline: c.Snapshot, h021_image: bytes | None = None) -> dict:
    """Strictly classify target flash, options, and protected records."""
    actual_ns = snap.code[0x8000:0xA000]
    try:
        c.verify_protected_tail(snap.code[0xA000:])
        tail_pinned_ok = True
    except c.StopInstallation:
        tail_pinned_ok = False
    tail_intact = (snap.code[0xA000:] == baseline.code[0xA000:]) and tail_pinned_ok
    options_intact = snap.options == baseline.options
    records_intact = snap.records == baseline.records

    all_protected_intact = tail_intact and options_intact and records_intact
    if not all_protected_intact:
        classification = "PROTECTED_OR_OPTION_MISMATCH"
    elif h021_image is not None:
        classification = c.classify_interrupted_code_40k(snap.code[:0xA000], target_image, h021_image)
    else:
        classification = "UNEXPECTED_IMAGE_STATE"

    return {
        "classification": classification,
        "secure_sha256": _digest(snap.code[:0x7C00]),
        "nsc_sha256": _digest(snap.code[0x7C00:0x8000]),
        "nonsecure_8k_sha256": _digest(actual_ns),
        "tail_0xa000_0x3ffff_intact": tail_intact,
        "options_intact": options_intact,
        "records_intact": records_intact,
        "retained_sha256": _digest(snap.retained),
    }


def _write_exclusive_text(path: Path, text: str) -> None:
    with open(path, "x", encoding="utf-8") as f:
        f.write(text)


def _write_evidence_sums(evidence_dir: Path) -> None:
    entries = []
    for p in sorted(evidence_dir.iterdir()):
        if p.is_file() and p.name != "SHA256SUMS":
            entries.append(f"{_digest(p.read_bytes())}  {p.name}\n")
    _write_exclusive_text(evidence_dir / "SHA256SUMS", "".join(entries))


class _Tee(io.TextIOBase):
    def __init__(self, buf: io.StringIO, orig):
        self.buf = buf
        self.orig = orig

    def write(self, s):
        self.buf.write(s)
        self.orig.write(s)
        return len(s)

    def flush(self):
        self.buf.flush()
        self.orig.flush()


def run_subprocess_with_watchdog(
    cmd: list[str],
    timeout_sec: float,
    env: dict[str, str] | None = None,
) -> tuple[int, str]:
    """Run live worker in an isolated subprocess; kill on timeout or parent interruption."""
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=env,
    )
    try:
        out, _ = proc.communicate(timeout=timeout_sec)
        return proc.returncode, out
    except subprocess.TimeoutExpired as exc:
        proc.kill()
        rem, _ = proc.communicate()
        partial = exc.output or ""
        if isinstance(partial, bytes):
            partial = partial.decode("utf-8", "replace")
        rem_text = rem or ""
        if rem_text and partial and rem_text.startswith(partial):
            out = rem_text
        else:
            out = partial + rem_text
        if out and not out.endswith("\n"):
            out += "\n"
        out += (
            f"NATIVE_TIMEOUT_LATCHED timeout_sec={timeout_sec}\n"
            "AMBIGUOUS_TARGET_STATE_REQUIRES_INSPECT_RECOVERY\n"
        )
        return EXIT_WATCHDOG_TIMEOUT, out
    except BaseException:
        proc.kill()
        proc.wait()
        raise


def _execute_worker_in_process(
    mode: str,
    dll_path: Path,
    attempt_dir: Path,
    output_dir: Path,
    baseline_dir: Path,
    records_dir: Path,
    elf_zip: Path | None,
    elf_dir: Path | None,
    start_elf_zip: Path | None = None,
    start_elf_dir: Path | None = None,
    historical_module: Path | None = None,
    historical_sha256: str = "",
    receiver_sha256: str = "",
    confirm_flash: str = "",
    halt_if_running: bool = False,
    expected_retained_sha256: str | None = None,
    failed_attempt_dir: Path | None = None,
    provider_factory=None,
    dll_loader=ct.CDLL,
) -> int:
    """Executes DLL load, provider import, adapter creation, and live J-Link call."""
    if mode == "install":
        c.require(
            confirm_flash == CONFIRM_TOKEN,
            f"Refusing install without --confirm-flash {CONFIRM_TOKEN}",
        )

    dll_hash = verify_dll_before_load(dll_path, dll_loader=dll_loader)
    print(f"DLL_VERIFIED sha256={dll_hash}", flush=True)

    if elf_zip is not None:
        os.environ["H019_TARGET_ELFS_ZIP"] = str(elf_zip)
    if elf_dir is not None:
        os.environ["H019_TARGET_ELF_DIR"] = str(elf_dir)
    if start_elf_zip is not None:
        os.environ["H019_START_ELFS_ZIP"] = str(start_elf_zip)
    if start_elf_dir is not None:
        os.environ["H019_START_ELF_DIR"] = str(start_elf_dir)

    image = fx.load_target_image()
    c.validate_image(image)
    print(f"TARGET_IMAGE_VERIFIED {c.TARGET_LABEL} sha256={_digest(image)}", flush=True)

    baseline = load_baseline_from_dirs(baseline_dir, records_dir)
    print(
        f"BASELINE_VERIFIED start={c.START_LABEL} start_40k={_digest(baseline.code[:c.IMAGE_SIZE])} "
        f"full={_digest(baseline.code)}",
        flush=True,
    )

    h021_image = load_h021_reference_40k(start_elf_zip, start_elf_dir) if (start_elf_zip or start_elf_dir) else None

    if provider_factory is not None:
        raw, api = provider_factory(dll_path)
    else:
        c.require(historical_module is not None, "--historical-module required for live modes")
        mod = load_historical_provider(historical_module, historical_sha256, receiver_sha256)
        link_cls, api = validate_historical_provider(mod)
        raw = link_cls(str(dll_path))

    if mode == "inspect-recovery":
        failed_attempt = attempt_dir / "attempt.lock"
        failed_launch = attempt_dir / "launch.lock"
        print(f"ORIGINAL_ATTEMPT_MARKER_PRESENT={failed_attempt.exists()}", flush=True)
        print(f"ORIGINAL_LAUNCH_MARKER_PRESENT={failed_launch.exists()}", flush=True)
        ro_raw = ReadOnlyRawProxy(raw)
        ro_marker = output_dir / "inspect_session.lock"
        adapter = j.Adapter(ro_raw, api, ro_marker)
        with adapter.attached():
            _log_halt_indicators("HALT_BEFORE", ro_raw)
            if not adapter.halted() and halt_if_running:
                halt_fn = ro_raw.dll.JLINKARM_Halt
                halt_fn.restype = ct.c_int
                halt_fn.argtypes = []
                rc_h = halt_fn()
                print(f"CONTROLLED_HALT_RC={rc_h}", flush=True)
                time.sleep(0.05)
                _log_halt_indicators("HALT_AFTER", ro_raw)
            c.require(adapter.halted(), "Target must be halted for recovery inspection")
            snap = adapter.snapshot()
            _log_halt_indicators("HALT_POST_SNAPSHOT", ro_raw)
            c.require(adapter.halted(), "Target lost halt during recovery snapshot")
            report = classify_flash_state(snap, image, baseline, h021_image=h021_image)
            _write_exclusive_text(
                output_dir / "recovery_inspection.json",
                json.dumps(report, indent=2) + "\n",
            )
            print(f"RECOVERY_CLASSIFICATION={report['classification']}", flush=True)
            print(f"RETAINED_SRAM_SHA256={report['retained_sha256']}", flush=True)
        return 0

    if expected_retained_sha256:
        c.require(len(expected_retained_sha256) == 64 and all(ch in '0123456789abcdef' for ch in expected_retained_sha256), 'Invalid --expected-retained-sha256')
        c.EXPECTED_RETAINED_SHA256 = expected_retained_sha256
    if mode == "install":
        verify_failed_attempt_evidence(failed_attempt_dir, c.EXPECTED_RETAINED_SHA256)
        c.require(h021_image is not None, "Profile 3 install requires --start-elf-zip or --start-elf-dir (H021 reference)")
        marker = attempt_dir / "attempt.lock"
        c.require(not marker.exists(), f"Previous attempt marker exists: {marker}")
        install_adapter = j.Adapter(raw, api, marker, halt_if_running=halt_if_running)
        live_baseline = c.Snapshot(
            code=baseline.code,
            options=baseline.options,
            records=baseline.records,
            retained=None,
        )
        res = c.run_installation(install_adapter, image, live_baseline, h021_image=h021_image)
        print(f"INSTALL_RESULT={res}", flush=True)
        return 0

    raise c.StopInstallation(f"Unknown worker mode: {mode}")


def execute_wrapper(
    mode: str,
    dll_path: Path,
    attempt_dir: Path,
    baseline_dir: Path,
    records_dir: Path,
    output_dir: Path | None = None,
    elf_zip: Path | None = None,
    elf_dir: Path | None = None,
    start_elf_zip: Path | None = None,
    start_elf_dir: Path | None = None,
    confirm_flash: str = "",
    halt_if_running: bool = False,
    expected_retained_sha256: str | None = None,
    failed_attempt_dir: Path | None = None,
    timeout_sec: float = 120.0,
    historical_module: Path | None = None,
    historical_sha256: str = "",
    receiver_sha256: str = "",
    provider_factory=None,
    dll_loader=ct.CDLL,
    subprocess_runner=run_subprocess_with_watchdog,
) -> int:
    """Orchestrator entry point; enforces pre-checks, captures all stdout/stderr, never overwrites."""
    evidence_dir = output_dir if (mode == "inspect-recovery" and output_dir is not None) else attempt_dir
    log_name = f"{mode}.log"
    buf = io.StringIO()
    tee = _Tee(buf, sys.stdout)

    rc = 1
    try:
        verify_private_dir(attempt_dir, "Attempt directory")
        if mode == "inspect-recovery":
            c.require(
                output_dir is not None and output_dir.resolve() != attempt_dir.resolve(),
                "inspect-recovery requires a separate --output-dir",
            )
            verify_private_dir(output_dir, "Output directory")
            verify_no_overwrite(output_dir, (log_name, "recovery_inspection.json"))
        else:
            verify_no_overwrite(attempt_dir, (log_name,))

        if mode == "install":
            c.require(
                confirm_flash == CONFIRM_TOKEN,
                f"Refusing install without --confirm-flash {CONFIRM_TOKEN}",
            )
            reserve_launch_marker(attempt_dir)

        if mode == "dry-run":
            with contextlib.redirect_stdout(tee), contextlib.redirect_stderr(tee):
                dll_hash = verify_dll_before_load(dll_path, dll_loader=dll_loader)
                print(f"DLL_VERIFIED sha256={dll_hash}", flush=True)
                if elf_zip is not None:
                    os.environ["H019_TARGET_ELFS_ZIP"] = str(elf_zip)
                if elf_dir is not None:
                    os.environ["H019_TARGET_ELF_DIR"] = str(elf_dir)
                if start_elf_zip is not None:
                    os.environ["H019_START_ELFS_ZIP"] = str(start_elf_zip)
                if start_elf_dir is not None:
                    os.environ["H019_START_ELF_DIR"] = str(start_elf_dir)
                image = fx.load_target_image()
                c.validate_image(image)
                print(f"TARGET_IMAGE_VERIFIED {c.TARGET_LABEL} sha256={_digest(image)}", flush=True)
                baseline = load_baseline_from_dirs(baseline_dir, records_dir)
                print(
                    f"BASELINE_VERIFIED start={c.START_LABEL} start_40k={_digest(baseline.code[:c.IMAGE_SIZE])} "
                    f"full={_digest(baseline.code)}",
                    flush=True,
                )
                if historical_module is not None:
                    mod = load_historical_provider(historical_module, historical_sha256, receiver_sha256)
                    validate_historical_provider(mod)
                    print("HISTORICAL_PROVIDER_VERIFIED link_not_constructed", flush=True)
                print("DRY_RUN_PASS no_jlink_connection_opened", flush=True)
            rc = 0
        elif provider_factory is not None:
            with contextlib.redirect_stdout(tee), contextlib.redirect_stderr(tee):
                rc = _execute_worker_in_process(
                    mode=mode,
                    dll_path=dll_path,
                    attempt_dir=attempt_dir,
                    output_dir=evidence_dir,
                    baseline_dir=baseline_dir,
                    records_dir=records_dir,
                    elf_zip=elf_zip,
                    elf_dir=elf_dir,
                    start_elf_zip=start_elf_zip,
                    start_elf_dir=start_elf_dir,
                    historical_module=historical_module,
                    historical_sha256=historical_sha256,
                    receiver_sha256=receiver_sha256,
                    confirm_flash=confirm_flash,
                    halt_if_running=halt_if_running,
                    expected_retained_sha256=expected_retained_sha256,
                    failed_attempt_dir=failed_attempt_dir,
                    provider_factory=provider_factory,
                    dll_loader=dll_loader,
                )
        else:
            c.require(historical_module is not None, "--historical-module required for live modes")
            child_env = os.environ.copy()
            child_env[PARENT_GUARD_ENV] = "1"
            cmd = [
                sys.executable,
                str(Path(__file__).resolve()),
                "--internal-worker",
                "--mode", mode,
                "--dll-path", str(dll_path),
                "--attempt-dir", str(attempt_dir),
                "--output-dir", str(evidence_dir),
                "--baseline-dir", str(baseline_dir),
                "--records-dir", str(records_dir),
                "--historical-module", str(historical_module),
                "--historical-sha256", historical_sha256,
                "--receiver-sha256", receiver_sha256,
            ]
            if elf_zip is not None:
                cmd.extend(["--elf-zip", str(elf_zip)])
            if elf_dir is not None:
                cmd.extend(["--elf-dir", str(elf_dir)])
            if start_elf_zip is not None:
                cmd.extend(["--start-elf-zip", str(start_elf_zip)])
            if start_elf_dir is not None:
                cmd.extend(["--start-elf-dir", str(start_elf_dir)])
            if confirm_flash:
                cmd.extend(["--confirm-flash", confirm_flash])
            if halt_if_running:
                cmd.append("--halt-if-running")
            if expected_retained_sha256:
                cmd.extend(["--expected-retained-sha256", expected_retained_sha256])
            if failed_attempt_dir is not None:
                cmd.extend(["--failed-attempt-dir", str(failed_attempt_dir)])
            rc, child_out = subprocess_runner(cmd, timeout_sec, child_env)
            tee.write(child_out)
    except BaseException as exc:  # noqa: BLE001
        tee.write(f"WRAPPER_STOPPED {type(exc).__name__}: {exc}\n")
        rc = 1
    finally:
        if evidence_dir.is_dir() and not (evidence_dir / log_name).exists() and not (evidence_dir / "SHA256SUMS").exists():
            _write_exclusive_text(evidence_dir / log_name, buf.getvalue())
            _write_evidence_sums(evidence_dir)
    return rc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Rollback Profile (H020 Standalone Wi-Fi -> H019 Compact, NS-only)")
    ap.add_argument("--internal-worker", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--mode", choices=("dry-run", "inspect-recovery", "install"), default="dry-run")
    ap.add_argument("--dll-path", type=Path, default=Path(DEFAULT_DLL_PATH))
    ap.add_argument("--attempt-dir", type=Path, required=True)
    ap.add_argument("--output-dir", type=Path, default=None)
    ap.add_argument("--baseline-dir", type=Path, required=True)
    ap.add_argument("--records-dir", type=Path, required=True)
    ap.add_argument("--elf-zip", type=Path, default=None)
    ap.add_argument("--elf-dir", type=Path, default=None)
    ap.add_argument("--start-elf-zip", type=Path, default=None)
    ap.add_argument("--start-elf-dir", type=Path, default=None)
    ap.add_argument("--historical-module", type=Path, default=None)
    ap.add_argument("--historical-sha256", default="")
    ap.add_argument("--receiver-sha256", default="")
    ap.add_argument("--confirm-flash", default="")
    ap.add_argument("--halt-if-running", action="store_true")
    ap.add_argument("--expected-retained-sha256", default=None)
    ap.add_argument("--failed-attempt-dir", type=Path, default=None)
    ap.add_argument("--timeout-sec", type=float, default=120.0)
    args = ap.parse_args(argv)

    if args.internal_worker:
        try:
            c.require(
                os.environ.get(PARENT_GUARD_ENV) == "1",
                "Direct --internal-worker invocation forbidden; run via parent wrapper",
            )
            return _execute_worker_in_process(
                mode=args.mode,
                dll_path=args.dll_path,
                attempt_dir=args.attempt_dir,
                output_dir=args.output_dir or args.attempt_dir,
                baseline_dir=args.baseline_dir,
                records_dir=args.records_dir,
                elf_zip=args.elf_zip,
                elf_dir=args.elf_dir,
                start_elf_zip=args.start_elf_zip,
                start_elf_dir=args.start_elf_dir,
                historical_module=args.historical_module,
                historical_sha256=args.historical_sha256,
                receiver_sha256=args.receiver_sha256,
                confirm_flash=args.confirm_flash,
                halt_if_running=args.halt_if_running,
                expected_retained_sha256=args.expected_retained_sha256,
                failed_attempt_dir=args.failed_attempt_dir,
            )
        except BaseException as exc:  # noqa: BLE001
            print(f"WRAPPER_STOPPED {type(exc).__name__}: {exc}", flush=True)
            return 1

    return execute_wrapper(
        mode=args.mode,
        dll_path=args.dll_path,
        attempt_dir=args.attempt_dir,
        baseline_dir=args.baseline_dir,
        records_dir=args.records_dir,
        output_dir=args.output_dir,
        elf_zip=args.elf_zip,
        elf_dir=args.elf_dir,
        start_elf_zip=args.start_elf_zip,
        start_elf_dir=args.start_elf_dir,
        confirm_flash=args.confirm_flash,
        halt_if_running=args.halt_if_running,
        expected_retained_sha256=args.expected_retained_sha256,
        failed_attempt_dir=args.failed_attempt_dir,
        timeout_sec=args.timeout_sec,
        historical_module=args.historical_module,
        historical_sha256=args.historical_sha256,
        receiver_sha256=args.receiver_sha256,
    )


if __name__ == "__main__":
    sys.exit(main())
