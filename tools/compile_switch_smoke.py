#!/usr/bin/env python3
"""Compile representative generated PPC units with the real Switch toolchain.

Uses the configured production includes/ABI, but disables optimization and PCH
for a bounded syntax/lowering check. Does not link or claim a runnable game.
"""
import argparse
import concurrent.futures
import json
from pathlib import Path
import shlex
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--count', type=int, default=3)
    ap.add_argument('--jobs', type=int, default=2)
    ap.add_argument('--file', action='append', default=[])
    args = ap.parse_args()
    commands = json.loads((ROOT / 'out/switch/compile_commands.json').read_text())
    candidates = sorted((c for c in commands if Path(c['file']).name.startswith('watchdogs_recomp.')
                         and c['file'].endswith('.cpp')), key=lambda c: c['file'])
    if args.file:
        chosen = [c for c in candidates if Path(c['file']).name in args.file]
        missing = set(args.file) - {Path(c['file']).name for c in chosen}
        if missing:
            ap.error('Unknown translation units: ' + ', '.join(sorted(missing)))
    else:
        assert len(candidates) >= args.count > 1
        chosen = [candidates[i * (len(candidates) - 1) // (args.count - 1)] for i in range(args.count)]
    dest = ROOT / 'out/switch-smoke'
    dest.mkdir(exist_ok=True)

    def one(entry):
        original = entry.get('arguments') or shlex.split(entry['command'])
        command = []
        skip = False
        for token in original:
            if skip:
                skip = False
                continue
            if token in ('-o', '-include', '-MF', '-MT', '-MQ'):
                skip = True
                continue
            if token in ('-MD', '-MMD', '-MP', '-Winvalid-pch') or token.startswith('-O'):
                continue
            command.append(token)
        name = Path(entry['file']).name
        command += ['-O0', '-o', str(dest / (name + '.o'))]
        started = time.monotonic()
        result = subprocess.run(command, cwd=entry['directory'], capture_output=True, text=True)
        (dest / (name + '.log')).write_text(result.stdout + result.stderr)
        return {'file': entry['file'], 'returncode': result.returncode,
                'seconds': round(time.monotonic() - started, 2)}

    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        results = list(pool.map(one, chosen))
    report = {'available_translation_units': len(candidates), 'tested': results,
              'linked': False, 'gameplay_tested': False}
    report_name = 'report-selected.json' if args.file else 'report.json'
    (dest / report_name).write_text(json.dumps(report, indent=2) + '\n')
    for result in results:
        print(result, flush=True)
    if any(r['returncode'] for r in results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
