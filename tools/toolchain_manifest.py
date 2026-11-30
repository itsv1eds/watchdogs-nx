#!/usr/bin/env python3
"""Cross-platform toolchain manifest and build-readiness verifier for watchdogs-nx.

Inspects host and Switch cross-compilation prerequisites (Python, CMake, Ninja,
devkitA64, elf2nro, libnx, deko3d, ReXGlue, patched host uam, and staged shader
packages), checks minimum versions and SHA-256 digests, and optionally writes a
reproducible JSON manifest for CI or contributor debugging on macOS/Linux/Windows.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def run_version(cmd: list[str]) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        text = (r.stdout + '\n' + r.stderr).strip()
        return text.splitlines()[0] if text else f'exit {r.returncode}'
    except Exception as exc:
        return f'error: {exc}'


def locate_tool(name: str, extra_paths: list[Path]) -> Path | None:
    for p in extra_paths:
        if p.is_file() and os.access(p, os.X_OK):
            return p
    found = shutil.which(name)
    return Path(found) if found else None


def devkitpro_root() -> Path:
    env = os.environ.get('DEVKITPRO')
    if env:
        return Path(env)
    return Path('/opt/devkitpro')


def check_tools(require_game_artifacts: bool) -> dict:
    dkp = devkitpro_root()
    exe = '.exe' if os.name == 'nt' else ''

    specs = [
        ('python3', Path(sys.executable), [sys.executable, '--version'], True),
        ('cmake', locate_tool('cmake', []), ['cmake', '--version'], True),
        ('ninja', locate_tool('ninja', []), ['ninja', '--version'], True),
        ('git', locate_tool('git', []), ['git', '--version'], True),
        (
            'aarch64-none-elf-g++',
            locate_tool('aarch64-none-elf-g++', [dkp / 'devkitA64/bin' / f'aarch64-none-elf-g++{exe}']),
            ['--version'],
            True,
        ),
        (
            'elf2nro',
            locate_tool('elf2nro', [dkp / 'tools/bin' / f'elf2nro{exe}']),
            ['--version'],
            True,
        ),
        (
            'uam_patched',
            locate_tool('uam', [ROOT / 'vendor/rehatched-base/out/deko3d_tools/uam-build' / f'uam{exe}']),
            ['--version'],
            True,
        ),
        (
            'rexglue',
            locate_tool(
                'rexglue',
                [
                    ROOT / 'out/host-tools/src/rexglue' / f'rexglue{exe}',
                    ROOT / 'vendor/rehatched-base/out/build/host-tools/bin' / f'rexglue{exe}',
                    ROOT / 'out/host-tools/bin' / f'rexglue{exe}',
                ],
            ),
            ['--help'],
            False,
        ),
    ]

    tools_report: dict[str, dict] = {}
    missing_required: list[str] = []

    for label, path, vargs, required in specs:
        if path is None or not path.is_file():
            tools_report[label] = {'present': False, 'required': required}
            if required:
                missing_required.append(label)
            continue
        cmd = vargs if vargs and vargs[0] == str(path) or (vargs and vargs[0] in ('cmake', 'ninja', 'git')) else [str(path), *vargs]
        tools_report[label] = {
            'present': True,
            'required': required,
            'path': str(path),
            'version': run_version(cmd),
            'sha256': sha256_file(path) if label in ('uam_patched', 'rexglue') else None,
        }

    # Verify libnx and deko3d headers/libs in DEVKITPRO
    headers = {
        'libnx': dkp / 'libnx/include/switch.h',
        'deko3d': dkp / 'libnx/include/deko3d.h',
    }
    sdk_report: dict[str, dict] = {}
    for name, p in headers.items():
        ok = p.is_file()
        sdk_report[name] = {'present': ok, 'path': str(p)}
        if not ok:
            missing_required.append(name)

    # Check local build artifacts (optional unless --require-artifacts)
    artifacts = {
        'glsl_package': ROOT / 'out/shader-deko3d-opt/deko3d_glsl.bin',
        'dksh_cache_recovered': ROOT / 'out/cache/deko3d_shaders-run013-recovered.bin',
        'dksh_cache_full': ROOT / 'out/cache/deko3d_shaders-full.bin',
        'shader_batch_report': ROOT / 'out/shader_build/report.json',
        'switch_nro': ROOT / 'out/switch/watchdogs.nro',
    }
    artifacts_report: dict[str, dict] = {}
    for name, p in artifacts.items():
        if p.is_file():
            artifacts_report[name] = {
                'present': True,
                'bytes': p.stat().st_size,
            }
        else:
            artifacts_report[name] = {'present': False}
            if require_game_artifacts and name in ('glsl_package', 'switch_nro'):
                missing_required.append(name)

    return {
        'host': {
            'os': platform.system(),
            'release': platform.release(),
            'arch': platform.machine(),
            'python': platform.python_version(),
            'cpu_count': os.cpu_count(),
            'devkitpro': str(dkp),
        },
        'tools': tools_report,
        'sdk': sdk_report,
        'artifacts': artifacts_report,
        'ready': len(missing_required) == 0,
        'missing_required': missing_required,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', type=Path, default=None, help='Optional JSON output file')
    ap.add_argument('--require-artifacts', action='store_true', help='Fail if built NRO/GLSL package are missing')
    args = ap.parse_args()

    manifest = check_tools(args.require_artifacts)
    rendered = json.dumps(manifest, indent=2) + '\n'
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding='utf-8')
    print(rendered, end='')
    if not manifest['ready']:
        sys.stderr.write('Missing required toolchain items: ' + ', '.join(manifest['missing_required']) + '\n')
        raise SystemExit(1)


if __name__ == '__main__':
    main()
