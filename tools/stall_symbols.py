#!/usr/bin/env python3
"""lego-movie-nx: the last thread dump of banjo_profiler.log (the stall watchdog, or a file named stall_dump), with names.

  python3 tools/stall_symbols.py [LOG] [--elf app/out/switch/renut] [--dump -1] [--all]

Each thread's own frames, then the guest functions (sub_) among the return addresses found on its stack, innermost first.
--all: threads that did nothing since the last look too, and every address of the stack. The ELF must be the NRO's own.
"""
import argparse
import bisect
import os
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ap = argparse.ArgumentParser()
ap.add_argument('log', nargs='?', default=os.path.expanduser('~/.local/share/ryu-lego-movie-nx/sdcard/switch/banjo_profiler.log'))
ap.add_argument('--elf', default=os.path.join(ROOT, 'app/out/switch/renut'))
ap.add_argument('--dump', type=int, default=-1)
ap.add_argument('--all', action='store_true')
a = ap.parse_args()
nm = subprocess.run(['/opt/devkitpro/devkitA64/bin/aarch64-none-elf-nm', '-n', '-C', a.elf], capture_output=True, text=True).stdout
syms = []
for line in nm.splitlines():
    p = line.split(None, 2)
    if len(p) == 3 and p[1] in 'tTwW':
        syms.append((int(p[0], 16), p[2]))
starts = [s[0] for s in syms]


def name(offset):
    i = bisect.bisect_right(starts, offset) - 1
    if i < 0:
        return hex(offset)
    n = re.sub(r'\(.*', '', syms[i][1]).replace('__imp__', '').replace('(anonymous namespace)::', '')
    return n[-70:]


dumps = []
for line in open(a.log, errors='replace'):
    if re.match(r'\[stall\] #\d+ dump|\[stall\] .*dump \d+:|\[stall\] on-demand dump \(', line):
        dumps.append([line])
    elif dumps and line.startswith('[stall]'):
        dumps[-1].append(line)
d = dumps[a.dump]
print(len(dumps), 'dumps;', d[0].strip()[:200])
for line in d[1:]:
    m = re.match(r'\[stall\]   (.*?): (?:paused|not paused)(.*)', line)
    if not m:
        print(line.rstrip()[:260])
        continue
    offsets = lambda key: [int(x, 16) for x in re.findall(r'\+0x([0-9a-f]+)', re.search(key + r' ([^;]*)', line).group(1))] \
        if re.search(key + r' ([^;]*)', line) else []
    pc = re.search(r'pc \+0x([0-9a-f]+)(?: lr \+0x([0-9a-f]+))?', line)
    svc = re.search(r'in svc (0x[0-9a-f]+)', line)
    frames, stack = offsets('frames'), offsets('stack')
    names = [name(x) for x in frames]
    guest = []
    for x in ([int(pc.group(1), 16)] + ([int(pc.group(2), 16)] if pc.group(2) else []) if pc else []) + frames + stack:
        n = name(x)
        if n.startswith('sub_') and (not guest or guest[-1] != n):
            guest.append(n)
    print(f"{m.group(1)}: {'svc ' + svc.group(1) if svc else 'running ' + (name(int(pc.group(1), 16)) if pc else '?')}")
    if names:
        print('    frames', ' < '.join(n for n in names[:7] if n not in ('ThreadEntry', '_EntryWrap')))
    if guest:
        print('    guest ', ' < '.join(guest[:40 if a.all else 14]))
