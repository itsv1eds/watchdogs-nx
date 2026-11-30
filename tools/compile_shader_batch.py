#!/usr/bin/env python3
"""Incremental parallel uam batch compiler and error classifier for Watch Dogs NX shaders.

Compiles optimized deko3d GLSL shaders through the patched host uam compiler with:
- Input + uam-binary + flag SHA-256 caching (skips already-valid shaders on re-runs)
- Bounded worker pool and per-shader timeouts
- Separate per-shader stdout/stderr capture for failures
- Error classification (ok, skipped, timeout, invalid_dksh, glsl_error, uam_crash)
- Normalized error-signature grouping in report.json
- Structured manifest.jsonl and quarantine.txt (--only-failed re-run support)
- Optional BDKC v1 cache packing/merging compatible with plume_deko3d
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_UAM = ROOT / 'vendor/rehatched-base/out/deko3d_tools/uam-build/uam'
DEFAULT_GLSL = ROOT / 'out/shader-deko3d/glsl_opt'
DEFAULT_OUT = ROOT / 'out/shader_build'
BDKC_MAGIC = b'BDKC'
BDKC_TAG = b'uam110-sw8-bnx4\0'
SHADER_RE = re.compile(r'^(vs|ps)_([0-9A-Fa-f]{16})\.glsl$')
MIN_DKSH_BYTES = 64


def fnv1a64(data: bytes) -> int:
    h = 0xcbf29ce484222325
    for b in data:
        h ^= b
        h = (h * 0x100000001b3) & 0xFFFFFFFFFFFFFFFF
    return h


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def normalize_error_signature(text: str, returncode: int, timed_out: bool) -> tuple[str, str]:
    if timed_out:
        return 'timeout', 'uam timed out'
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    first_err = ''
    for ln in lines:
        if any(k in ln.lower() for k in ('error:', 'fatal', 'assert', 'bad_alloc', 'segmentation', 'abort', 'unsupported')):
            first_err = ln
            break
    if not first_err and lines:
        first_err = lines[0]
    sig = first_err or f'exit_code_{returncode}'
    # Strip volatile temp paths, line numbers, and shader-specific hex hashes for grouping.
    sig = re.sub(r'/[^\s:]+/v\.glsl', '<glsl>', sig)
    sig = re.sub(r'[A-Za-z]:\\[^\s:]+\\v\.glsl', '<glsl>', sig)
    sig = re.sub(r'0:[0-9]+:', '0:<line>:', sig)
    sig = re.sub(r'line [0-9]+', 'line <n>', sig, flags=re.IGNORECASE)
    sig = re.sub(r'\b0x[0-9a-fA-F]{4,}\b', '0x<hex>', sig)
    sig = re.sub(r'\b[0-9A-Fa-f]{16}\b', '<hash>', sig)
    sig = sig[:180]

    lower = text.lower()
    if returncode < 0 or any(k in lower for k in ('bad_alloc', 'segmentation', 'abort', 'assertion', 'sigsegv', 'sigabrt')):
        return 'uam_crash', sig
    if any(k in lower for k in ('error:', 'syntax', 'undeclared', 'type mismatch', 'cannot convert', 'glsl', 'spir')):
        return 'glsl_error', sig
    return 'uam_crash', sig


def validate_dksh(path: Path) -> tuple[bool, int, str]:
    if not path.is_file():
        return False, 0, 'missing dksh output'
    size = path.stat().st_size
    if size < MIN_DKSH_BYTES:
        return False, size, f'dksh too small ({size} bytes)'
    with path.open('rb') as f:
        magic = f.read(4)
    if magic != b'DKSH':
        return False, size, f'invalid dksh magic ({magic!r})'
    return True, size, ''


def load_previous_manifest(path: Path) -> dict[str, dict]:
    prev: dict[str, dict] = {}
    if not path.is_file():
        return prev
    with path.open('r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                if 'id' in rec:
                    prev[rec['id']] = rec
            except json.JSONDecodeError:
                continue
    return prev


def compile_one(
    glsl_path: Path,
    dksh_dir: Path,
    logs_dir: Path,
    uam_path: Path,
    uam_hash: str,
    extra_flags: list[str],
    timeout_s: float,
    prev_entry: dict | None,
    force: bool,
) -> dict:
    m = SHADER_RE.fullmatch(glsl_path.name)
    assert m is not None
    prefix, hex_id = m.group(1), m.group(2).upper()
    shader_id = f'{prefix}_{hex_id}'
    stage = 'frag' if prefix == 'ps' else 'vert'
    dksh_path = dksh_dir / f'{shader_id}.dksh'
    log_path = logs_dir / f'{shader_id}.log'

    raw = glsl_path.read_bytes()
    h = hashlib.sha256()
    h.update(uam_hash.encode('ascii'))
    h.update(b'\0')
    h.update(stage.encode('ascii'))
    h.update(b'\0')
    h.update(' '.join(extra_flags).encode('utf-8'))
    h.update(b'\0')
    h.update(raw)
    cache_key = h.hexdigest()
    fnv_key = fnv1a64(raw)

    if not force and prev_entry and prev_entry.get('cache_key') == cache_key and prev_entry.get('status') in ('ok', 'skipped'):
        valid, size, _ = validate_dksh(dksh_path)
        if valid:
            return {
                'id': shader_id,
                'stage': stage,
                'fnv64': f'{fnv_key:016X}',
                'status': 'skipped',
                'category': 'ok',
                'returncode': 0,
                'duration_s': 0.0,
                'cache_key': cache_key,
                'glsl_bytes': len(raw),
                'dksh_bytes': size,
                'signature': '',
                'error_summary': '',
            }

    t0 = time.monotonic()
    timed_out = False
    returncode = -1
    combined = ''

    with tempfile.TemporaryDirectory(prefix='wd_uam_') as tmp:
        tmp_out = Path(tmp) / 'v.dksh'
        cmd = [str(uam_path), '-s', stage, *extra_flags, '-o', str(tmp_out), str(glsl_path)]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
            returncode = proc.returncode
            combined = (proc.stdout + '\n' + proc.stderr).strip()
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            stdout = exc.stdout.decode('utf-8', 'replace') if isinstance(exc.stdout, bytes) else (exc.stdout or '')
            stderr = exc.stderr.decode('utf-8', 'replace') if isinstance(exc.stderr, bytes) else (exc.stderr or '')
            combined = (stdout + '\n' + stderr).strip()
        duration = round(time.monotonic() - t0, 4)

        if not timed_out and returncode == 0:
            valid, size, reason = validate_dksh(tmp_out)
            if valid:
                dksh_path.write_bytes(tmp_out.read_bytes())
                if log_path.exists():
                    log_path.unlink(missing_ok=True)
                return {
                    'id': shader_id,
                    'stage': stage,
                    'fnv64': f'{fnv_key:016X}',
                    'status': 'ok',
                    'category': 'ok',
                    'returncode': 0,
                    'duration_s': duration,
                    'cache_key': cache_key,
                    'glsl_bytes': len(raw),
                    'dksh_bytes': size,
                    'signature': '',
                    'error_summary': '',
                }
            dksh_path.unlink(missing_ok=True)
            log_path.write_text(f'{reason}\n{combined}\n', encoding='utf-8')
            return {
                'id': shader_id,
                'stage': stage,
                'fnv64': f'{fnv_key:016X}',
                'status': 'failed',
                'category': 'invalid_dksh',
                'returncode': 0,
                'duration_s': duration,
                'cache_key': cache_key,
                'glsl_bytes': len(raw),
                'dksh_bytes': size,
                'signature': reason,
                'error_summary': reason,
            }

    dksh_path.unlink(missing_ok=True)
    category, sig = normalize_error_signature(combined, returncode, timed_out)
    status = 'timeout' if timed_out else 'failed'
    log_path.write_text(combined + '\n', encoding='utf-8')
    return {
        'id': shader_id,
        'stage': stage,
        'fnv64': f'{fnv_key:016X}',
        'status': status,
        'category': category,
        'returncode': returncode,
        'duration_s': duration,
        'cache_key': cache_key,
        'glsl_bytes': len(raw),
        'dksh_bytes': 0,
        'signature': sig,
        'error_summary': (combined.splitlines()[0][:200] if combined else sig),
    }


def read_bdkc(path: Path) -> dict[int, bytes]:
    entries: dict[int, bytes] = {}
    if not path or not path.is_file():
        return entries
    data = path.read_bytes()
    if len(data) < 24 or data[:4] != BDKC_MAGIC or data[8:24] != BDKC_TAG:
        raise ValueError(f'Unsupported BDKC cache header/tag in {path}')
    at = 24
    while at + 16 <= len(data):
        key, size = struct.unpack_from('<QI', data, at)
        if size < MIN_DKSH_BYTES or at + 12 + size > len(data) or data[at + 12:at + 16] != b'DKSH':
            break
        entries[key] = data[at + 12:at + 12 + size]
        at += 12 + size
    return entries


def write_bdkc(path: Path, entries: dict[int, bytes]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    with tmp.open('wb') as f:
        f.write(BDKC_MAGIC)
        f.write(struct.pack('<I', 1))
        f.write(BDKC_TAG)
        for key in sorted(entries):
            blob = entries[key]
            f.write(struct.pack('<QI', key, len(blob)))
            f.write(blob)
    tmp.replace(path)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--glsl', type=Path, default=DEFAULT_GLSL, help='Directory containing vs_*.glsl / ps_*.glsl')
    ap.add_argument('--out', type=Path, default=DEFAULT_OUT, help='Output directory for manifest, report, quarantine, dksh')
    ap.add_argument('--uam', type=Path, default=DEFAULT_UAM, help='Path to patched host uam binary')
    ap.add_argument('--jobs', type=int, default=max(1, min(6, os.cpu_count() or 2)), help='Bounded worker concurrency')
    ap.add_argument('--timeout', type=float, default=30.0, help='Per-shader uam timeout in seconds')
    ap.add_argument('--only-failed', action='store_true', help='Only re-compile shader IDs listed in quarantine.txt')
    ap.add_argument('--force', action='store_true', help='Ignore cached entries and recompile selected shaders')
    ap.add_argument('--limit', type=int, default=0, help='Optional limit for smoke testing (0 = all)')
    ap.add_argument('--uam-flag', action='append', default=[], help='Extra flag passed to uam (repeatable)')
    ap.add_argument('--merge-bdkc', type=Path, default=None, help='Existing BDKC cache to merge compiled base DKSH into')
    ap.add_argument('--out-bdkc', type=Path, default=None, help='Output merged BDKC cache path')
    args = ap.parse_args()

    if not args.uam.is_file():
        raise SystemExit(f'uam binary not found: {args.uam}')
    if not args.glsl.is_dir():
        raise SystemExit(f'GLSL directory not found: {args.glsl}')

    out_dir: Path = args.out
    dksh_dir = out_dir / 'dksh'
    logs_dir = out_dir / 'logs'
    manifest_path = out_dir / 'manifest.jsonl'
    report_path = out_dir / 'report.json'
    quarantine_path = out_dir / 'quarantine.txt'
    dksh_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)

    prev_manifest = load_previous_manifest(manifest_path)
    all_files = sorted(p for p in args.glsl.iterdir() if SHADER_RE.fullmatch(p.name))
    if not all_files:
        raise SystemExit(f'No matching vs_*.glsl/ps_*.glsl files in {args.glsl}')

    if args.only_failed:
        if not quarantine_path.is_file():
            raise SystemExit(f'--only-failed requested but {quarantine_path} does not exist')
        wanted = {ln.strip() for ln in quarantine_path.read_text(encoding='utf-8').splitlines() if ln.strip()}
        selected = [p for p in all_files if p.stem in wanted]
        print(f'Re-running {len(selected)} quarantined shaders from {quarantine_path}', flush=True)
    else:
        selected = all_files

    if args.limit > 0:
        selected = selected[:args.limit]

    uam_hash = sha256_file(args.uam)
    t0 = time.monotonic()
    results_by_id: dict[str, dict] = dict(prev_manifest) if args.only_failed else {}
    done = 0
    total = len(selected)
    counts = Counter()

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futs = {
            pool.submit(
                compile_one,
                p,
                dksh_dir,
                logs_dir,
                args.uam,
                uam_hash,
                args.uam_flag,
                args.timeout,
                prev_manifest.get(p.stem),
                args.force,
            ): p.stem
            for p in selected
        }
        for fut in as_completed(futs):
            rec = fut.result()
            results_by_id[rec['id']] = rec
            counts[rec['status']] += 1
            done += 1
            if done % 500 == 0 or done == total:
                elapsed = time.monotonic() - t0
                print(
                    f'[{done}/{total}] ok={counts["ok"]} skipped={counts["skipped"]} '
                    f'failed={counts["failed"]} timeout={counts["timeout"]} ({elapsed:.1f}s)',
                    flush=True,
                )

    ordered = [results_by_id[k] for k in sorted(results_by_id)]
    with manifest_path.open('w', encoding='utf-8', newline='\n') as f:
        for rec in ordered:
            f.write(json.dumps(rec, sort_keys=True) + '\n')

    quarantine = [r['id'] for r in ordered if r['status'] not in ('ok', 'skipped')]
    quarantine_path.write_text('\n'.join(quarantine) + ('\n' if quarantine else ''), encoding='utf-8')

    status_counts = Counter(r['status'] for r in ordered)
    category_counts = Counter(r['category'] for r in ordered)
    sig_groups: dict[str, list[str]] = defaultdict(list)
    for r in ordered:
        if r['status'] not in ('ok', 'skipped'):
            sig_groups[f"{r['category']}: {r['signature']}"].append(r['id'])

    grouped = [
        {'signature': sig, 'count': len(ids), 'examples': ids[:10]}
        for sig, ids in sorted(sig_groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    ]
    report = {
        'uam_path': str(args.uam),
        'uam_sha256': uam_hash,
        'glsl_dir': str(args.glsl),
        'total_shaders': len(ordered),
        'selected_this_run': total,
        'elapsed_s': round(time.monotonic() - t0, 2),
        'status_counts': dict(status_counts),
        'category_counts': dict(category_counts),
        'quarantine_count': len(quarantine),
        'error_signatures': grouped,
        'slowest_compiled': [
            {'id': r['id'], 'duration_s': r['duration_s'], 'glsl_bytes': r['glsl_bytes'], 'dksh_bytes': r['dksh_bytes']}
            for r in sorted((x for x in ordered if x['status'] == 'ok'), key=lambda x: -x['duration_s'])[:15]
        ],
    }
    report_path.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(f'Wrote {manifest_path}, {report_path}, {quarantine_path} (quarantined: {len(quarantine)})', flush=True)

    if args.out_bdkc:
        merged = read_bdkc(args.merge_bdkc) if args.merge_bdkc else {}
        before = len(merged)
        added = 0
        for r in ordered:
            if r['status'] not in ('ok', 'skipped'):
                continue
            key = int(r['fnv64'], 16)
            if key in merged:
                continue
            p = dksh_dir / f"{r['id']}.dksh"
            if p.is_file():
                merged[key] = p.read_bytes()
                added += 1
        write_bdkc(args.out_bdkc, merged)
        print(
            f'Packed BDKC {args.out_bdkc}: {len(merged)} variants ({before} merged + {added} base, '
            f'{args.out_bdkc.stat().st_size // (1024 * 1024)} MiB)',
            flush=True,
        )


if __name__ == '__main__':
    main()
