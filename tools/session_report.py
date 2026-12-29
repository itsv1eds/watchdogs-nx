#!/usr/bin/env python3
"""A console session at a glance: each log's frame rate, times, draws, the automatic preset's detail, loading, memory, long pauses.

  python3 tools/session_report.py LOG [LOG ...]
"""
import re
import sys


def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(len(v) * p))] if v else float('nan')


for path in sys.argv[1:]:
    t = open(path, encoding='utf-8', errors='replace').read()
    print(f'\n=== {path} ({len(t) >> 10} KB)')
    days = re.findall(r'^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)', t, re.M)
    if not days:
        continue
    print(f'from {days[0]} to {days[-1]}')
    for pat in (r'(\d+) cores? (?:in the mask|of the process)[^\n]{0,60}', r'four.core[^\n]{0,120}', r'core mask[^\n]{0,80}'):
        m = re.search(pat, t, re.I)
        if m:
            print('cores:', m.group(0)[:140])
            break
    f = [(int(n), float(s), float(r), float(g)) for n, s, r, g in re.findall(
        r'\[renut\] [\d.]+ s: (\d+) game frames \(([\d.]+) fps\), render thread busy ([\d.]+) ms a frame \(\d+ frames\), GPU ([\d.]+) ms', t)]
    d = [int(a) + int(b) for a, b in re.findall(r'fast draws \(banjo_renut_fast_draw\): (\d+) fast, (\d+) full', t)]
    k = min(len(f), len(d))
    rows = [(s, r, g, w / n) for (n, s, r, g), w in zip(f[-k:], d[-k:]) if n]
    city = [x for x in rows if x[3] > 700]
    if city:
        fps, ren, gpu, dr = zip(*city)
        print(f'in the city ({len(city)} windows of 10 s): fps median {pct(fps, .5):.1f}, worst tenth {pct(fps, .1):.1f}, least {min(fps):.1f}; '
              f'at 29.3 or more {100 * sum(x >= 29.3 for x in fps) / len(fps):.0f} %')
        print(f'  render thread ms median {pct(ren, .5):.1f}, worst tenth {pct(ren, .9):.1f}; GPU ms median {pct(gpu, .5):.1f}, worst tenth {pct(gpu, .9):.1f}; '
              f'draws median {pct(dr, .5):.0f}, worst tenth {pct(dr, .9):.0f}, most {max(dr):.0f}; us a draw {1000 * sum(ren) / sum(dr):.1f}')
        print(f'  windows the GPU took longest in: {sum(g > r for r, g in zip(ren, gpu))} of {len(city)}')
    low = [float(x) for x in re.findall(r'1 % low ([\d.]+) fps', t)]
    if low:
        print(f'1 % lows of the windows: median {pct(low, .5):.1f}, worst tenth {pct(low, .1):.1f}')
    a = [(float(x), int(y or 0)) for x, y in re.findall(r'\[wd\] auto: detail ([\d.]+)(?:, filtering (\d+)x)?', t)]
    if a:
        print(f'automatic preset: detail median {pct([x for x, _ in a], .5):.2f}, share at 0 {100 * sum(x == 0 for x, _ in a) / len(a):.0f} %, at 1 '
              f'{100 * sum(x >= .99 for x, _ in a) / len(a):.0f} %; filtering ' + ', '.join(f'{v}x {100 * sum(y == v for _, y in a) / len(a):.0f} %' for v in sorted({y for _, y in a})))
    s = [0.0] * 8
    for l in re.findall(r'read-ahead: (\d+) reads held, (\d+) of a file held whole, (\d+) waited for \((\d+) ms\), (\d+) missed \((\d+) ms[^\n]*?([\d.]+) MB from the SD for ([\d.]+) MB', t):
        s = [p + float(q) for p, q in zip(s, l)]
    if s[7]:
        print(f'loading: {s[7]:.0f} MB given to the game, {s[6]:.0f} MB read; waited {(s[3] + s[5]) / 1000:.1f} s in {s[2] + s[4]:.0f} of {s[0] + s[1] + s[2] + s[4]:.0f} reads '
              f'({(s[3] + s[5]) / max(1, s[2] + s[4]):.1f} ms each, {1000 * (s[3] + s[5]) / 1000 / s[7]:.0f} ms a MB)')
    h = re.findall(r'Memory: heap (\d+) MB taken from it so far of (\d+) MB(?:, (\d+) MB never handed out)?', t)
    g = re.findall(r'(\d+) textures (\d+) MB \(of which', t)
    if h:
        print(f'memory: heap {h[-1][0]} MB taken, {h[-1][2]} MB never handed out; textures at most {max(int(x[1]) for x in g) if g else 0} MB')
    for what, pat in (('stalls', r'STALL[^\n]{0,160}'), ('exceptions', r'\[throw\][^\n]{0,160}'), ('refused memory', r'refused for[^\n]{0,20}reserve: [1-9][^\n]{0,80}'),
                      ('sampler table', r'Sampler table full[^\n]{0,60}')):
        m = re.findall(pat, t)
        if m:
            print(f'{what}: {len(m)}; the last: {m[-1][:170]}')
    slow = [float(x) for x in re.findall(r'took ([\d.]+) ms', '\n'.join(re.findall(r'SLOW: read[^\n]*', t)))]
    if slow:
        print(f'reads slower than the log\'s limit: {len(slow)}, median {pct(slow, .5):.1f} ms, longest {max(slow):.0f} ms')
