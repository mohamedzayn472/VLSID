from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import os
import re
import shutil
import subprocess as sp
from pathlib import Path

import tempfile

def find_tool(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    raise SystemExit(f"Toolchain binary not found: {name}")


def extract_regions(elf_path: Path, objdump: str) -> tuple[bytes, dict[int, bytes]]:
    raw = elf_path.read_bytes()
    sections = sp.check_output([objdump, "-h", str(elf_path)], text=True)
    code = bytearray([0xFF]) * 0xC000
    opts: dict[int, bytes] = {}
    seen: set[int] = set()
    for label, size_s, lma_s, off_s in re.findall(
        r"^\s*\d+\s+(\S+)\s+(\w+)\s+\w+\s+(\w+)\s+(\w+).*\n[^\n]*LOAD",
        sections,
        re.M,
    ):
        a, m, o = int(lma_s, 16), int(size_s, 16), int(off_s, 16)
        if m == 0:
            continue
        if a in (0x0100A100, 0x0100A200):
            opts[a] = raw[o : o + m]
            continue
        if a + m > len(code) or o + m > len(raw) or seen.intersection(range(a, a + m)):
            raise SystemExit(f"Invalid load region {label}: lma=0x{a:X} size=0x{m:X}")
        seen.update(range(a, a + m))
        code[a : a + m] = raw[o : o + m]
    return bytes(code), opts


def main() -> None:
    ap = argparse.ArgumentParser(description="Reproducible build for H021_AUTHENTICATED_STANDALONE_WIFI")
    ap.add_argument("--key-file", type=Path, required=True, help="Path to 32-byte hex HMAC key file")
    ap.add_argument("--out-dir", type=Path, required=True, help="Output directory for key-bearing binaries")
    args = ap.parse_args()

    key_hex = args.key_file.read_text(encoding="utf-8").strip().lower()
    if len(key_hex) != 64 or any(ch not in "0123456789abcdef" for ch in key_hex):
        raise SystemExit("Key file must contain exactly 64 hex characters (32 bytes)")
    key_bytes = bytes.fromhex(key_hex)

    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="h021-") as work:
        root = Path(work)
        for suffix in ("s", "ns"):
            project = root / ("thermoseal_" + suffix)
            shutil.copytree(source / ("firmware_" + suffix), project)
            (project / "linker_inputs").rename(project / "Debug")
        build(source, root, key_bytes, args)


def build(source, root, key_bytes, args):
    out_dir = args.out_dir or (root.parent / "private_bench")
    out_dir.mkdir(parents=True, exist_ok=True)

    gcc = find_tool("arm-none-eabi-gcc")
    objdump = find_tool("arm-none-eabi-objdump")
    size_exe = find_tool("arm-none-eabi-size")
    ver = sp.check_output([gcc, "-dumpfullversion"], text=True).strip()
    if ver != "13.2.1":
        raise SystemExit(f"Expected Arm GNU 13.2.1, got {ver}")

    key_header = root / "thermoseal_s" / "src" / "h021_key_table.h"
    arr = ", ".join(f"0x{b:02X}U" for b in key_bytes)
    key_header.write_text(
        "/* Generated at build time from --key-file. Do not commit or distribute. */\n"
        "#ifndef H021_KEY_TABLE_H\n"
        "#define H021_KEY_TABLE_H\n"
        "#include <stdint.h>\n"
        f"static const uint8_t g_h021_hmac_key[32] = {{ {arr} }};\n"
        "#endif\n",
        encoding="utf-8",
    )

    for name in ["thermoseal_s", "thermoseal_ns"]:
        d = root / name / "Debug"
        d.mkdir(exist_ok=True)
        recipes = source / "recipes" / name
        link_txt = (recipes / "link.rsp").read_text(encoding="utf-8")
        objs = re.findall(r"(?<!\S)\./[^ ]+?\.o(?=\s|$)", link_txt)

        def compile_obj(obj: str) -> None:
            (d / obj).parent.mkdir(exist_ok=True, parents=True)
            sp.run([gcc, "@" + str(recipes / (obj + ".in"))], cwd=d, check=True)

        with cf.ThreadPoolExecutor(4) as pool:
            list(pool.map(compile_obj, objs))
        sp.run([gcc, "@" + str(recipes / "link.rsp")], cwd=d, check=True)
        elf = d / f"{name}.elf"
        print(f"BUILT {elf}")
        print(sp.check_output([size_exe, str(elf)], text=True).strip())

    s_elf = root / "thermoseal_s" / "Debug" / "thermoseal_s.elf"
    ns_elf = root / "thermoseal_ns" / "Debug" / "thermoseal_ns.elf"

    s_code, s_opts = extract_regions(s_elf, objdump)
    ns_code, _ = extract_regions(ns_elf, objdump)
    combined = bytearray([0xFF]) * 0xC000
    combined[0x0000:0x8000] = s_code[0x0000:0x8000]
    combined[0x8000:0xC000] = ns_code[0x8000:0xC000]
    combined_bytes = bytes(combined)

    s_bin = combined_bytes[0x0000:0x8000]
    ns_bin = combined_bytes[0x8000:0xC000]

    (out_dir / "H021_s_32k.bin").write_bytes(s_bin)
    (out_dir / "H021_ns_16k.bin").write_bytes(ns_bin)
    (out_dir / "H021_combined_48k.bin").write_bytes(combined_bytes)

    full_256k = combined_bytes + (b"\xFF" * (0x40000 - len(combined_bytes)))
    print("H021_s_32k.bin SHA256:", hashlib.sha256(s_bin).hexdigest())
    print("H021_ns_16k.bin SHA256:", hashlib.sha256(ns_bin).hexdigest())
    print("H021_combined_48k.bin SHA256:", hashlib.sha256(combined_bytes).hexdigest())
    print("H021_full_256k SHA256:", hashlib.sha256(full_256k).hexdigest())
    for addr in sorted(s_opts):
        print(f"OPTION 0x{addr:08X}: {s_opts[addr].hex()}")


if __name__ == "__main__":
    main()
