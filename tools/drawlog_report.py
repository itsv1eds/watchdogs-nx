#!/usr/bin/env python3
"""One frame of a [drawlog] (renut_capture_draw_log, a CAPTURE request) as passes, with what makes up each: the draws of one
colour / depth target in a row, their vertices, shaders and the share that writes depth alone.

  python3 tools/drawlog_report.py LOG [--frame N] [--all]     --all: one line a frame
"""
import argparse
import collections
import re

DRAW = re.compile(r'\[drawlog\] frame (\d+) draw (\d+): vs (\w+) ps (\w+) prim (\d+) count (\d+) -> (indices|vertices) (\d+) '
                  r'inst (\d+)( tess)? target (\d+)x(\d+) fmt (-?\d+) x(\d+) depth (-?\d+) dc (\w+) blend (\w+) mask (\w+).*?'
                  r'colour at (\w+), depth at (\w+),.*?viewport (\S+) (\S+) (\S+) (\S+) scissor')
ap = argparse.ArgumentParser()
ap.add_argument('log')
ap.add_argument('--frame', type=int)
ap.add_argument('--all', action='store_true')
a = ap.parse_args()
frames = collections.OrderedDict()
for line in open(a.log, encoding='utf-8', errors='replace'):
    m = DRAW.search(line)
    if m:
        frames.setdefault(int(m.group(1)), []).append(m.groups())
if not frames:
    raise SystemExit('no [drawlog] draws')


def passes(draws):
    out = []
    for d in draws:
        key = (d[10] + 'x' + d[11], d[12], d[13], d[14], d[18], d[19], f'{float(d[22]):.0f}x{abs(float(d[23])):.0f}')
        if not out or out[-1][0] != key:
            out.append((key, []))
        out[-1][1].append(d)
    return out


if a.all:
    for f, d in frames.items():
        depth = [x for x in d if x[10] == '0']
        print(f, len(d), 'draws,', len(depth), 'depth only,', sum(int(x[7]) * max(1, int(x[8])) for x in d), 'indices/vertices')
    raise SystemExit
f = a.frame if a.frame is not None else max(frames, key=lambda k: len(frames[k]))
draws = frames[f]
print(f'frame {f}: {len(draws)} draws, {sum(int(d[7]) * max(1, int(d[8])) for d in draws)} indices and vertices')
total = collections.Counter()
for key, ds in passes(draws):
    v = sum(int(d[7]) * max(1, int(d[8])) for d in ds)
    size, fmt, n, depth, ca, da, vp = key
    kind = 'depth only' if size == '0x0' else f'{size} fmt {fmt} x{n}'
    total[(kind, vp)] += len(ds)
    if len(ds) >= 4 or v > 3000:
        print(f'{int(ds[0][1]):5d}  {len(ds):5d} draws  {v:8d} v  {kind:26s} viewport {vp:11s} depth {depth:>3s} at {da}  '
              f'{len({d[2] for d in ds})} vs {len({d[3] for d in ds})} ps')
print('--- by target and viewport')
for (kind, vp), n in total.most_common(24):
    print(f'{n:6d}  {kind:26s} {vp}')
small = sum(1 for d in draws if int(d[7]) < 100)
print(f'{small} draws have under 100 indices, {sum(1 for d in draws if int(d[7]) < 30)} under 30')
