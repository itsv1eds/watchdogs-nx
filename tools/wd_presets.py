#!/usr/bin/env python3
"""The graphics settings that differ between "performance" and "quality": the game's own value, and each preset's, from a log
of a run with watchdogs_log_config = true in "performance", and the rules of wd_tune.h.

  python3 tools/wd_presets.py LOG [--sets]    --sets: as watchdogs_tune texts
"""
import re
import sys
src = open(__file__.rsplit('/', 2)[0] + '/app/src/renut_engine/gpu/d3d/hooks/wd_tune.h').read()
num = lambda s: float(int(s, 16)) if s.lower().startswith('0x') else float(s.rstrip('f'))
body = src[src.index('constexpr WdRule kWdQuality[]'):]
rules = {n: (op, num(a), num(b) if b else 0.0) for n, op, a, b in
         re.findall(r'\{"(\w+)", (k\w+), (0x[\dA-Fa-f]+|-?[\d.]+f?)(?:, (-?[\d.]+f?))?\}', body[:body.index('\n};')])}


def quality(n, v):
    if n not in rules:
        return v
    op, a, b = rules[n]
    return {'kSet': a, 'kMul': v * a, 'kMin': min(v, a), 'kMax': max(v, a), 'kMulMin': min(v * a, b), 'kMulMax': max(v * a, b)}[op]


def load(log):
    v = {}
    for l in open(log, errors='replace'):
        if '[wd] ' in l and '=' in l:
            for n, x, y in re.findall(r' (\w+)=(-?[\d.]+(?:e[-+]\d+)?)(?:->(-?[\d.]+(?:e[-+]\d+)?))?', l):
                v[n] = (float(x), float(y) if y else float(x))
    return [(n, o, p, quality(n, o)) for n, (o, p) in v.items() if n in rules or o != p]


if __name__ == '__main__':
    rows = load(sys.argv[1])
    for n, o, p, q in rows:
        if p != q or '--all' in sys.argv:
            print('%-44s game %-9.4g performance %-9.4g quality %-9.4g' % (n, o, p, q))
