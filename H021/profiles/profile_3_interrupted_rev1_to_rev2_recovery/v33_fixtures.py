"""Portable fixture loader for H019 Compact <-> H020 Standalone Wi-Fi profiles.

Supports:
  1. Hash-pinned binary archive/directory/file (H020_combined_40k.bin + H020_ns_8k.bin)
  2. H019 Compact ELF ZIP / directory (thermoseal_s.elf + thermoseal_ns.elf)
Role-aware validation:
  - role="target" validates against c.IMAGE_HASH and c.REGIONS
  - role="start"  validates against c.START_40K_HASH and c.START_REGIONS
"""

from hashlib import sha256
import os
from pathlib import Path
import struct
import zipfile

import installer_core as c

H = lambda b: sha256(b).hexdigest()

CODE = bytes(c.FLASH_SIZE)
OPTIONS = bytes(512)
RECORDS = tuple(bytes([i]) * n for i, n in enumerate((4, 64, 64, 64, 64, 128, 128)))
BASELINE = c.Snapshot(CODE, OPTIONS, RECORDS, bytes(range(128)))

PINNED_SECURE_HASH = "020d54580ed8f7810af6726fee64a98aa19e1bc57cbf7921f488fee298e1282b"
PINNED_NSC_HASH = "ea17d355ada1919c28262a0f3fd49cfde9ab471418292383ac5e81616586be39"


def _elf32_load_into(elf_bytes: bytes, target: bytearray) -> None:
    """Parse ELF32 little-endian ALLOC sections mapped to PT_LOAD segments (< 0x40000)."""
    if elf_bytes[:4] != b"\x7fELF" or elf_bytes[4] != 1 or elf_bytes[5] != 1:
        raise ValueError("Expected 32-bit little-endian ELF")
    e_phoff, e_shoff = struct.unpack_from("<II", elf_bytes, 28)
    e_phentsize, e_phnum, e_shentsize, e_shnum = struct.unpack_from("<HHHH", elf_bytes, 42)
    phdrs = []
    for i in range(e_phnum):
        p_type, p_offset, _p_vaddr, p_paddr, p_filesz, _p_memsz, _p_flags, _p_align = (
            struct.unpack_from("<8I", elf_bytes, e_phoff + i * e_phentsize)
        )
        if p_type == 1 and p_filesz > 0:
            phdrs.append((p_offset, p_paddr, p_filesz))
    for i in range(e_shnum):
        _sh_name, sh_type, sh_flags, _sh_addr, sh_offset, sh_size = (
            struct.unpack_from("<6I", elf_bytes, e_shoff + i * e_shentsize)
        )
        if sh_type == 8 or not (sh_flags & 2) or sh_size == 0:
            continue
        for poff, ppa, pfsz in phdrs:
            if poff <= sh_offset and sh_offset + sh_size <= poff + pfsz:
                lma = ppa + (sh_offset - poff)
                if lma in (0x0100A100, 0x0100A200) or lma >= 0x40000:
                    break
                if lma + sh_size > len(target):
                    raise ValueError(f"Load section exceeds 40 KiB window: 0x{lma + sh_size:X}")
                target[lma : lma + sh_size] = elf_bytes[sh_offset : sh_offset + sh_size]
                break


def _pick_elf_pair_from_zip(zf: zipfile.ZipFile):
    names = set(zf.namelist())
    for s_rel, ns_rel in (
        ("H019Compact/thermoseal_s/Debug/thermoseal_s.elf", "H019Compact/thermoseal_ns/Debug/thermoseal_ns.elf"),
        ("thermoseal_s/Debug/thermoseal_s.elf", "thermoseal_ns/Debug/thermoseal_ns.elf"),
        ("thermoseal_s.elf", "thermoseal_ns.elf"),
    ):
        if s_rel in names and ns_rel in names:
            return zf.read(s_rel), zf.read(ns_rel)
    raise RuntimeError("ZIP archive missing thermoseal_s.elf / thermoseal_ns.elf pair")


def _pick_elf_pair_from_dir(dp: Path):
    for s_rel, ns_rel in (
        ("thermoseal_s/Debug/thermoseal_s.elf", "thermoseal_ns/Debug/thermoseal_ns.elf"),
        ("thermoseal_s.elf", "thermoseal_ns.elf"),
    ):
        sp = dp / s_rel
        nsp = dp / ns_rel
        if sp.is_file() and nsp.is_file():
            return sp.read_bytes(), nsp.read_bytes()
    raise RuntimeError(f"Directory missing thermoseal_s.elf / thermoseal_ns.elf pair: {dp}")


def _validate_role(combined: bytes, role: str) -> None:
    if role == "target":
        c.validate_image(combined)
        return
    if role == "start":
        c.require(len(combined) == c.IMAGE_SIZE, "Incorrect starting image size")
        c.require(H(combined) == c.START_40K_HASH, f"Incorrect {c.START_LABEL} starting image hash")
        for name, start, end, expected in c.START_REGIONS:
            actual = H(combined[start:end])
            c.require(actual == expected, f"Starting {name} region mismatch")
            print("START_REGION_PASS", name, actual)
        return
    raise ValueError(f"Unsupported fixture role: {role!r}")


