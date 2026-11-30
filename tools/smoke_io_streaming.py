#!/usr/bin/env python3
"""Lightweight I/O streaming & memory pressure smoke analyzer for Watch Dogs NX logs.

Parses Switch/emulator logs (watchdogs_*.log, rex_profile.log, deko3d.log) and
reports filesystem read pressure, archive throughput, range-cache hits, physical
heap allocation failures, and deko3d memory/descriptor growth in one compact JSON.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re

RANGE_HIT_RE = re.compile(r'range cache.*?(\d+(?:\.\d+)?)\s*%|served\s+(\d+(?:\.\d+)?)\s*MiB', re.I)
ALLOC_FAIL_RE = re.compile(r'BaseHeap::Alloc failed to find contiguous range.*?(?:request\s+(\d+)\s+bytes)?')
NVMAP_RE = re.compile(r'NvMap new\s+(\d+(?:\.\d+)?)\s+uncached\s+\((\d+(?:\.\d+)?)\s+MB/s\)')
DCACHE_RE = re.compile(r'armDCacheClean\s+(\d+(?:\.\d+)?)\s+\((\d+(?:\.\d+)?)\s+MB/s\)')
ARCHIVE_RE = re.compile(r'([A-Za-z0-9_./\\-]+\.(?:dat|fat|bik|pck|bnk|xex))', re.I)
GPU_GROW_RE = re.compile(r'GPU region: grown to (\d+) MB for ([^(\n]+)')
SHADER_MISS_RE = re.compile(r'shader cache miss key ([0-9A-Fa-f]{16})')
READBACK_RE = re.compile(r'grid resolve readback \d+: (\d+x\d+).*?fmt (\d+)')


def analyze_dir(log_dir: Path) -> dict:
    archive_refs = Counter()
    gpu_growth_mb = 0
    gpu_growth_reasons = Counter()
    alloc_failures = 0
    alloc_sizes = Counter()
    nvmap_peak_mbs = 0.0
    dcache_peak_mbs = 0.0
    shader_misses: set[str] = set()
    grid_readbacks = Counter()
    fs_errors = Counter()

    for p in sorted(log_dir.glob('*.log')):
        try:
            text = p.read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        for line in text.splitlines():
            if 'BaseHeap::Alloc failed' in line:
                alloc_failures += 1
                m = ALLOC_FAIL_RE.search(line)
                if m and m.group(1):
                    alloc_sizes[int(m.group(1))] += 1
            if 'NvMap new' in line:
                m = NVMAP_RE.search(line)
                if m:
                    nvmap_peak_mbs = max(nvmap_peak_mbs, float(m.group(2)))
            if 'armDCacheClean' in line:
                m = DCACHE_RE.search(line)
                if m:
                    dcache_peak_mbs = max(dcache_peak_mbs, float(m.group(2)))
            if 'GPU region: grown to' in line:
                m = GPU_GROW_RE.search(line)
                if m:
                    gpu_growth_mb = max(gpu_growth_mb, int(m.group(1)))
                    gpu_growth_reasons[m.group(2).strip()] += 1
            if 'shader cache miss key' in line:
                m = SHADER_MISS_RE.search(line)
                if m:
                    shader_misses.add(m.group(1).upper())
            if 'grid resolve readback' in line:
                m = READBACK_RE.search(line)
                if m:
                    grid_readbacks[f'{m.group(1)}_fmt{m.group(2)}'] += 1
            if '[fs]' in line and ('failed' in line.lower() or 'error' in line.lower()):
                fs_errors[line.strip()[-120:]] += 1
            if '.dat' in line or '.fat' in line or '.bik' in line or '.pck' in line:
                for m in ARCHIVE_RE.finditer(line):
                    archive_refs[Path(m.group(1)).name.lower()] += 1

    return {
        'log_dir': str(log_dir),
        'gpu_region_peak_mb': gpu_growth_mb,
        'gpu_growth_reasons': dict(gpu_growth_reasons.most_common(10)),
        'physical_alloc_failures': alloc_failures,
        'physical_alloc_failure_sizes': dict(alloc_sizes.most_common(10)),
        'nvmap_uncached_peak_mbs': round(nvmap_peak_mbs, 2),
        'arm_dcache_clean_peak_mbs': round(dcache_peak_mbs, 2),
        'unique_shader_cache_misses': len(shader_misses),
        'shader_miss_keys_sample': sorted(shader_misses)[:20],
        'grid_resolve_readbacks': dict(grid_readbacks),
        'top_archive_references': dict(archive_refs.most_common(15)),
        'fs_errors': dict(fs_errors.most_common(10)),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('log_dir', type=Path, help='Directory containing watchdogs_*.log / rex_profile.log / deko3d.log')
    ap.add_argument('--out', type=Path, default=None, help='Optional JSON output path')
    args = ap.parse_args()

    result = analyze_dir(args.log_dir)
    rendered = json.dumps(result, indent=2) + '\n'
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding='utf-8')
    print(rendered, end='')


if __name__ == '__main__':
    main()
