#!/usr/bin/env python3
"""What the game reads and what a way of reading it would cost: a trace of masseffect_io_trace_record (startup_trace.cpp),
replayed against a model of the SD card.

  python3 tools/io_trace.py TRACE [--from S] [--to S] [--think MS] [--fixed MS] [--rate MB/s]

One reader thread at a time, as the city's loader: after each read it works for --think ms (the console's logs: 43 % of a
busy period without a read, 3652 reads in 15 s: 1.8 ms). The card does one transfer at a time; a background transfer under
way is waited for, one that only waits is let past.
"""
import argparse
import collections
import struct


def load(path):
    d = open(path, 'rb').read()
    assert d[:8] == b'RXSTRC01', 'not a trace'
    _, files, events, _ = struct.unpack_from('<4I', d, 8)
    at, names = 24, []
    for _ in range(files):
        n, = struct.unpack_from('<H', d, at)
        names.append(d[at + 2:at + 2 + n].decode('utf-8', 'replace'))
        at += 2 + n + 16
    ev = [struct.unpack_from('<BxHIQII', d, at + 24 * i) for i in range(events)]
    return names, ev


class Card:
    def __init__(self, fixed, rate):
        self.fixed, self.rate, self.free, self.bytes, self.calls = fixed, rate * 1048576 / 1000, 0.0, 0, 0
        self.queue = collections.deque()  # background: [size, done callback]

    def cost(self, size):
        return self.fixed + size / self.rate

    def run_until(self, now):  # background transfers that start before `now`
        while self.queue and self.free < now:
            at, size, slot = self.queue[0]
            start = max(self.free, at)
            if start >= now:
                break
            self.queue.popleft()
            self.free = start + self.cost(size)
            slot['ready'] = self.free
            self.bytes += size
            self.calls += 1

    def now_read(self, now, size):
        self.run_until(now)
        start = max(now, self.free)
        self.free = start + self.cost(size)
        self.bytes += size
        self.calls += 1
        return self.free


def ranges_cache(cap):
    lru, held = collections.OrderedDict(), [0]
    def get(k):
        if k in lru:
            lru.move_to_end(k)
            return True
        return False
    def put(k, n):
        if k in lru:
            return
        lru[k] = n
        held[0] += n
        while held[0] > cap:
            held[0] -= lru.popitem(last=False)[1]
    return get, put


def one_window(reads, a, window=256 << 10, cap=160 << 20):
    """The port as it is: a window a file, the ranges asked for kept."""
    card, now, wait = Card(a.fixed, a.rate), 0.0, 0.0
    get, put = ranges_cache(cap)
    win = {}
    worst = 0
    for f, off, n in reads:
        w = win.get(f)
        t = now
        if n <= window // 2 and w and w[0] <= off and off + n <= w[0] + window:
            t += 0.01
        elif get((f, off, n)):
            t += 0.01
        elif n <= window // 2:
            t = card.now_read(now, window)
            win[f] = (off, 0)
        else:
            t = card.now_read(now, n)
        put((f, off, n), n)
        wait += t - now
        worst = max(worst, t - now)
        now = t + a.think
    return wait, now, card, worst


