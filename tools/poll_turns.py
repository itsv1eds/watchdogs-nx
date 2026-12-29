#!/usr/bin/env python3
"""Watch Dogs (2026-12-25): the guest's bare waiting loops give the core away (the last step after codegen; idempotent).

tools/poll_loops.py lists the loops that wait for another thread by reading memory alone. On the console they could hold all four cores
while the thread they wait for stood ready and never ran: the game stood still until HOME was pressed. Here every way back to the top
of such a loop calls rex_poll_turn (sdk/src/system/xthread.cpp): it looks again for switch_poll_spin_us, then rests switch_poll_rest_us
between two looks, so that a thread of any priority gets on. A loop that need not wait never makes the call.

No line is added or moved: GCC matches the profile (PGO) of the functions after it by their lines.

  python3 tools/poll_turns.py GENERATED_DIR [--check | --undo]
"""
import glob
import os
import re
import sys

# function: {first line of the loop: whose turn it waits for}
WAITS = {
    'sub_83BCE738': {'83BCE99C': 'Havok, a solver step: the thread that prepares it', '83BCEB54': "Havok, a solver step: the others' parts"},
    'sub_83BB23A8': {'83BB2828': 'Havok, the same in another step'},
    'sub_83C351C0': {'83C35354': 'the owner of a shared entry'},
    'sub_83E61EA0': {'83E61ED0': 'a lock', '83E61F4C': 'a lock let go'},
    'sub_83E61C00': {'83E61E10': 'a lock'},
    'sub_824E0510': {'824E0568': "Direct3D, the device's count"},
    'sub_824F6038': {'824F6080': 'Direct3D, a lock', '824F6294': 'Direct3D, a lock'},
    'sub_83DECC90': {'83DECD00': 'a lock', '83DECD1C': 'a lock', '83DECDB4': 'a lock'},
    'sub_83DEC8F8': {'83DEC984': 'a lock', '83DEC9C0': 'a lock', '83DECA5C': 'a lock'},
    'sub_83DF0878': {'83DF09AC': 'a lock', '83DF0A84': 'a lock', '83DF0C64': 'a lock'},
    'sub_83D337A0': {'83D337C8': 'a lock'},
    'sub_83DBA6E8': {'83DBA710': 'a lock'},
    'sub_83373878': {'8337388C': "the job queue: a slot taken but not yet filled"},
    'sub_83373A58': {'83373A6C': "the job queue: a slot taken but not yet filled"},
}
# Loops tools/poll_loops.py lists that wait for no one: a switch's impossible values, and retries that end by themselves.
NOT_WAITS = {
    '83B93B14', '83B9316C', '83B93000', '83C55960', '83C32FE0', '839BC858', '839E4CF8', '839E4A24', '830988F0', '83219A74', '83C230A0', '839E5138',
    '8337F738',                                                                # no one but itself sets its register
    '83D25198', '837BDBDC', '83E70DD0', '82565F20', '83FB254C',                # a counted reference taken over again
    '83374834', '824E1A44', '824E1BBC', '824DFE28', '824DFDC0', '825412B0', '83A13C8C', '83ABB8A0', '83A25E68', '83AC7268',  # atomics
}
DECLARE = 'extern "C" void rex_poll_turn(uint32_t where);  // tools/poll_turns.py'


def edit(text, undo):
    lines = text.split('\n')
    done = {}
    k = 0
    while k < len(lines):
        m = re.match(r'^DEFINE_REX_FUNC\((\w+)\)', lines[k])
        if not m or m.group(1) not in WAITS:
            k += 1
            continue
        name, first = m.group(1), k
        end = next(i for i in range(k, len(lines)) if lines[i].startswith('}'))
        for label in WAITS[name]:
            top = next((i for i in range(first, end) if lines[i].startswith('loc_%s:' % label)), None)
            if top is None:
                sys.exit(f'{name}: no loc_{label}')
            jump, turn = 'goto loc_%s;' % label, '{ rex_poll_turn(0x%s); goto loc_%s; }' % (label, label)
            n = 0
            for i in range(top, end):
                if undo:
                    if turn in lines[i]:
                        lines[i] = lines[i].replace(turn, jump)
                        n += 1
                elif turn in lines[i]:
                    n += 1
                elif re.search(r'(^\t+|\) )' + re.escape(jump) + r'$', lines[i]):
                    lines[i] = lines[i][:-len(jump)] + turn
                    n += 1
            if not n:
                sys.exit(f'{name}: no way back to loc_{label}')
            done[label] = n
        k = end
    if not done:
        return text, done
    have = next((i for i, l in enumerate(lines) if l == DECLARE), None)
    if undo:
        if have is not None:
            lines[have] = ''
    elif have is None:
        start = next(i for i, l in enumerate(lines) if l.startswith('DEFINE_REX_FUNC('))
        blank = next((i for i in range(start - 1, -1, -1) if lines[i].strip() == ''), None)
        if blank is None:
            sys.exit('no empty line for the declaration')
        lines[blank] = DECLARE
    return '\n'.join(lines), done


def main():
    d = sys.argv[1]
    check, undo = '--check' in sys.argv, '--undo' in sys.argv
    found, changed = {}, 0
    for path in sorted(glob.glob(os.path.join(d, '*.cpp'))):
        text = open(path, encoding='utf-8', newline='').read()
        if not any('DEFINE_REX_FUNC(%s)' % n in text for n in WAITS):
            continue
        new, done = edit(text, undo)
        found.update(done)
        assert new.count('\n') == text.count('\n')
        if new != text:
            changed += 1
            if not check:
                open(path, 'w', encoding='utf-8', newline='').write(new)
                print(os.path.basename(path), ', '.join(f'loc_{l}: {n}' for l, n in done.items()))
    want = {l for v in WAITS.values() for l in v}
    if want - set(found):
        sys.exit('not found: ' + ', '.join(sorted(want - set(found))))
    print(f'poll_turns: {len(found)} loops, {sum(found.values())} ways back; {changed} files {"to change" if check else "changed"}')
    sys.exit(1 if check and changed else 0)


if __name__ == '__main__':
    main()
