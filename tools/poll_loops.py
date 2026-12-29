#!/usr/bin/env python3
"""Watch Dogs (2026-12-25): the guest's bare polling loops, i.e. waits that never give the core away.

  while (*flag != 2) {}        sub_83BCE738, Havok's constraint solver: each thread waits so for the others' part of an island

On the Xbox 360 (six hardware threads) such a loop costs nothing but heat. Horizon does not share a core between threads of one
priority: with four cores and five guest threads at work the ones that wait can hold all the cores, and the thread they wait for never
runs again (the console's stops of 2026-12-25: `main` and three job threads at 100 %, the fifth at 0; HOME and back let it on).

A loop is listed when nothing it does can end it but another thread: a stretch of code that jumps back to its first line, with loads,
comparisons and register work only (no store, no call), whose every turn starts from the same registers. Loops around an atomic
(lwarx/stwcx.) that retry until a lock is free are listed as kind "lock"; an atomic's own retry is not a wait and is left out.

  python3 tools/poll_loops.py GENERATED_DIR [--show] [--calls]     lists them; --show: with their code; --calls: loops with calls too
  from poll_loops import functions, loops
"""
import glob
import os
import re
import sys

LABEL = re.compile(r'^loc_([0-9A-F]{8}):')
ASM = re.compile(r'^\s*// ([a-z][a-z0-9_.]*[+-]?)(?:\s+(.*?))?\s*$')
FUNC = re.compile(r'^DEFINE_REX_FUNC\((\w+)\)')
REG = re.compile(r'\b(r\d+|cr\d|ctr|lr|f\d+|v\d+)\b')

LOADS = {'lbz', 'lhz', 'lha', 'lwz', 'lwa', 'ld', 'lbzx', 'lhzx', 'lhax', 'lwzx', 'lwax', 'ldx', 'lwbrx', 'lhbrx', 'ldbrx', 'lfs', 'lfd', 'lfsx', 'lfdx'}
PLAIN = {'mr', 'li', 'lis', 'addi', 'addis', 'add', 'subf', 'subfic', 'neg', 'and', 'andc', 'andi', 'andis', 'or', 'ori', 'oris', 'orc', 'xor', 'xori',
         'xoris', 'nor', 'not', 'nand', 'eqv', 'rlwinm', 'rlwimi', 'rldicl', 'rldicr', 'rldic', 'rldimi', 'rlwnm', 'clrlwi', 'clrldi', 'slwi', 'srwi',
         'slw', 'srw', 'sld', 'srd', 'sraw', 'srawi', 'srad', 'sradi', 'extsb', 'extsh', 'extsw', 'cntlzw', 'cntlzd', 'mulli', 'mullw', 'addic',
         'addze', 'addme', 'adde', 'subfe', 'subfze', 'subfme', 'subfc', 'addc', 'mfcr', 'fmr', 'mflr', 'mftb', 'sldi', 'srdi', 'rotlwi', 'rotldi'}
COMPARE = {'cmpw', 'cmpwi', 'cmplw', 'cmplwi', 'cmpd', 'cmpdi', 'cmpld', 'cmpldi', 'fcmpu', 'fcmpo'}
FENCE = {'sync', 'lwsync', 'isync', 'eieio', 'nop', 'ptesync', 'dcbt', 'dcbtst', 'mfmsr', 'mtmsrd', 'mtmsree'}
HINT = {'db16cyc', 'cctpl', 'cctpm', 'cctph', 'db8cyc', 'db10cyc', 'db12cyc'}
ATOMIC = {'lwarx', 'ldarx', 'stwcx', 'stdcx'}


class Ins:
    __slots__ = ('op', 'arg', 'line', 'target', 'cond')

    def __init__(self, op, arg, line):
        self.op, self.arg, self.line = op.rstrip('.').rstrip('+-'), arg or '', line
        self.target, self.cond = None, False
        if self.op.startswith('b') and self.op not in HINT and not self.op.startswith('bl') and 'ctr' not in self.op and 'lr' not in self.op:
            m = re.search(r'0x([0-9a-f]{8})', self.arg)
            self.target = m.group(1).upper() if m else None
            self.cond = self.op != 'b'
        if self.op in ('ble', 'blt') or self.op.startswith(('ble', 'blt')) and 'lr' not in self.op:
            m = re.search(r'0x([0-9a-f]{8})', self.arg)
            self.target, self.cond = (m.group(1).upper() if m else None), True


def functions(path):
    """(name, first line, [(label or None, Ins)...]) of each function: the guest's code from the comments of the generated one."""
    name, start, body, pending = None, 0, [], []
    for n, l in enumerate(open(path, encoding='utf-8', errors='replace'), 1):
        m = FUNC.match(l)
        if m:
            name, start, body, pending = m.group(1), n, [], []
            continue
        if name is None:
            continue
        if l.startswith('}'):
            yield name, start, body
            name = None
            continue
        m = LABEL.match(l)
        if m:
            if not m.group(1).startswith('F0'):
                pending.append(m.group(1))
            continue
        m = ASM.match(l)
        if m:
            body.append((tuple(pending), Ins(m.group(1), m.group(2), n)))
            pending = []


