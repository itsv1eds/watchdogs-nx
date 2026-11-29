#!/usr/bin/env python3
"""Locate and verify the Watch Dogs Xbox 360 CRT jump routines in a loaded PE dump."""

import argparse
import bisect
import hashlib
import re
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIBER_IMPORTS = (
    "ConvertThreadToFiber", "ConvertFiberToThread", "CreateFiber", "DeleteFiber",
    "SwitchToFiber", "MmCreateKernelStack", "MmDeleteKernelStack",
)


def load_pe(image):
    pe, = struct.unpack_from("<I", image, 0x3C)
    if image[:2] != b"MZ" or image[pe:pe + 4] != b"PE\0\0":
        raise ValueError("Expected a loaded PE image dump")
    sections, = struct.unpack_from("<H", image, pe + 6)
    optional_size, = struct.unpack_from("<H", image, pe + 20)
    optional = pe + 24
    magic, = struct.unpack_from("<H", image, optional)
    if magic != 0x10B:
        raise ValueError("Expected PE32")
    base, = struct.unpack_from("<I", image, optional + 28)
    pdata_rva, pdata_size = struct.unpack_from("<II", image, optional + 96 + 3 * 8)
    pdata = {
        addr: ((packed >> 8) & 0x3FFFFF) * 4
        for addr, packed in struct.iter_unpack(">II", image[pdata_rva:pdata_rva + pdata_size])
    }
    code = []
    for i in range(sections):
        section = optional + optional_size + i * 40
        size, rva = struct.unpack_from("<II", image, section + 8)
        flags, = struct.unpack_from("<I", image, section + 36)
        if flags & 0x20000000:
            if rva % 4 or rva + size > len(image):
                raise ValueError("Invalid executable section range")
            code.append((rva, rva + (size & ~3)))
    return base, pdata, code


def packed_words(words):
    return struct.pack(f">{len(words)}I", *words)


def find_all(image, start, end, pattern):
    cursor = start
    while (offset := image.find(pattern, cursor, end)) >= 0:
        if offset % 4 == 0:
            yield offset
        cursor = offset + 1


def register_run(fp_op, gp_op, base_reg):
    floats = [(fp_op << 26) | (reg << 21) | (base_reg << 16) | (reg - 14) * 8
              for reg in range(14, 32)]
    integers = [(gp_op << 26) | (reg << 21) | (base_reg << 16) | (0x98 + (reg - 13) * 8)
                for reg in range(13, 32)]
    return packed_words(floats + integers)


def jump_entry(image, code, name, registers, frame_prefix, mask, frame_suffix, suffix_offset):
    prefix_size = len(frame_prefix) * 4
    candidates = []
    for lo, hi in code:
        for run in find_all(image, lo, hi, registers):
            entry = run - prefix_size
            if entry < lo:
                continue
            prefix = struct.unpack_from(f">{len(frame_prefix)}I", image, entry)
            if any(found & keep != expected & keep
                   for found, expected, keep in zip(prefix, frame_prefix, mask)):
                continue
            suffix = entry + suffix_offset
            if suffix + len(frame_suffix) <= hi and image.startswith(frame_suffix, suffix):
                candidates.append(entry)
    if len(candidates) != 1:
        raise ValueError(f"{name}: expected one verified entry, found {len(candidates)}")
    return candidates[0]


