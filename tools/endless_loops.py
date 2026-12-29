#!/usr/bin/env python3
"""Loops of a Switch ELF that nothing inside them can end: tools/find_self_loops.py's branches to themselves, and short loops (to 24
instructions) with one way back whose body has no load, call, system call or exclusive, and changes no register its exits test.
The compiler makes them of a waiting loop when it takes the load out of it: the thread then runs at 100 % for ever.

  python3 tools/endless_loops.py ELF [ELF ...]
"""
import bisect
import re
import struct
import subprocess
import sys

import numpy as np

B = '/opt/devkitpro/devkitA64/bin/aarch64-none-elf-'


def code(path):
    d = open(path, 'rb').read()
    shoff, = struct.unpack_from('<Q', d, 0x28)
    size, num = struct.unpack_from('<HH', d, 0x3A)
    for i in range(num):
        _, t, flags, addr, off, n = struct.unpack_from('<IIQQQQ', d, shoff + i * size)
        if t == 1 and flags & 4 and n:
            yield addr, np.frombuffer(d, dtype='<u4', count=n // 4, offset=off)


for path in sys.argv[1:]:
    a, names = [], []
    for l in subprocess.run([B + 'nm', '-nC', path], capture_output=True, text=True, errors='replace').stdout.splitlines():
        p = l.split(None, 2)
        if len(p) == 3 and p[1] in 'tTwW':
            a.append(int(p[0], 16)); names.append(p[2])
    where = lambda x: '%s+%#x' % (names[bisect.bisect_right(a, x) - 1][:80], x - a[bisect.bisect_right(a, x) - 1])
    own, short = [], []
    for base, w in code(path):
        w = w.astype(np.int64)
        n = len(w)
        b26 = ((w & 0x3FFFFFF) ^ 0x2000000) - 0x2000000
        i19 = (((w >> 5) & 0x7FFFF) ^ 0x40000) - 0x40000
        i14 = (((w >> 5) & 0x3FFF) ^ 0x2000) - 0x2000
        is_b = (w & 0xFC000000) == 0x14000000
        is_bc = (w & 0xFF000010) == 0x54000000
        is_cb = (w & 0x7E000000) == 0x34000000
        is_tb = (w & 0x7E000000) == 0x36000000
        d = np.where(is_b, b26, np.where(is_bc | is_cb, i19, np.where(is_tb, i14, 1 << 30)))
        for i in np.nonzero(d == 0)[0]:
            own.append(base + 4 * int(i))
        # what ends or changes something from outside: loads (bit 27 set, bit 25 clear: loads and stores), calls, svc, system registers
        ldst = (w & 0x0A000000) == 0x08000000
        load = ldst & (((w >> 22) & 1) == 1) | ldst & ((w & 0x3F000000) == 0x08000000) | ldst & (((w >> 23) & 1) == 1)
        other = ((w & 0xFC000000) == 0x94000000) | ((w & 0xFE000000) == 0xD6000000) | ((w & 0xFFE0001F) == 0xD4000001) | \
                ((w & 0xFFF00000) == 0xD5300000) | (w == 0xD503201F) & False
        stop = np.concatenate([[0], np.cumsum(load | other)])
        back = np.nonzero((d < 0) & (d >= -24))[0]
        for i in back:
            s = int(i + d[i])
            if s < 0 or stop[i + 1] != stop[s]:
                continue
            short.append((base + 4 * s, base + 4 * int(i)))
    print(f'== {path}: {len(own)} branches to themselves')
    for x in own[:40]:
        print('  ', hex(x), where(x))
    # the short ones: does any register or flag the exits test change in the body? (one pass over the disassembly)
    ends = {}
    for b, e in short:
        ends.setdefault(e, []).append(b)
    print(f'   {len(short)} short loops without a load or a call; those whose exits nothing in them changes:')
    shown, seen, window = 0, 0, []
    p = subprocess.Popen([B + 'objdump', '-d', '--no-show-raw-insn', path], stdout=subprocess.PIPE, text=True, errors='replace')
    for l in p.stdout:
        q = l.rstrip().split('\t')
        if len(q) < 2 or not q[0].endswith(':'):
            continue
        at = int(q[0][:-1], 16)
        window.append((at, q[1:]))
        if len(window) > 64:
            del window[:32]
        for b in ends.get(at, ()):
            ins = [x[1] for x in window if b <= x[0] <= at]
            if any(x[0].strip() in ('b', 'br', 'ret', 'brk', 'udf') for x in ins[:-1]):
                continue  # the way back is not reached by falling through: code laid out so, no loop
            seen += 1
            written, tested, flags_from, flags_set, cond = set(), set(), [], False, False
            for op, *rest in ins:
                op, args = op.strip(), rest[0] if rest else ''
                regs = [('v' if r[0] in 'sdqv' and r[0] != 'x' else 'x') + r[1:] for r in re.findall(r'\b[xwsdqv]\d+', args)]
                if op in ('cbz', 'cbnz', 'tbz', 'tbnz'):
                    tested.add(regs[0]) if regs else None
                elif op.startswith('b.'):
                    cond = True
                elif op == 'b' or op in ('yield', 'nop', 'dmb', 'prfm', 'isb', 'dsb') or op.startswith('st'):
                    if '!' in args or re.search(r'\], #', args):  # a store that moves its base
                        written.update(regs[-1:])
                elif op in ('cmp', 'cmn', 'tst', 'ccmp', 'ccmn', 'fcmp', 'fcmpe'):
                    flags_from += regs
                    flags_set = True
                elif regs:
                    written.add(regs[0])
                    if op in ('adds', 'subs', 'ands', 'bics', 'adcs', 'sbcs', 'negs', 'ngcs'):
                        flags_from += regs[1:]
                        flags_set = True
            if cond:
                tested |= set(flags_from)
            if not (tested & written):
                shown += 1
                if shown <= 40:
                    print('  ', hex(b), where(b), '|', ' ; '.join(' '.join(x).strip() for x in ins)[:170])
    print(f'   {shown} of {seen} looked at')
