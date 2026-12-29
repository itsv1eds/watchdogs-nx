#!/usr/bin/env python3
"""Records of tools/dksh_rebuild.py put over a deko3d_shaders.bin: the same variants replaced, new ones added; the index
beside it made again (tools/make_dksh_idx.py).

  python3 tools/dksh_merge.py --base deko3d_shaders.bin --records FILE [--records ...] --out NEW.bin [--only-listed]

--only-listed leaves out what no record names (a smaller file: the base's other variants are of settings not used here).
"""
import argparse
import os
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from dksh_rebuild import read_records  # noqa: E402

TAG = b'uam110-sw8-bnx4\0'

ap = argparse.ArgumentParser()
ap.add_argument('--base', required=True)
ap.add_argument('--records', action='append', required=True)
ap.add_argument('--out', required=True)
ap.add_argument('--only-listed', action='store_true')
a = ap.parse_args()
if open(a.base, 'rb').read(24) != b'BDKC' + struct.pack('<I', 1) + TAG:
    sys.exit(a.base + ': not a version 1 cache of this compiler')
base, end = read_records(a.base, 24)
new = {}
for name in a.records:
    new.update(read_records(name)[0])
bad = [k for k, v in new.items() if v[:4] != b'DKSH']
if bad:
    sys.exit(f'{len(bad)} records are no DKSH')
replaced = sum(k in base for k in new)
out = {k: new.get(k, v) for k, v in base.items() if not a.only_listed or k in new}
out.update((k, v) for k, v in new.items() if k not in out)
with open(a.out + '.tmp', 'wb') as f:
    f.write(b'BDKC' + struct.pack('<I', 1) + TAG)
    for k, v in out.items():
        f.write(struct.pack('<QI', k, len(v)) + v)
os.replace(a.out + '.tmp', a.out)
subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'make_dksh_idx.py'), a.out], check=True)
print(f'{len(base)} in the base, {replaced} replaced, {len(new) - replaced} added -> {len(out)} variants, '
      f'{os.path.getsize(a.out) >> 20} MB')