def is_call(i):
    return i.op in ('bl', 'bctrl', 'blrl', 'bla', 'bcl') or i.op in ('sc', 'twi', 'tw', 'trap')


def is_store(i):
    return i.op.startswith('st') and i.op not in ATOMIC or i.op.startswith('dcb') and i.op not in FENCE


def defs_uses(i):
    r = REG.findall(i.arg)
    if i.op in COMPARE:
        return ([r[0]] if r and r[0].startswith('cr') else ['cr0']), [x for x in r if not x.startswith('cr')]
    if i.target is not None or i.op == 'b':
        u = [x for x in r if x.startswith('cr')]
        if 'dnz' in i.op or 'dz' in i.op:
            return ['ctr'], u + ['ctr']
        return [], u or (['cr0'] if i.cond else [])
    if i.op in FENCE or i.op in HINT:
        return [], []
    if i.op in ('stwcx', 'stdcx'):
        return ['cr0'], r
    d, u = r[:1], r[1:]
    if i.op in ('rlwimi', 'rldimi'):
        u = u + d
    if i.op.endswith('u') and i.op.startswith('l') or i.op.endswith('ux') and i.op.startswith('l'):  # an update form moves its base on
        d = d + u[-1:]
    if i.op == 'mtctr':
        d, u = ['ctr'], r
    return d, u


def loops(body, calls=False):
    """(kind, first, last, its lines) of each waiting loop: kind poll, lock, hinted (it says db16cyc: the port yields there), timed (it reads the
    clock) or call."""
    at = {}
    for k, (labels, _) in enumerate(body):
        for l in labels:
            at[l] = k
    found = []
    for j, (_, i) in enumerate(body):
        if i.target is None or i.target not in at or at[i.target] > j:
            continue
        a = at[i.target]
        if j - a > 120:
            continue
        # the loop's own lines: those on a way from its first line back to it, within the stretch (what lies between and leaves is not it)
        def ways(k):
            x = body[k][1]
            out = [at[x.target]] if x.target in at else []
            if not (x.op in ('b', 'blr', 'bctr')):
                out.append(k + 1)
            return [n for n in out if a <= n <= j]
        reach, todo = {a}, [a]
        while todo:
            for n in ways(todo.pop()):
                if n not in reach:
                    reach.add(n)
                    todo.append(n)
        if j not in reach:
            continue
        back, grown = {j}, True
        while grown:
            grown = False
            for k in reach - back:
                if any(n in back for n in ways(k)):
                    back.add(k)
                    grown = True
        if a not in back:
            continue
        part = [body[k][1] for k in sorted(back)]
        if any(is_store(x) for x in part):
            continue
        called = [x for x in part if is_call(x)]
        if called and not calls:
            continue
        known = LOADS | PLAIN | COMPARE | FENCE | HINT | ATOMIC | {'beqlr', 'bnelr', 'bltlr', 'bgtlr', 'blelr', 'bgelr', 'mtctr'}
        if any(x.target is None and x.op not in known and not is_call(x) for x in part):
            continue
        defined = set()
        for x in part:
            defined.update(defs_uses(x)[0])
        seen, carried = set(), False
        for x in part:
            d, u = defs_uses(x)
            if any(r in defined and r not in seen for r in u):
                carried = True
                break
            seen.update(d)
        if carried or 'ctr' in defined:
            continue
        reads = [x for x in part if x.op in LOADS]
        atomics = [x for x in part if x.op in ATOMIC]
        if not reads and not atomics and not called:
            continue
        if atomics:
            # the retry of the atomic alone: the way back is the branch right after stwcx., on its cr0
            prev = [x for x in part[:-1] if x.op not in FENCE]
            if prev and prev[-1].op in ('stwcx', 'stdcx') and i.op in ('bne', 'bne-', 'bne+') and 'cr' not in i.arg:
                continue
        kind = 'call' if called else 'hinted' if any(x.op in HINT or x.op == 'or' and x.arg.replace(' ', '') in ('r1,r1,r1', 'r31,r31,r31', 'r2,r2,r2')
                                                     for x in part) else 'timed' if any(x.op == 'mftb' for x in part) else 'lock' if atomics else 'poll'
        found.append((kind, a, j, sorted(back)))
    # of loops one inside the other that all wait, the widest stands for them at its header; keep all headers though
    return found


if __name__ == '__main__':
    d = sys.argv[1]
    show, calls = '--show' in sys.argv, '--calls' in sys.argv
    count = {}
    for path in sorted(glob.glob(os.path.join(d, '*.cpp')) + glob.glob(os.path.join(d, 'hot', '*.cpp'))):
        for name, start, body in functions(path):
            for kind, a, j, own in loops(body, calls):
                count[kind] = count.get(kind, 0) + 1
                head = next((l for l in body[a][0]), '?')
                print(f'{kind:7} {name} loc_{head} {len(own):3} instructions  {os.path.basename(path)}:{body[a][1].line}')
                if show:
                    for labels, x in (body[k] for k in own):
                        print('          ', ' '.join('loc_' + l + ':' for l in labels), x.op, x.arg)
    print(count)
