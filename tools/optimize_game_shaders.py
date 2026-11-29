#!/usr/bin/env python3
"""Optimize deko3d GLSL shaders with deko3d_glsl_opt.py and pack deko3d_glsl.bin."""

import argparse
from multiprocessing import Pool
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'vendor/rehatched-base/tools'
PACKER = TOOLS / 'deko3d_shader_package.py'
SHADER_PAT = re.compile(r'(vs|ps)_([0-9A-F]{16})\.glsl')

_OPT_MODULE = None
_SRC_DIR = None
_OUT_DIR = None
_PASSES = None


def _init_worker(src_dir, out_dir, passes):
    global _OPT_MODULE, _SRC_DIR, _OUT_DIR, _PASSES
    sys.path.insert(0, str(TOOLS))
    import deko3d_glsl_opt as opt
    _OPT_MODULE = opt
    _SRC_DIR = Path(src_dir)
    _OUT_DIR = Path(out_dir)
    _PASSES = passes


def _optimize_one(name):
    src_path = _SRC_DIR / name
    out_path = _OUT_DIR / name
    if out_path.exists() and out_path.stat().st_mtime_ns >= src_path.stat().st_mtime_ns:
        return 0
    text = src_path.read_text(encoding='utf-8')
    stage = 'frag' if name.startswith('ps_') else 'vert'
    result = _OPT_MODULE.optimise(text, _PASSES, stage, name[3:19])
    with out_path.open('w', encoding='utf-8', newline='\n') as stream:
        stream.write(result)
    return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--src', type=Path, default=ROOT / 'out/shader-deko3d/glsl')
    parser.add_argument('--glsl-out', type=Path, default=ROOT / 'out/shader-deko3d/glsl_opt')
    parser.add_argument('--package-out', type=Path, default=ROOT / 'out/shader-deko3d-opt')
    parser.add_argument('--jobs', type=int, default=max(1, min(6, (os.cpu_count() or 2))))
    parser.add_argument('--level', type=int, default=3)
    parser.add_argument('--expected-count', type=int, default=13964)
    args = parser.parse_args()

    sys.path.insert(0, str(TOOLS))
    import deko3d_glsl_opt as opt

    args.glsl_out.mkdir(parents=True, exist_ok=True)
    args.package_out.mkdir(parents=True, exist_ok=True)
    names = sorted(n for n in os.listdir(args.src) if SHADER_PAT.fullmatch(n))
    if len(names) != args.expected_count:
        raise SystemExit(f'Expected {args.expected_count} GLSL shaders in {args.src}, found {len(names)}')

    t0 = time.monotonic()
    done = 0
    written = 0
    with Pool(args.jobs, initializer=_init_worker, initargs=(str(args.src), str(args.glsl_out), opt.DEFAULT)) as pool:
        for changed in pool.imap_unordered(_optimize_one, names, chunksize=32):
            done += 1
            written += changed
            if done % 2000 == 0 or done == len(names):
                print(f'Optimized {done}/{len(names)} ({written} updated) in {time.monotonic() - t0:.1f}s', flush=True)

    package = args.package_out / 'deko3d_glsl.bin'
    if written > 0 or not package.is_file():
        subprocess.run(
            [sys.executable, str(PACKER), '--glsl', str(args.glsl_out), '--out', str(args.package_out),
             '--level', str(args.level)],
            cwd=ROOT, check=True,
        )
    with package.open('rb') as stream:
        magic, version, count = struct.unpack('<4sII', stream.read(12))
    if magic != b'BDKG' or version != 1 or count != args.expected_count:
        raise SystemExit(f'Invalid optimized BDKG package at {package}')
    print(f'Verified optimized package: {package} ({count} shaders, {package.stat().st_size // (1024 * 1024)} MiB)')


if __name__ == '__main__':
    main()
