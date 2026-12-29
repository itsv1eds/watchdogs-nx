#!/usr/bin/env python3
"""The shader variants a run had to compile while the game went on ("uam: ... run-time variant" in its deko3d.log), compiled on
the PC like tools/dksh_rebuild.py's: records for tools/dksh_merge.py, so the next run finds them in the package.

  python3 tools/dksh_from_logs.py --uam UAM --flags N --out FILE LOG... [--check deko3d_runtime.bin ...]

--check: how many of the runs' own caches' keys these make (the names have to agree for the console to find them).
"""
import argparse
import concurrent.futures as cf
import glob
import os
import re
import struct
import subprocess
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'pyshim'))
import deko3d_variant_cache as vc  # noqa: E402
from dksh_rebuild import read_records  # noqa: E402

LINE = re.compile(r'run-time variant \(stage (\d), (\d+) bytes, base (\d+) bytes ([0-9a-f]+)\): (.*)')
ap = argparse.ArgumentParser()
ap.add_argument('--uam', required=True)
ap.add_argument('--flags', default='1471')
ap.add_argument('--out', required=True)
ap.add_argument('--glsl', default=os.path.join(ROOT, 'out', 'deko3d_shaders', 'glsl_opt'))
ap.add_argument('--jobs', type=int, default=6)
ap.add_argument('--check', action='append', default=[])
ap.add_argument('logs', nargs='+')
a = ap.parse_args()
seen = {}
for log in a.logs:
    for line in open(log, encoding='utf-8', errors='replace'):
        m = LINE.search(line)
        if m:
            seen[(int(m[4], 16), int(m[3]), m[5].strip())] = (int(m[1]), int(m[2]))
sizes = {k[1] for k in seen}
base = {}
for f in glob.glob(os.path.join(a.glsl, '*.glsl')):
    if os.path.getsize(f) in sizes:
        t = open(f, encoding='utf-8', newline='').read()
        base[vc.fnv1a64(t.encode())] = (os.path.basename(f), t)
items, lost, off = {}, 0, 0
for (h, _, pairs), (stage, size) in seen.items():
    if h not in base:
        lost += 1
        continue
    name, t = base[h]
    defines = ''.join('#define SPIRV_CROSS_CONSTANT_ID_%s %s\n' % tuple(p.split(' ')) for p in pairs.split(';') if p.strip())
    text = vc.variant_text(t, defines).encode()
    off += len(text) != size
    items[vc.fnv1a64(text)] = ('vert' if name[:2] == 'vs' else 'frag', text)
print(f'{len(seen)} variants in {len(a.logs)} logs: {len(items)} made, {lost} of a shader not in the package, {off} of another length than logged')
for c in a.check:
    d = open(c, 'rb').read()
    print(c.split('/')[-6:], 'holds', sum(1 for k in items if struct.pack('<Q', k) in d), 'of them')
done, end = read_records(a.out)
todo = [k for k in items if k not in done]
local, env = threading.local(), dict(os.environ, UAM_BANJO_FLAGS=a.flags)


def one(key):
    stage, text = items[key]
    if not hasattr(local, 'dir'):
        local.dir = tempfile.mkdtemp(prefix='uam_')
    src, dst = os.path.join(local.dir, 'v.glsl'), os.path.join(local.dir, 'v.dksh')
    open(src, 'wb').write(text)
    if os.path.exists(dst):
        os.remove(dst)
    r = subprocess.run([a.uam, '-s', stage, '-o', dst, src], capture_output=True, env=env)
    return key, open(dst, 'rb').read() if r.returncode == 0 and os.path.exists(dst) else None


failed = 0
with open(a.out, 'r+b' if os.path.exists(a.out) else 'w+b') as f, cf.ThreadPoolExecutor(a.jobs) as ex:
    f.seek(end)
    f.truncate()
    for key, code in ex.map(one, todo):
        if code is None:
            failed += 1
        else:
            f.write(struct.pack('<QI', key, len(code)) + code)
print(f'{len(todo) - failed} compiled, {failed} failed, {len(done)} made before')
