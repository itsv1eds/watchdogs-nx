#!/usr/bin/env python3
"""Build and verify the local Watch Dogs deko3d GLSL package in resumable batches."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'vendor/rehatched-base'
XENOS = BASE / 'app/thirdparty/reblue-XenosRecomp'
TRANSLATOR = ROOT / 'out/shader-tools/XenosRecomp/XenosRecomp'
COMMON = XENOS / 'XenosRecomp/shader_common.h'
CROSS = BASE / 'out/deko3d_tools/spirv-cross-build/spirv-cross'
CONVERTER = BASE / 'tools/deko3d_shaders.py'
PACKER = BASE / 'tools/deko3d_shader_package.py'
SHADER_NAME = re.compile(r'(ps|vs)_([0-9a-fA-F]{16})\.bin')
METADATA_ENTRY = re.compile(rb'^\s*\{ 0x([0-9A-F]+),', re.M)
PACKAGE_HEADER = struct.Struct('<4s7I')
PACKAGE_ENTRY = struct.Struct('<Q12I')


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path, content):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(content, indent=2) + '\n')
    temp.replace(path)


def inventory(source, count):
    shaders = {}
    digest = hashlib.sha256()
    for path in sorted(source.iterdir()):
        match = SHADER_NAME.fullmatch(path.name)
        if not match or not path.is_file():
            raise ValueError(f'Unexpected shader container path: {path}')
        stage, shader_hash = match.groups()
        stem = f'{stage}_{shader_hash.upper()}'
        if stem in shaders:
            raise ValueError(f'Duplicate shader: {stem}')
        shaders[stem] = path
        digest.update(stem.encode() + bytes.fromhex(sha256(path)))
    if len(shaders) != count:
        raise ValueError(f'Expected {count} source containers, found {len(shaders)}')
    return shaders, digest.hexdigest()


def metadata_hashes(path):
    text = path.read_bytes()
    entries, separator, _ = text.partition(b'ShaderVertexInput g_shaderVertexInputs[]')
    hashes = [int(value, 16) for value in METADATA_ENTRY.findall(entries)]
    if (not separator or hashes != sorted(set(hashes)) or
            f'const size_t g_shaderCacheEntryCount = {len(hashes)};'.encode() not in text or
            b'extern const uint32_t g_shaderCacheLayout = 7;' not in text):
        raise ValueError(f'Invalid layout-7 shader metadata: {path}')
    return set(hashes)


def to_hashes(stems):
    return {int(stem[3:], 16) for stem in stems}


def valid_spirv(path):
    try:
        with path.open('rb') as stream:
            header = stream.read(20)
            size = os.fstat(stream.fileno()).st_size
        if size < 24 or size % 4 or len(header) != 20:
            return False
        magic, version, _, bound, schema = struct.unpack('<5I', header)
        return magic == 0x07230203 and version == 0x10000 and 0 < bound <= 0x3FFFFF and schema == 0
    except FileNotFoundError:
        return False


def valid_glsl(path, spv):
    try:
        with path.open('rb') as stream:
            return (stream.read(9) == b'#version ' and
                    os.fstat(stream.fileno()).st_mtime_ns >= spv.stat().st_mtime_ns)
    except FileNotFoundError:
        return False


def run_logged(command, log, lock, env=None):
    with log.open('ab') as stream:
        return subprocess.run(command, cwd=ROOT, env=env, stdout=stream,
                              stderr=subprocess.STDOUT, pass_fds=(lock.fileno(),)).returncode


def build_batch(index, containers, out, env, lock):
    batch = out / 'batches' / f'{index:04d}'
    batch.mkdir(parents=True, exist_ok=True)
    spirv = batch / 'spirv'
    reflection = batch / 'reflection.cpp'
    log = batch / 'build.log'
    expected = to_hashes(containers)
    ready = {stem for stem in containers if valid_spirv(spirv / f'{stem}.spv') and
             not (spirv / f'{stem}.fail').exists()}
    shader_env = dict(env, BANJO_DEKO3D_ONLY='1', BANJO_DEKO3D_SPIRV_DIR=str(spirv))
    errors = []
    if (len(ready) != len(containers) or not (spirv / '.deko3d-profile').is_file() or
            not reflection.is_file() or metadata_hashes(reflection) != expected):
        with TemporaryDirectory(prefix='input-', dir=batch) as scratch:
            staged = Path(scratch)
            for path in containers.values():
                (staged / path.name).symlink_to(path)
            if run_logged([TRANSLATOR, staged, reflection, COMMON], log, lock, shader_env):
                errors.append('XenosRecomp')
        ready = {stem for stem in containers if valid_spirv(spirv / f'{stem}.spv') and
                 not (spirv / f'{stem}.fail').exists()}
    if not reflection.is_file() or metadata_hashes(reflection) != expected:
        errors.append('batch reflection')
    glsl = out / 'glsl'
    missing = sorted(stem for stem in ready if
                     not valid_glsl(glsl / f'{stem}.glsl', spirv / f'{stem}.spv'))
    if missing:
        with TemporaryDirectory(prefix='convert-', dir=batch) as scratch:
            staged = Path(scratch, 'spv')
            staged.mkdir()
            for stem in missing:
                (staged / f'{stem}.spv').symlink_to(spirv / f'{stem}.spv')
            if run_logged([sys.executable, CONVERTER, '--spirv', staged, '--out', scratch,
                           '--jobs', '1', '--no-uam'], log, lock):
                errors.append('GLSL converter')
            for stem in missing:
                result = Path(scratch, 'glsl', f'{stem}.glsl')
                if valid_glsl(result, spirv / f'{stem}.spv'):
                    result.replace(glsl / result.name)
    glsl_missing = sorted(stem for stem in ready if
                          not valid_glsl(glsl / f'{stem}.glsl', spirv / f'{stem}.spv'))
    return {'batch': index, 'total': len(containers), 'spirv': len(ready),
            'glsl': len(ready) - len(glsl_missing), 'failed_spirv': sorted(containers.keys() - ready),
            'failed_glsl': glsl_missing, 'errors': errors}


def verify_package(path, shaders, glsl):
    expected = sorted((int(stem[3:], 16), 4 if stem.startswith('ps_') else 0, stem)
                      for stem in shaders)
    total = path.stat().st_size
    with path.open('rb') as stream:
        magic, version, count, dictionary, table, data, zero1, zero2 = PACKAGE_HEADER.unpack(
            stream.read(PACKAGE_HEADER.size))
        if (magic != b'BDKG' or version != 1 or count != len(expected) or zero1 or zero2 or
                not (PACKAGE_HEADER.size + dictionary <= table and
                     table + PACKAGE_ENTRY.size * count <= data < total)):
            raise ValueError(f'Invalid GLSL package header: {path}')
        stream.seek(table)
        for shader_hash, stage, stem in expected:
            entry = PACKAGE_ENTRY.unpack(stream.read(PACKAGE_ENTRY.size))
            actual, offset, compressed, size, actual_stage = entry[:5]
            if (actual != shader_hash or stage != actual_stage or
                    size != (glsl / f'{stem}.glsl').stat().st_size or
                    not compressed or data + offset + compressed > total):
                raise ValueError(f'Invalid GLSL package entry: {stem}')


def verify_frontend(out, source, reference, env, lock):
    output = out / 'reflection.cpp'
    if not output.is_file() or sha256(output) != sha256(reference):
        staged = out / 'reflection.cpp.pending'
        if run_logged([TRANSLATOR, source, staged, COMMON], out / 'reflection.log', lock,
                      dict(env, BANJO_HLSL_DUMP_ONLY='1')):
            raise ValueError('Full shader frontend failed. See reflection.log.')
        if sha256(staged) != sha256(reference):
            raise ValueError('New full shader reflection differs from the reference. Kept reflection.cpp.pending.')
        staged.replace(output)


def build(args, out, lock):
    if not shutil.which('zstd'):
        raise ValueError('zstd is required by the GLSL packer')
    shaders, digest = inventory(args.source, args.expected_count)
    if metadata_hashes(args.reference) != to_hashes(shaders) or len(to_hashes(shaders)) != len(shaders):
        raise ValueError('Source container hashes do not match the reference reflection')
    tools = [TRANSLATOR, COMMON, CROSS, CONVERTER, CONVERTER.with_name('deko3d_glsl.py'), PACKER]
    tools += sorted((XENOS / 'thirdparty/dxc-bin/lib').glob('*/*dxcompiler*'))
    profile = {'version': 1, 'batch_size': args.batch_size, 'level': 3, 'sources_sha256': digest,
               'reference_sha256': sha256(args.reference), 'count': len(shaders),
               'tool_sha256': {str(path.relative_to(ROOT)): sha256(path) for path in tools}}
    manifest = out / 'profile.json'
    if manifest.exists():
        if json.loads(manifest.read_text()) != profile:
            raise ValueError('Build profile changed. Use another --out directory to preserve the previous cache.')
    else:
        if any(path.name != '.lock' for path in out.iterdir()):
            raise ValueError('Output contains files without a build profile. Use another --out directory.')
        write_json(manifest, profile)
    (out / 'glsl').mkdir(exist_ok=True)
    env = {name: value for name, value in os.environ.items()
           if not name.startswith(('BANJO_', 'XENOS_RECOMP_', 'DYLD_', 'LD_'))}
    verify_frontend(out, args.source, args.reference, env, lock)
    items = list(shaders.items())
    statuses = {}
    stage = 'converting'

    def report():
        total_spv = sum(entry['spirv'] for entry in statuses.values())
        total_glsl = sum(entry['glsl'] for entry in statuses.values())
        write_json(out / 'progress.json', {'stage': stage, 'expected': len(shaders),
                                           'spirv': total_spv, 'glsl': total_glsl,
                                           'batches': list(statuses.values())})
        return total_spv, total_glsl

    def build_one(offset):
        return build_batch(offset // args.batch_size + 1,
                           dict(items[offset:offset + args.batch_size]), out, env, lock)

    report()
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for status in pool.map(build_one, range(0, len(items), args.batch_size)):
            statuses[status['batch']] = status
            spv_count, glsl_count = report()
            print(f"Batch {status['batch']:04d}: {spv_count}/{len(shaders)} SPIR-V, "
                  f"{glsl_count}/{len(shaders)} GLSL", flush=True)
    if (glsl_count != len(shaders) or any(entry['errors'] for entry in statuses.values())):
        stage = 'failed'
        report()
        raise ValueError(f'Incomplete shader results. See {out / "progress.json"} and batch build logs.')

    glsl = out / 'glsl'
    expected_glsl = {f'{stem}.glsl' for stem in shaders}
    if {p.name for p in glsl.glob('*.glsl')} != expected_glsl:
        raise ValueError('GLSL output has unexpected paths')
    stage = 'packaging'
    report()
    package = out / 'deko3d_glsl.bin'
    if (not package.is_file() or not (out / 'deko3d_glsl_switch.cpp').is_file() or
            any(p.stat().st_mtime_ns > package.stat().st_mtime_ns for p in glsl.glob('*.glsl'))):
        if run_logged([sys.executable, PACKER, '--glsl', glsl, '--out', out, '--level', str(profile['level'])],
                      out / 'package.log', lock, env):
            raise ValueError('GLSL package build failed. See package.log.')
    verify_package(package, shaders, glsl)
    stage = 'complete'
    report()
    print(f'{len(shaders)} verified BDKG package entries at {package}', flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--source', type=Path, default=ROOT / 'out/assets/shader_containers')
    cli.add_argument('--reference', type=Path, default=ROOT / 'out/shader-full/reflection.cpp')
    cli.add_argument('--out', type=Path, default=ROOT / 'out/shader-deko3d')
    cli.add_argument('--expected-count', type=int, default=13964)
    cli.add_argument('--batch-size', type=int, default=128)
    cli.add_argument('--jobs', type=int, choices=(1, 2), default=1)
    args = cli.parse_args()
    if args.batch_size <= 0 or args.expected_count <= 0:
        cli.error('batch size and expected count must be positive')
    args.source = args.source.resolve()
    args.reference = args.reference.resolve()
    out = args.out.resolve()
    if args.source == out or args.source in out.parents:
        cli.error('output must be outside the source directory')
    out.mkdir(parents=True, exist_ok=True)
    try:
        with (out / '.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            build(args, out, lock)
    except (OSError, ValueError) as error:
        print(f'Shader build failed: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
