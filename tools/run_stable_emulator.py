#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import signal
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def gpu_fence_stall_seconds(path, before):
    if not path.is_file() or digest(path) == before:
        return 0
    return max((int(value) for value in re.findall(
        r'a fence has not signalled after (\d+) s', path.read_text(errors='replace'))), default=0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('nro', type=Path)
    ap.add_argument('--seconds', type=int, default=60)
    ap.add_argument('--emulator', type=Path)
    args = ap.parse_args()
    nro = args.nro.resolve()
    emulator = (args.emulator.resolve() if args.emulator else
                ROOT / 'out/emulator/Ryujinx.app/Contents/MacOS/Ryujinx')
    profile = ROOT / 'out/emulator/profile'
    user_config = Path.home() / 'Library/Application Support/Ryujinx/Config.json'
    if not nro.is_file() or not emulator.is_file():
        ap.error('NRO or the separately installed stable emulator is missing')
    if not (profile / 'system/prod.keys').is_file():
        ap.error('The isolated emulator profile has no prod.keys')
    before = digest(user_config)
    crash_logs = [profile / 'sdcard/switch/rex_crash.log', nro.parent / 'logs/rex/rex_crash.log']
    crash_before = [digest(path) for path in crash_logs]
    graphics_log = nro.parent / 'deko3d.log'
    graphics_before = digest(graphics_log)
    log = ROOT / 'out/logs/ryujinx-stable-latest.log'
    log.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    timed_out = False
    with log.open('w') as stream:
        process = subprocess.Popen([str(emulator), '-r', str(profile), str(nro)],
                                   stdout=stream, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        try:
            code = process.wait(timeout=args.seconds)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            timed_out = True
            os.killpg(process.pid, signal.SIGTERM)
            try:
                code = process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                code = process.wait()
    output = log.read_text(errors='replace')
    fence_stall = gpu_fence_stall_seconds(graphics_log, graphics_before)
    report = {'nro': str(nro), 'emulator': str(emulator),
              'emulator_sha256': digest(emulator), 'seconds': round(time.monotonic() - started, 2),
              'returncode': code, 'stopped_by_runner': timed_out,
              'stable_1_3_3_confirmed': bool(re.search(r'Ryujinx Version: 1\.3\.3(?:\s|$|\+)', output)) and 'Canary Version:' not in output,
              'isolated_profile_confirmed': 'Launch Mode: Custom Path' in output,
              'user_configuration_unchanged': digest(user_config) == before,
              'application_loaded': 'Loader Start: Application Loaded:' in output,
              'host_shader_exception': 'KeyNotFoundException' in output and 'Ryujinx.Graphics.Shader' in output,
              'host_gpu_device_lost': 'VK_ERROR_DEVICE_LOST' in output or 'ErrorDeviceLost' in output,
              'host_unhandled_exception': 'Unhandled exception' in output,
              'guest_broke_execution': 'GuestBrokeExecutionException' in output,
              'guest_crash_log_changed': any(digest(path) != previous for path, previous in zip(crash_logs, crash_before)),
              'guest_gpu_fence_stall_max_seconds': fence_stall,
              'guest_gpu_fence_stall': fence_stall >= 32,
              'invalid_memory_access': 'Invalid memory access' in output,
              'rendering_verified': False, 'gameplay_verified': False}
    (log.parent / 'ryujinx-stable-latest.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    if (not report['user_configuration_unchanged'] or not report['stable_1_3_3_confirmed'] or
            not report['isolated_profile_confirmed'] or not report['application_loaded']):
        raise SystemExit(1)
    if any(report[key] for key in ('host_gpu_device_lost', 'host_unhandled_exception',
                                  'host_shader_exception', 'guest_broke_execution',
                                  'guest_crash_log_changed', 'invalid_memory_access',
                                  'guest_gpu_fence_stall')):
        raise SystemExit(1)
    if code and not timed_out:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
