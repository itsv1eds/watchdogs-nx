#!/usr/bin/env python3
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parents[1]
BASE = 0x82000000
CODE_START = 0x82400000
CODE_END = 0x83FA24F4


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    expected = json.loads((ROOT / 'app/watchdogs_d3d_map.json').read_text())['game_xex_sha256']
    if hashlib.sha256((ROOT / 'out/game_base/game.xex').read_bytes()).hexdigest() != expected:
        raise SystemExit('Unsupported base executable')
    image = (ROOT / 'out/game_base_image.bin').read_bytes()
    registered = {int(value, 16) for value in re.findall(
        r'SetFunction\(0x([0-9A-F]+)',
        (ROOT / 'app/generated/game/watchdogs_register.cpp').read_text())}
    candidates = {}
    for offset in range(CODE_START - BASE, CODE_END - BASE - 28, 4):
        word = struct.unpack_from('>I', image, offset)[0]
        if (word >> 26 != 15 or (word >> 16) & 31 or
                not (0x8240 <= word & 0xFFFF <= 0x83FA)):
            continue
        register = (word >> 21) & 31
        high = (word & 0xFFFF) << 16
        for distance in range(4, 29, 4):
            next_word = struct.unpack_from('>I', image, offset + distance)[0]
            opcode = next_word >> 26
            rt, ra, low = (next_word >> 21) & 31, (next_word >> 16) & 31, next_word & 0xFFFF
            target = None
            if opcode == 14 and ra != 0 and ra == register:
                target = (high + (low if low < 0x8000 else low - 0x10000)) & 0xFFFFFFFF
            if opcode == 24 and rt == register:
                target = high | low
            if target is not None:
                if (CODE_START <= target < CODE_END and target % 4 == 0 and
                        target not in registered and abs(target - (BASE + offset + distance)) >= 0x1000):
                    previous = struct.unpack_from('>I', image, target - BASE - 4)[0]
                    boundary = (previous in (0, 0x4E800020, 0x4E800420) or
                                previous >> 26 == 18 and previous & 1 == 0)
                    if boundary:
                        candidates.setdefault(target, []).append([BASE + offset, BASE + offset + distance])
                break
            if opcode in (14, 15, 32, 34, 40, 42, 58):
                if rt == register or opcode == 58 and next_word & 3 == 1 and ra == register:
                    break
            elif opcode in (36, 38, 44, 52, 54, 48, 50):
                pass
            elif opcode == 62 and next_word & 3 == 0:
                pass
            else:
                break
    if args.write:
        path = ROOT / 'app/watchdogs_functions.toml'
        text = path.read_text()
        present = {int(value, 16) for value in re.findall(r'^0x([0-9A-F]+) =', text, re.M)}
        additions = sorted(candidates.keys() - present)
        if additions:
            text += '\n' + '\n'.join(f'0x{address:08X} = {{}}' for address in additions) + '\n'
            path.write_text(text)
    print(json.dumps({'missing_materialized_entrypoints': {
        f'0x{address:08X}': [[f'0x{value:08X}' for value in pair] for pair in pairs]
        for address, pairs in sorted(candidates.items())}, 'runtime_verified': False}, indent=2))


if __name__ == '__main__':
    main()
