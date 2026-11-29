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
    offset = 0
    while offset < CODE_START - BASE:
        start = offset
        slots = []
        while offset < CODE_START - BASE:
            value = struct.unpack_from('>I', image, offset)[0]
            if not (CODE_START <= value < CODE_END and value % 4 == 0):
                break
            slots.append(value)
            offset += 4
        offset += 4
        if len(slots) < 3 or sum(value in registered for value in slots) * 2 < len(slots):
            continue
        for slot, address in enumerate(slots):
            if address in registered:
                continue
            previous = struct.unpack_from('>I', image, address - BASE - 4)[0]
            boundary = (previous in (0, 0x4E800020, 0x4E800420) or
                        previous >> 26 == 18 and previous & 1 == 0)
            if boundary:
                candidates.setdefault(address, []).append(BASE + start + slot * 4)
    if args.write:
        path = ROOT / 'app/watchdogs_functions.toml'
        text = path.read_text()
        present = {int(value, 16) for value in re.findall(r'^0x([0-9A-F]+) =', text, re.M)}
        additions = sorted(candidates.keys() - present)
        if additions:
            text += '\n' + '\n'.join(f'0x{address:08X} = {{}}' for address in additions) + '\n'
            path.write_text(text)
    print(json.dumps({'missing_pointer_table_entrypoints': {
        f'0x{address:08X}': [f'0x{pointer:08X}' for pointer in pointers]
        for address, pointers in sorted(candidates.items())}, 'runtime_verified': False}, indent=2))


if __name__ == '__main__':
    main()