def find_jumps(image, code):
    # Find the entire register save/restore run, then walk back over the entry
    # and verify the epilogue. The setjmp hook pointer address and longjmp
    # helper branch displacement are the only relocations masked here.
    setjmp = jump_entry(
        image, code, "setjmp", register_run(54, 62, 3),
        (0x3C800000, 0x80040000, 0x2C000000, 0x7C0903A6, 0x4C820420, 0x7C0802A6, 0x7C800026),
        (0xFFFF0000, 0xFFFF0000) + (0xFFFFFFFF,) * 5,
        packed_words((0x90030134, 0x90830130, 0xF8230090, 0x38000000,
                      0x90030138, 0x38600000, 0x4E800020)),
        0x2B0,
    )
    longjmp = jump_entry(
        image, code, "longjmp", register_run(50, 58, 7),
        (0x7C0802A6, 0x9421FFB0, 0x90010008, 0x7C862378, 0x2C040000,
         0x80030138, 0x2C800000, 0x7C671B78, 0x38A00000, 0x40820008,
         0x38C00001, 0x408602C0, 0x80670134, 0x80870090, 0x48000001),
        (0xFFFFFFFF,) * 14 + (0xFC000003,),
        packed_words((0x80A70134, 0x80870130, 0x7CA803A6, 0xE8270090,
                      0x7C8FF120, 0x7CC33378, 0x4E800020)),
        0x2D0,
    )
    return {"setjmp": setjmp, "longjmp": longjmp}


def direct_branches(image, code, base, targets):
    sites = {address: [] for address in targets}
    for lo, hi in code:
        for offset, (word,) in enumerate(struct.iter_unpack(">I", image[lo:hi]), lo // 4):
            if word >> 26 != 18:
                continue
            displacement = word & 0x03FFFFFC
            if displacement & 0x02000000:
                displacement -= 0x04000000
            address = base + offset * 4
            target = (displacement if word & 2 else address + displacement) & 0xFFFFFFFF
            if target in sites:
                sites[target].append((address, "bl" if word & 1 else "b"))
    return sites


def fiber_evidence(image, code, base, imports):
    print("XAPI fiber fingerprint scan")
    for label, word in [
        ("lwz rD,0x100(r13)", 0x800D0100),
        ("li rD,0xA50", 0x38000A50),
        ("li rD,0x501", 0x38000501),
    ]:
        sites = []
        for lo, hi in code:
            for reg in range(32):
                sites.extend(base + pos for pos in
                             find_all(image, lo, hi, packed_words((word | reg << 21,))))
        print(f"  {label}: " + (", ".join(f"0x{site:08X}" for site in sorted(sites)) or "none"))
    print("  Fiber API and kernel stack imports: "
          + (", ".join(name for name in FIBER_IMPORTS if name in imports) or "none"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, default=ROOT / "out/game_base_image.bin")
    parser.add_argument("--dispatch", type=Path,
                        default=ROOT / "app/generated/game/watchdogs_init.cpp")
    parser.add_argument("--config-only", action="store_true",
                        help="print the verified TOML fragment without the evidence")
    args = parser.parse_args()

    image = args.image.read_bytes()
    base, pdata, code = load_pe(image)
    jumps = find_jumps(image, code)
    dispatch = args.dispatch.read_text()
    sites = direct_branches(image, code, base, (base + offset for offset in jumps.values()))
    starts = sorted(pdata)
    for name, offset in jumps.items():
        address = base + offset
        if f"{{ 0x{address:08X}, sub_{address:08X} }}" not in dispatch:
            raise ValueError(f"{name} is missing from the generated guest dispatch table")
        if not sites[address]:
            raise ValueError(f"{name} has no direct caller in executable sections")
        if not args.config_only:
            print(f"{name} 0x{address:08X} (.pdata size 0x{pdata[address]:X})"
                  if address in pdata else f"{name} 0x{address:08X} (discovered entry)")
            for site, branch in sites[address]:
                index = bisect.bisect_right(starts, site) - 1
                owner = starts[index] if index >= 0 else 0
                location = f" in 0x{owner:08X}" if site < owner + pdata.get(owner, 0) else ""
                print(f"  {branch} at 0x{site:08X}{location}")

    if not args.config_only:
        imports = set(re.findall(r"\{ 0x[0-9A-F]+, __imp__(\w+) \}", dispatch))
        fiber_evidence(image, code, base, imports)
        print(f"Image SHA-256 {hashlib.sha256(image).hexdigest()}\n")
    for name, offset in jumps.items():
        print(f"{name}_address = 0x{base + offset:08X}")


if __name__ == "__main__":
    main()