def ahead(reads, a, first=64 << 10, top=512 << 10, slots=6, cap=160 << 20, depth=1, async_=True):
    """Several streams a file; a stream's window grows while it is read in order and the next one is fetched in the
    background once the reader is in the last one."""
    card, now, wait, worst = Card(a.fixed, a.rate), 0.0, 0.0, 0
    get, put = ranges_cache(cap)
    streams = collections.OrderedDict()  # id -> dict(file, blocks [(start, size, slot)], next size)
    ids = 0
    hits = waits = misses = 0
    for f, off, n in reads:
        card.run_until(now)
        t = now
        got = None
        for k, s in streams.items():
            if s['file'] == f and any(b[0] <= off and off + n <= b[0] + b[1] for b in s['blocks']):
                got = k
                break
        if got is None and get((f, off, n)):
            t += 0.01
        elif got is not None:
            s = streams[got]
            streams.move_to_end(got)
            i = next(i for i, b in enumerate(s['blocks']) if b[0] <= off and off + n <= b[0] + b[1])
            b = s['blocks'][i]
            if 'ready' not in b[2]:  # still queued or never started: done now
                for q in list(card.queue):
                    if q[2] is b[2]:
                        card.queue.remove(q)
                b[2]['ready'] = card.now_read(now, b[1])
                waits += 1
            elif b[2]['ready'] > now:
                waits += 1
            else:
                hits += 1
            t = max(now + 0.01, b[2]['ready'])
            del s['blocks'][:i]
            if async_ and len(s['blocks']) <= depth:
                e = s['blocks'][-1]
                size = s['next'] = min(top, s['next'] * 2)
                slot = {}
                s['blocks'].append((e[0] + e[1], size, slot))
                card.queue.append((t, size, slot))
        else:
            misses += 1
            # the end of a stream reached without a fetch under way, or a new place
            size = max(first, n)
            for k, s in list(streams.items()):
                e = s['blocks'][-1]
                if s['file'] == f and e[0] <= off <= e[0] + e[1] + (32 << 10):
                    size = max(n, min(top, s['next'] * 2))
                    del streams[k]
            if n > top // 2:
                size = n
            t = card.now_read(now, size)
            streams[ids] = {'file': f, 'blocks': [(off, size, {'ready': t})], 'next': size}
            ids += 1
            while len(streams) > slots:
                _, s = streams.popitem(last=False)
                for q in list(card.queue):
                    if any(q[2] is b[2] for b in s['blocks']):
                        card.queue.remove(q)
        put((f, off, n), n)
        wait += t - now
        worst = max(worst, t - now)
        now = t + a.think
    return wait, now, card, worst, hits, waits, misses


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('trace')
    ap.add_argument('--from', dest='lo', type=float, default=0)
    ap.add_argument('--to', type=float, default=1e9)
    ap.add_argument('--think', type=float, default=1.8)
    ap.add_argument('--fixed', type=float, default=2.3)
    ap.add_argument('--rate', type=float, default=69.5)
    a = ap.parse_args()
    names, ev = load(a.trace)
    rd = [e for e in ev if e[0] == 0 and a.lo <= e[5] / 1e6 <= a.to]
    print(len(ev), 'events,', len(rd), 'reads,', '%.1f MB' % (sum(e[4] for e in rd) / 1048576), 'over %.0f s' % ((rd[-1][5] - rd[0][5]) / 1e6))
    by = collections.Counter()
    for e in rd:
        by[(names[e[2]], e[1])] += 1
    for (n, t), c in by.most_common(8):
        r = [e for e in rd if e[2] == names.index(n) and e[1] == t]
        seq = sum(1 for x, y in zip(r, r[1:]) if y[3] == x[3] + x[4])
        print('  %6d reads by thread %04x of %s, %.0f %% in order, sizes %s' % (
            c, t, n, 100 * seq / max(1, c), collections.Counter(e[4] for e in r).most_common(4)))
    reads = [(e[2], e[3], e[4]) for e in rd]
    w, end, card, worst = one_window(reads, a)
    print('as it is:            waits %6.1f s, all %6.1f s, card %6.0f MB in %5d calls, worst %5.1f ms' % (w / 1000, end / 1000, card.bytes / 1048576, card.calls, worst))
    for first, top, slots, depth, asy in ((64, 256, 6, 1, False), (64, 256, 6, 1, True), (64, 512, 6, 1, True), (128, 512, 6, 1, True), (64, 512, 12, 1, True), (64, 1024, 6, 1, True), (32, 512, 6, 1, True), (64, 512, 6, 2, True)):
        w, end, card, worst, h, wt, m = ahead(reads, a, first << 10, top << 10, slots, depth=depth, async_=asy)
        print('%4d..%4d KB x%-2d %s%d: waits %6.1f s, all %6.1f s, card %6.0f MB in %5d calls, worst %5.1f ms; %d at once, %d waited for, %d missed' % (
            first, top, slots, 'ahead ' if asy else 'plain ', depth, w / 1000, end / 1000, card.bytes / 1048576, card.calls, worst, h, wt, m))
