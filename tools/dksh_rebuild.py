#!/usr/bin/env python3
"""Every shader variant a pipeline list names (and every shader's generic one), compiled on the PC by a newer uam.

  python3 tools/dksh_rebuild.py --uam UAM --flags N --out FILE --list pipeline_list.bin [--list ...] [--jobs 12]

FILE takes one record a variant (u64 key, u32 size, DKSH) as it is made: a run that stopped goes on where it was. The keys
are the console's (FNV-1a of the GLSL with its #defines), so the code can come from any compiler: tools/dksh_merge.py
puts the records over an existing deko3d_shaders.bin.
"""
import argparse
import concurrent.futures as cf
import os
import struct
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'pyshim'))
import deko3d_variant_cache as vc  # noqa: E402


def variants(lists, glsl_dir, out):
    """{key: (stage, text)} of every variant the lists need, as deko3d_variant_cache.py makes them."""
    exported = out + '.variants.txt'
    args = [os.path.join(ROOT, 'tools', 'pyshim', 'python3'), os.path.join(ROOT, 'tools', 'deko3d_variant_cache.py'),
            '--generic', '--shipped-only', '--game-precision-924', '--dry-run', '--export-variants', exported,
            '--glsl', glsl_dir, '--out', out + '.none']
    for name in lists:
        args += ['--list', name]
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL)
    items, texts = {}, {}
    for line in open(exported):
        stem, _, pairs = line.strip().partition(' ')
        if stem not in texts:
            texts[stem] = open(os.path.join(glsl_dir, stem + '.glsl'), encoding='utf-8').read()
        defines = ''.join('#define SPIRV_CROSS_CONSTANT_ID_%s %su\n' % tuple(p.split('=')) for p in pairs.split(',') if p)
        text = vc.variant_text(texts[stem], defines).encode()
        items[vc.fnv1a64(text)] = ('vert' if stem[:2] == 'vs' else 'frag', text)
    return items


def read_records(path, at=0):
    out = {}
    if not os.path.isfile(path):
        return out, at
    data = open(path, 'rb').read()
    while at + 12 <= len(data):
        key, size = struct.unpack_from('<QI', data, at)
        if at + 12 + size > len(data):
            break
        out[key] = data[at + 12:at + 12 + size]
        at += 12 + size
    return out, at


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--uam', required=True)
    ap.add_argument('--flags', default='1471')
    ap.add_argument('--out', required=True)
    ap.add_argument('--list', action='append', required=True)
    ap.add_argument('--glsl', default=os.path.join(ROOT, 'out', 'deko3d_shaders', 'glsl_opt'))
    ap.add_argument('--jobs', type=int, default=12)
    a = ap.parse_args()
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    items = variants(a.list, a.glsl, a.out)
    done, end = read_records(a.out)
    todo = [k for k in items if k not in done]
    print(f'{len(items)} variants, {len(done)} made before, {len(todo)} to compile', flush=True)
    local, env = threading.local(), dict(os.environ, UAM_BANJO_FLAGS=a.flags)

    def compile_one(key):
        stage, text = items[key]
        if not hasattr(local, 'dir'):
            local.dir = tempfile.mkdtemp(prefix='uam_')
        src, dst = os.path.join(local.dir, 'v.glsl'), os.path.join(local.dir, 'v.dksh')
        with open(src, 'wb') as f:
            f.write(text)
        if os.path.exists(dst):
            os.remove(dst)
        r = subprocess.run([a.uam, '-s', stage, '-o', dst, src], capture_output=True, env=env)
        if r.returncode or not os.path.exists(dst):
            return key, None, (r.stderr or r.stdout)[-200:]
        return key, open(dst, 'rb').read(), b'without them' in r.stderr + r.stdout

    start, failed, plain = time.time(), 0, 0
    with open(a.out, 'r+b' if os.path.exists(a.out) else 'w+b') as f, cf.ThreadPoolExecutor(a.jobs) as ex:
        f.seek(end)
        f.truncate()
        for n, (key, code, note) in enumerate(ex.map(compile_one, todo), 1):
            if code is None:
                failed += 1
                print(f'failed {key:016X}: {note}', flush=True)
                continue
            plain += bool(note)
            f.write(struct.pack('<QI', key, len(code)) + code)
            if n % 2000 == 0:
                f.flush()
                print(f'{n}/{len(todo)}, {time.time() - start:.0f} s', flush=True)
    print(f'done: {len(todo) - failed} compiled, {failed} failed, {plain} compiled again without the pressure passes, '
          f'{time.time() - start:.0f} s', flush=True)


if __name__ == '__main__':
    main()
