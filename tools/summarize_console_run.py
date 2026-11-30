#!/usr/bin/env python3
"""Summarize a saved hardware run without printing megabytes of logs.

Game-derived caches and the resulting report stay under out/.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import statistics
import struct


def distribution(values):
    return ({'count': len(values), 'min': min(values),
             'median': statistics.median(values), 'max': max(values)} if values else None)


def cache_keys(path):
    data = path.read_bytes()
    if len(data) < 24 or struct.unpack_from('<4sI16s', data) != (
            b'BDKC', 1, b'uam110-sw8-bnx4\0'):
        raise ValueError('Cache header/compiler tag does not match this runtime')
    keys, at = set(), 24
    while at < len(data):
        if at + 12 > len(data):
            raise ValueError('Truncated cache record header')
        key, size = struct.unpack_from('<QI', data, at)
        at += 12
        if size < 64 or at + size > len(data) or data[at:at + 4] != b'DKSH':
            raise ValueError('Invalid or truncated DKSH cache record')
        keys.add(key)
        at += size
    return keys


def summarize(folder, cache=None):
    logs = '\n'.join(p.read_text(errors='replace') for p in sorted(folder.glob('watchdogs_*.log')))
    deko = (folder / 'deko3d.log').read_text(errors='replace')
    perf = folder / 'rex_profile.log'
    perf = perf.read_text(errors='replace') if perf.is_file() else ''
    rows = re.findall(r'game frames \(([\d.]+) fps\), render thread busy ([\d.]+) ms a frame.*?GPU ([\d.]+) ms', logs)
    failed = re.findall(r'uam failed for (\S+) \(variant ([a-fA-F0-9]+)', deko)
    failed_keys = {int(key, 16) for _, key in failed}
    errors = Counter()
    for line in logs.splitlines():
        if '[error]' in line:
            message = re.sub(r'^.*?\[t\d+\] ', '', line)
            errors[re.sub(r'0x[0-9a-fA-F]+', '<hex>', message)] += 1
    fps = [float(row[0]) for row in rows]
    result = {
        'renderer_fps': distribution(fps),
        'renderer_fps_below_15': distribution([v for v in fps if 0 < v < 15]),
        'render_thread_ms': distribution([float(row[1]) for row in rows]),
        'gpu_ms': distribution([float(row[2]) for row in rows]),
        'failed_shader_events': len(failed),
        'failed_shader_keys': [f'{key:016X}' for key in sorted(failed_keys)],
        'failed_shader_events_by_name': dict(Counter(name for name, _ in failed)),
        'surface_overrides_at_least': max(map(int, re.findall(
            r'\[renut\] surface [^\n]*\((\d+) so far\)', logs)), default=0),
        'stack_sampling_active': 'Stack sampling: active' in perf,
        'readback_samples': dict(Counter(re.findall(r'resolve readback \d+: (\S+)', logs))),
        'error_categories': dict(Counter(re.findall(r'\[error\] \[(\w+)\]', logs))),
        'most_common_errors': dict(errors.most_common(8)),
        'note': 'Mixed scenes/clocks; distributions are diagnostics, not controlled benchmarks.',
    }
    if cache is not None:
        keys = cache_keys(cache)
        result['cache_variants'] = len(keys)
        result['failed_keys_missing_from_cache'] = [f'{key:016X}' for key in sorted(failed_keys - keys)]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--cache', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    text = json.dumps(summarize(args.folder, args.cache), indent=2) + '\n'
    if args.output:
        args.output.write_text(text)
    print(text, end='')


if __name__ == '__main__':
    main()
