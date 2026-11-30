#!/usr/bin/env python3
"""Recover complete, validated RNPL v7 records into a separate local file."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct


def valid_record(data, start, size, known):
    end = start + size
    if size < 380 or size > 8192 or end > len(data):
        return False
    vs, ps = struct.unpack_from('<QQ', data, start)
    if vs not in known or (ps and ps not in known):
        return False
    at = start + 296
    for _ in range(16):
        used, stride = struct.unpack_from('<BI', data, at)
        if used > 1 or stride > 65536:
            return False
        at += 5
    count = struct.unpack_from('<I', data, at)[0]
    at += 4
    if count > 64:
        return False
    for _ in range(count):
        if at >= end:
            return False
        length = data[at]
        at += 1
        if length > 64 or at + length + 20 > end:
            return False
        if any(c < 32 or c > 126 for c in data[at:at + length]):
            return False
        at += length
        semantic, location, fmt, slot, offset = struct.unpack_from('<5I', data, at)
        # Slot 16 is the renderer's zero-filled fallback vertex stream.
        if semantic > 31 or location > 31 or fmt > 4096 or slot > 16 or offset > 65536:
            return False
        at += 20
    return at == end


def recover(source, destination, glsl):
    if source.resolve() == destination.resolve():
        raise ValueError('Output must be separate from the original list')
    data = source.read_bytes()
    if len(data) < 16 or struct.unpack_from('<4sIII', data) != (b'RNPL', 7, 296, 16):
        raise ValueError('Expected RNPL version 7, 296-byte keys and 16 streams')
    known = {int(m[1], 16) for p in glsl.glob('*.glsl')
             if (m := re.fullmatch(r'(?:vs|ps)_([0-9A-Fa-f]{16})\.glsl', p.name))}
    if not known:
        raise ValueError('No matching shader hashes found')
    at, records, rejected, seen = 16, [], 0, set()
    while at + 4 <= len(data):
        size = struct.unpack_from('<I', data, at)[0]
        if not valid_record(data, at + 4, size, known):
            at += 1
            rejected += 1
            continue
        record = data[at:at + 4 + size]
        digest = hashlib.sha256(record).digest()
        if digest not in seen:
            seen.add(digest)
            records.append(record)
        at += 4 + size
    rejected += len(data) - at
    if not records:
        raise ValueError('No complete validated records recovered')
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(data[:16] + b''.join(records))
    return {'unique_records': len(records), 'rejected_bytes': rejected,
            'source_bytes': len(data), 'output_bytes': destination.stat().st_size}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--glsl', required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(recover(args.source, args.output, args.glsl), indent=2))


if __name__ == '__main__':
    main()