def _verify_binary_pair(combined: bytes, ns_bytes: bytes | None = None, s_bytes: bytes | None = None, role: str = "target") -> bytes:
    if len(combined) == 0xC000:
        if combined[0xA000:] != b"\xFF" * 0x2000:
            raise RuntimeError("H021_combined_48k.bin has non-FF bytes above 0xA000")
        combined = combined[:0xA000]
    if len(combined) != c.IMAGE_SIZE:
        raise RuntimeError(f"Incorrect combined binary length: {len(combined)} != {c.IMAGE_SIZE}")
    if s_bytes is not None:
        if len(s_bytes) != 0x8000:
            raise RuntimeError(f"Incorrect Secure 32 KiB binary length: {len(s_bytes)} != 32768")
        if combined[:0x8000] != s_bytes:
            raise RuntimeError("H021_s_32k.bin does not match combined[0:0x8000]")
    if ns_bytes is not None:
        if len(ns_bytes) == 0x4000:
            if ns_bytes[0x2000:] != b"\xFF" * 0x2000:
                raise RuntimeError("H021_ns_16k.bin has non-FF bytes above 8 KiB")
            ns_bytes = ns_bytes[:0x2000]
        if len(ns_bytes) != 0x2000:
            raise RuntimeError(f"Incorrect NS 8 KiB binary length: {len(ns_bytes)} != 8192")
        if combined[0x8000:0xA000] != ns_bytes:
            raise RuntimeError("NS binary does not match combined[0x8000:0xA000]")
    _validate_role(combined, role)
    return combined


def load_image_from_sources(
    zip_path: str | None = None,
    dir_path: str | None = None,
    role: str = "target",
) -> bytes:
    if zip_path:
        zp = Path(zip_path)
        if not zp.is_file():
            raise RuntimeError(f"Fixture archive/file does not exist: {zp}")
        if zp.suffix.lower() == ".bin":
            return _verify_binary_pair(zp.read_bytes(), None, role=role)
        with zipfile.ZipFile(zp) as zf:
            names = set(zf.namelist())
            if "H021_combined_48k.bin" in names:
                combined = zf.read("H021_combined_48k.bin")
                ns_bytes = zf.read("H021_ns_16k.bin") if "H021_ns_16k.bin" in names else None
                s_bytes = zf.read("H021_s_32k.bin") if "H021_s_32k.bin" in names else None
                return _verify_binary_pair(combined, ns_bytes, s_bytes, role=role)
            if "H020_combined_40k.bin" in names:
                combined = zf.read("H020_combined_40k.bin")
                ns_bytes = zf.read("H020_ns_8k.bin") if "H020_ns_8k.bin" in names else None
                return _verify_binary_pair(combined, ns_bytes, role=role)
            s_bytes, ns_bytes = _pick_elf_pair_from_zip(zf)
        buf = bytearray([0xFF]) * c.IMAGE_SIZE
        _elf32_load_into(s_bytes, buf)
        _elf32_load_into(ns_bytes, buf)
        combined = bytes(buf)
        _validate_role(combined, role)
        return combined
    if dir_path:
        dp = Path(dir_path)
        if not dp.is_dir():
            raise RuntimeError(f"Fixture directory does not exist: {dp}")
        c21_bin = dp / "H021_combined_48k.bin"
        if c21_bin.is_file():
            n21_bin = dp / "H021_ns_16k.bin"
            s21_bin = dp / "H021_s_32k.bin"
            return _verify_binary_pair(
                c21_bin.read_bytes(),
                n21_bin.read_bytes() if n21_bin.is_file() else None,
                s21_bin.read_bytes() if s21_bin.is_file() else None,
                role=role,
            )
        c_bin = dp / "H020_combined_40k.bin"
        n_bin = dp / "H020_ns_8k.bin"
        if c_bin.is_file():
            return _verify_binary_pair(
                c_bin.read_bytes(),
                n_bin.read_bytes() if n_bin.is_file() else None,
                role=role,
            )
        s_bytes, ns_bytes = _pick_elf_pair_from_dir(dp)
        buf = bytearray([0xFF]) * c.IMAGE_SIZE
        _elf32_load_into(s_bytes, buf)
        _elf32_load_into(ns_bytes, buf)
        combined = bytes(buf)
        _validate_role(combined, role)
        return combined
    raise RuntimeError("No fixture ZIP, binary, or directory supplied")


def load_target_image() -> bytes:
    """Load and validate the target 40 KiB image."""
    zip_env = (
        os.environ.get("H019_TARGET_ELFS_ZIP")
        or os.environ.get("H020_BINARIES_ZIP")
        or os.environ.get("H019_PRIVATE_ELFS_ZIP")
    )
    dir_env = (
        os.environ.get("H019_TARGET_ELF_DIR")
        or os.environ.get("H020_BINARIES_DIR")
        or os.environ.get("H019_COMPACT_ELF_DIR")
    )
    if zip_env or dir_env:
        return load_image_from_sources(zip_env, dir_env, role="target")
    raise RuntimeError(
        "Missing target fixture. Set H020_BINARIES_ZIP / H019_PRIVATE_ELFS_ZIP or directory env."
    )


def load_start_image() -> bytes | None:
    """Optionally load and validate the starting 40 KiB image against START_40K_HASH/START_REGIONS."""
    zip_env = os.environ.get("H019_START_ELFS_ZIP") or os.environ.get("H020_START_BINARIES_ZIP")
    dir_env = os.environ.get("H019_START_ELF_DIR") or os.environ.get("H020_START_BINARIES_DIR")
    if zip_env or dir_env:
        return load_image_from_sources(zip_env, dir_env, role="start")
    return None
