#!/usr/bin/env python3
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def clone(source, destination):
    if destination.exists():
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['cp', '-cR', str(source), str(destination)], check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--assets-only', action='store_true')
    parser.add_argument('--console', action='store_true',
                        help='Stage a clean Nintendo Switch SD card folder under out/console-ready/switch/watchdogs-nx')
    parser.add_argument('--include-assets', action='store_true',
                        help='With --console, also clone game_root/ into the console staging directory')
    parser.add_argument('--diagnostic', action='store_true',
                        help='Stage separately with renderer logs, GPU timing and CPU stack sampling')
    parser.add_argument('--shader-cache', type=Path,
                        help='Validated BDKC cache to copy alongside the NRO (game-derived, local only)')
    parser.add_argument('--capture-interval', type=int, default=20)
    parser.add_argument('--capture-max', type=int, default=30)
    args = parser.parse_args()
    destination = (ROOT / 'out/console-ready/switch/watchdogs-nx' if args.console
                   else ROOT / 'out/emulator/profile/sdcard/switch/watchdogs-nx')
    if args.diagnostic:
        if not args.console:
            parser.error('--diagnostic requires --console; emulator profiling uses different clocks')
        destination = ROOT / 'out/console-diagnostic/switch/watchdogs-nx'
    cache = args.shader_cache
    if cache is not None:
        with cache.open('rb') as stream:
            magic, version, tag = struct.unpack('<4sI16s', stream.read(24))
        if magic != b'BDKC' or version != 1 or tag != b'uam110-sw8-bnx4\0':
            raise SystemExit('Shader cache does not match this runtime compiler')
    assets = ROOT / 'out/game_base'
    expected = json.loads((ROOT / 'app/watchdogs_d3d_map.json').read_text())['game_xex_sha256']
    if not args.console or args.include_assets:
        if hashlib.sha256((assets / 'game.xex').read_bytes()).hexdigest() != expected:
            raise SystemExit('Game executable does not match the compiled base version')
    opt_package = ROOT / 'out/shader-deko3d-opt/deko3d_glsl.bin'
    package = opt_package if opt_package.is_file() else ROOT / 'out/shader-deko3d/deko3d_glsl.bin'
    with package.open('rb') as stream:
        magic, version, count = struct.unpack('<4sII', stream.read(12))
    if magic != b'BDKG' or version != 1 or count != 13964:
        raise SystemExit('The complete shader package is missing')
    destination.mkdir(parents=True, exist_ok=True)
    if not args.console or args.include_assets:
        clone(assets, destination / 'game_root')
    dest_pkg = destination / package.name
    if dest_pkg.exists():
        dest_pkg.unlink()
    clone(package, dest_pkg)
    shutil.copy2(ROOT / 'app/watchdogs.toml', destination / 'watchdogs.toml')
    if args.diagnostic:
        config = destination / 'watchdogs.toml'
        text = config.read_text().replace('log_level = "off"', 'log_level = "info"')
        text = text.replace('switch_profile_stacks = false', 'switch_profile_stacks = true')
        config.write_text(text + '\nrenut_gpu_profile = 10.0\nbanjo_renut_diag_gpu_shaders = true\nwatchdogs_log_shader_misses = true\n')
    if cache is not None:
        shutil.copy2(cache, destination / 'deko3d_shaders.bin')
    if not args.console:
        with (destination / 'watchdogs.toml').open('a') as stream:
            stream.write(f'\nnfsmw_captura_cada_s = {args.capture_interval}\nnfsmw_captura_max = {args.capture_max}\n')
    if not args.assets_only:
        nro = ROOT / 'out/switch/watchdogs.nro'
        with nro.open('rb') as stream:
            stream.seek(16)
            if stream.read(4) != b'NRO0':
                raise SystemExit('Invalid NRO')
        shutil.copy2(nro, destination / 'watchdogs.nro')
    report = {'folder': str(destination), 'console': args.console,
              'diagnostic': args.diagnostic,
              'shader_cache_staged': cache is not None,
              'assets_staged': (not args.console) or args.include_assets,
              'shader_package': str(package.relative_to(ROOT)),
              'shaders': count, 'nro_staged': not args.assets_only,
              'gameplay_verified': False, 'tu4_applied': False}
    if not args.console:
        (ROOT / 'out/staging-report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
