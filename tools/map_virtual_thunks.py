#!/usr/bin/env python3
import argparse
import json
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    image = (ROOT / 'out/game_base_image.bin').read_bytes()
    registered = {int(value, 16) for value in re.findall(
        r'SetFunction\(0x([0-9A-F]+)',
        (ROOT / 'app/generated/game/watchdogs_register.cpp').read_text())}
    data_pointers = {item[0] for item in struct.iter_unpack('>I', image[:0x400000])}
    candidates = []
    for offset in range(0x400000, min(len(image) - 31, 0x1FA24F4), 4):
        first = struct.unpack_from('>I', image, offset)[0]
        scratch = (first >> 21) & 31
        if (first >> 26 != 32 or scratch not in (11, 12) or
                (first >> 16) & 31 not in (3, 4) or first & 0xFFFF):
            continue
        previous = struct.unpack_from('>I', image, offset - 4)[0]
        address = 0x82000000 + offset
        boundary = (previous in (0, 0x4E800020, 0x4E800420) or
                    previous >> 26 == 18 and previous & 1 == 0)
        if not boundary and address not in data_pointers:
            continue
        cursor = offset + 4
        for _ in range(4):
            word = struct.unpack_from('>I', image, cursor)[0]
            target, source = (word >> 21) & 31, (word >> 16) & 31
            if word >> 26 == 32 and source == scratch and target in (10, 11, 12):
                break
            immediate = word >> 26 == 14 and 3 <= target <= 10 and source == 0
            move = (word & 0xFC0007FF == 0x7C000378 and
                    3 <= source <= 10 and 3 <= target <= 10 and
                    (word >> 11) & 31 == target)
            if not (immediate or move):
                break
            cursor += 4
        else:
            continue
        load_slot, counter, branch = struct.unpack_from('>3I', image, cursor)
        if (load_slot >> 26 == 32 and (load_slot >> 16) & 31 == scratch and
                (load_slot >> 21) & 31 in (10, 11, 12) and load_slot & 3 == 0 and
                (load_slot & 0xFFFF) < 0x4000 and
                counter == (0x7C0903A6 | (((load_slot >> 21) & 31) << 21)) and
                branch == 0x4E800420):
            address = 0x82000000 + offset
            if address not in registered:
                candidates.append(address)
    if args.write:
        path = ROOT / 'app/watchdogs_functions.toml'
        text = path.read_text()
        present = {int(value, 16) for value in re.findall(r'^0x([0-9A-F]+) =', text, re.M)}
        additions = [address for address in candidates if address not in present]
        if additions:
            text += '\n' + '\n'.join(f'0x{address:08X} = {{}}' for address in additions) + '\n'
            path.write_text(text)
    print(json.dumps({'missing_virtual_dispatch_thunks': [f'0x{x:08X}' for x in candidates],
                      'runtime_verified': False}, indent=2))


if __name__ == '__main__':
    main()
