#!/usr/bin/env python3
"""The engine's graphics settings by name, for app/src/renut_engine/gpu/d3d/hooks/wd_tune.h (watchdogs_tune).

Watch Dogs registers each field of its settings classes with its name, its offset and its type, one call each.
This reads those calls out of the decrypted image (out/renut_image.bin, written by the code generator) and writes the
fields of CRenderConfig with their offsets from its start.

  python3 tools/wd_field_table.py [--image out/renut_image.bin] [--out app/src/renut_engine/gpu/d3d/hooks/wd_fields.inc]
"""
import argparse
import os
import re
import struct

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE, CODE0, CODE1 = 0x82000000, 0x82420000, 0x84046AF4
FLOAT, INT = 0x838841A8, 0x835B90B0
# the registering function of each part of CRenderConfig (TU4), and where that part starts in it
PARTS = {0x83798828: 0, 0x8377E420: 468, 0x8377DE28: 620, 0x8377DFE0: 748, 0x8377D8D0: 820, 0x83775358: 944,
         0x8377E0B8: 1088, 0x83775240: 1168, 0x8377E1D8: 1256, 0x8377E300: 1348, 0x8377DA78: 1408, 0x83775188: 1680,
         0x8377D0D8: 1744, 0x8377E628: 2272, 0x83775628: 2388, 0x837756D0: 2448}
EXTRA = [('DepthPassMode', 956, 'i'), ('TextureFilteringQuality', 1012, 'i')]  # classes with one field


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--image', default=os.path.join(ROOT, 'out', 'renut_image.bin'))
    ap.add_argument('--out', default=os.path.join(ROOT, 'app/src/renut_engine/gpu/d3d/hooks/wd_fields.inc'))
    a = ap.parse_args()
    b = open(a.image, 'rb').read()
    w = struct.unpack('>%dI' % ((CODE1 - CODE0) // 4), b[CODE0 - BASE:CODE1 - BASE])
    s16 = lambda x: (x & 0xFFFF) - ((x & 0x8000) << 1)
    name = re.compile(rb'[A-Za-z_][A-Za-z0-9_]{2,70}\0')
    rows = {n: (o, t) for n, o, t in EXTRA}
    for start, part in PARTS.items():
        regs = {}
        for i in range((start - CODE0) // 4, (start - CODE0) // 4 + 700):
            x = w[i]
            op, rd, ra = x >> 26, (x >> 21) & 31, (x >> 16) & 31
            if x == 0x4E800020 and i > (start - CODE0) // 4 + 8:  # blr
                break
            if op == 15 and ra == 0:
                regs[rd] = (s16(x) << 16) & 0xFFFFFFFF
            elif op == 14:
                regs[rd] = ((regs.get(ra, 0) if ra else 0) + s16(x)) & 0xFFFFFFFF
            elif op == 18 and x & 1:
                off = x & 0x3FFFFFC
                to = CODE0 + 4 * i + (off - 0x4000000 if off & 0x2000000 else off)
                m = name.match(b, regs.get(3, 0) - BASE) if regs.get(3, 0) >= BASE else None
                if m and to in (FLOAT, INT):
                    rows[m.group()[:-1].decode()] = (part + regs.get(4, 0), 'f' if to == FLOAT else 'i')
                regs = {}
    with open(a.out, 'w', newline='\n') as f:
        f.write('// Made by tools/wd_field_table.py from the game\'s own registration code (TU4): do not edit.\n')
        for n, (o, t) in sorted(rows.items(), key=lambda r: r[1]):
            f.write(f'{{"{n}", {o}, \'{t}\'}},\n')
    print(len(rows), 'fields ->', a.out)


if __name__ == '__main__':
    main()
