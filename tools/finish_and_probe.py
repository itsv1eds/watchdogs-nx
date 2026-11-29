#!/usr/bin/env python3
import argparse
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def process_command(pid):
    result = subprocess.run(['ps', '-p', str(pid), '-o', 'command='],
                            capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else None


def run(command, log_name):
    log = ROOT / 'out/logs' / log_name
    with log.open('w') as stream:
        result = subprocess.run(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
    if result.returncode:
        print(log.read_text(errors='replace')[-4000:], flush=True)
        raise SystemExit(result.returncode)
    print('Completed:', log_name, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--wait-pid', type=int)
    parser.add_argument('--emulator', type=Path)
    parser.add_argument('--seconds', type=int, default=120)
    parser.add_argument('--capture-interval', type=int, default=20)
    parser.add_argument('--capture-max', type=int, default=30)
    args = parser.parse_args()
    if args.wait_pid:
        command = process_command(args.wait_pid)
        if command is not None and ('ninja' not in command or 'watchdogs' not in command):
            raise SystemExit('The wait PID does not belong to the Watch Dogs build')
        if command is not None:
            print('Waiting for the existing build PID', args.wait_pid, flush=True)
            while process_command(args.wait_pid) == command:
                time.sleep(5)
    run(['cmake', '--build', 'out/switch', '--target', 'watchdogs', '-j2'],
        'build-watchdogs-followup.log')
    run([sys.executable, 'tools/stage_runtime.py',
         '--capture-interval', str(args.capture_interval), '--capture-max', str(args.capture_max)],
        'stage-complete.log')
    command = [sys.executable, 'tools/run_stable_emulator.py',
               str(ROOT / 'out/emulator/profile/sdcard/switch/watchdogs-nx/watchdogs.nro'),
               '--seconds', str(args.seconds)]
    if args.emulator:
        command.extend(['--emulator', str(args.emulator.resolve())])
    run(command, 'watchdogs-first-run.log')
    print('Build and bounded emulator run finished; gameplay remains unverified', flush=True)


if __name__ == '__main__':
    main()
