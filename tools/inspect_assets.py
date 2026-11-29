#!/usr/bin/env python3
"""Read-only Watch Dogs FAT3 inventory and Xenos shader extraction.

FAT3 v8 field layout reference: gibbed/Gibbed.Disrupt,
projects/Gibbed.Disrupt.FileFormats/Big/EntrySerializerV08.cs.
Shader container validation uses the vendored rehatched-nx tool.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct
import sys

import xxhash

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'vendor/rehatched-base/tools'))
from renut_shader_dump import find_shader_headers


def read_fat(path):
    raw = path.read_bytes()
    magic, version, flags, count = struct.unpack_from('<4I', raw)
    if magic != 0x46415433 or version != 8:
        raise ValueError(f'Unsupported FAT3: {magic:08X}, version {version}')
    assert len(raw) >= 16 + 16 * count + 4, 'Truncated FAT entry table'
    entries = []
    for i in range(count):
        a, b, c, d = struct.unpack_from('<4I', raw, 16 + i * 16)
        entries.append({'name_hash': f'{a:08X}', 'uncompressed_size': b >> 3,
                        'compression': b & 7, 'offset': (d << 3) | (c >> 29),
                        'compressed_size': c & 0x1FFFFFFF})
    return {'version': version, 'platform': flags & 255,
            'compression_version': (flags >> 8) & 255,
            'entry_count': count, 'trailing_bytes': len(raw) - (20 + 16 * count),
            'entries': entries}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('game_root', type=Path)
    ap.add_argument('--out', type=Path, default=ROOT / 'out/assets')
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    archives = []
    for fat in sorted(args.game_root.rglob('*.fat')):
        item = {'path': fat.relative_to(args.game_root).as_posix()}
        try:
            item.update(read_fat(fat))
            dat = fat.with_suffix('.dat')
            if dat.is_file():
                length = dat.stat().st_size
                assert all(e['offset'] + e['compressed_size'] <= length for e in item['entries'])
                item['dat_size'] = length
            item['compression_counts'] = dict(Counter(e['compression'] for e in item['entries']))
        except (ValueError, AssertionError, struct.error) as error:
            item['error'] = str(error) or 'Invalid FAT entry sizes or archive bounds'
        archives.append(item)
    (args.out / 'archives.json').write_text(json.dumps(archives, indent=2) + '\n')
    binary = (args.game_root / 'shadersobj.dat').read_bytes()
    shader_dir = args.out / 'shader_containers'
    shader_dir.mkdir(exist_ok=True)
    shaders = {}
    offsets = find_shader_headers(binary, aligned=False)
    for offset in offsets:
        virt, phys = struct.unpack_from('>II', binary, offset + 4)
        blob = binary[offset:offset + virt + phys]
        assert len(blob) == virt + phys
        digest = xxhash.xxh3_64_hexdigest(blob)
        stage = 'vs' if binary[offset + 3] & 1 else 'ps'
        name = f'{stage}_{digest}.bin'
        path = shader_dir / name
        if path.exists():
            assert path.read_bytes() == blob
        else:
            path.write_bytes(blob)
        shaders.setdefault(digest, {'file': name, 'offset': offset, 'size': len(blob),
                                     'sha256': hashlib.sha256(blob).hexdigest()})
    report = {'containers': len(offsets), 'unique': len(shaders),
              'stages': dict(Counter(s['file'][:2] for s in shaders.values())), 'shaders': shaders}
    (args.out / 'shaders.json').write_text(json.dumps(report, indent=2) + '\n')
    print(f'{len(archives)} FAT archives inspected; {len(offsets)} shader containers, '
          f'{len(shaders)} unique: {report["stages"]}')


if __name__ == '__main__':
    main()
