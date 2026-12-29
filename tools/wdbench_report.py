#!/usr/bin/env python3
"""The watchdogs_bench lines of a log as one table: every set's rounds averaged, against the first set.

  python3 tools/wdbench_report.py LOG [--from SECONDS]   --from: leaves out what was logged before (the loading)
"""
import argparse
import collections
import datetime
import re

ap = argparse.ArgumentParser()
ap.add_argument('log')
ap.add_argument('--from', dest='start', type=float, default=0)
a = ap.parse_args()
LINE = re.compile(r'^\[([\d-]+ [\d:.]+)\].*\[wdbench\] set \| ([\d.]+) fps \| game ([\d.]+) ms \| render ([\d.]+) ms \| GPU ([\d.]+) ms \| '
                  r'(\d+) draws a frame \| (\d+) frames \| (.*)$')
first, rows = None, collections.OrderedDict()
for line in open(a.log, encoding='utf-8', errors='replace'):
    if first is None and re.match(r'^\[\d{4}-', line):
        first = datetime.datetime.fromisoformat(line[1:24])
    m = LINE.match(line.rstrip('\n'))
    if not m:
        continue
    at = (datetime.datetime.fromisoformat(m.group(1)) - first).total_seconds()
    if at < a.start or int(m.group(6)) < 50:
        continue
    rows.setdefault(m.group(8), []).append([float(x) for x in m.groups()[1:7]])
if not rows:
    raise SystemExit('no sets with a scene in them')
base = None
print(f'{"fps":>6s} {"game":>6s} {"render":>7s} {"GPU":>6s} {"draws":>6s} {"":>6s} {"us/draw":>7s} rounds  set')
for name, r in rows.items():
    n = sum(x[5] for x in r)
    v = [sum(x[i] * x[5] for x in r) / n for i in range(5)]
    base = base or v[4]
    print(f'{v[0]:6.1f} {v[1]:6.1f} {v[2]:7.1f} {v[3]:6.1f} {v[4]:6.0f} {100 * (v[4] / base - 1):+5.0f}% {1000 * v[2] / max(v[4], 1):7.1f} {len(r):5d}   {name[:110]}')
