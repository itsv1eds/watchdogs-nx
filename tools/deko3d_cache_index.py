#!/usr/bin/env python3
"""Build/verify NAME.idx for a BDKC v1 or v2 DKSH shader cache (banjo_renut_deko3d.cpp)."""
import argparse
import struct
import sys

TAG = b'uam110-sw8-bnx4\0'
HEAD = struct.Struct('<4sI16sQQQQQQII')
REC = struct.Struct('<QQ')
AT_MASK = (1 << 40) - 1
ZSTD_MAGIC = b'\x28\xb5\x2f\xfd'
MAX_DICT = 4 << 20


def records_start(data):
    if len(data) < 24 or data[:4] != b'BDKC' or data[8:24] != TAG:
        sys.exit('deko3d_cache_index: not a DKSH cache of this compiler (magic or tag)')
    version = struct.unpack_from('<I', data, 4)[0]
    if version == 1:
        return 24, version
    if version == 2:
        if len(data) < 28:
            sys.exit('deko3d_cache_index: truncated v2 header')
        dict_size = struct.unpack_from('<I', data, 24)[0]
        if dict_size < 8 or dict_size > MAX_DICT or 28 + dict_size > len(data):
            sys.exit(f'deko3d_cache_index: invalid v2 dict_size {dict_size}')
        return 28 + dict_size, version
    sys.exit(f'deko3d_cache_index: unsupported BDKC version {version}')


def magic_ok(magic, size):
    return (magic == b'DKSH' and 64 <= size <= (16 << 20)) or (magic == ZSTD_MAGIC and 16 <= size <= (16 << 20))


def walk(data):
    at, version = records_start(data)
    index = {}
    while at + 16 <= len(data):
        key, size = struct.unpack_from('<QI', data, at)
        if at + 12 + size > len(data) or not magic_ok(data[at + 12:at + 16], size):
            break
        index[key] = (at + 12, size)
        at += 12 + size
    return index, at, version


def make_index(index, end):
    if not index:
        sys.exit('deko3d_cache_index: cache contains 0 valid records')
    records = sorted(((k, o | (s << 40)) for k, (o, s) in index.items()), key=lambda r: r[1] & AT_MASK)
    first, last = records[0], records[-1]
    head = HEAD.pack(b'BDKI', 1, TAG, end, len(records), first[0], last[0], first[1] & AT_MASK, last[1] & AT_MASK,
                     first[1] >> 40, last[1] >> 40)
    return head + b''.join(REC.pack(k, v) for k, v in records)


def check(data, idx):
    records_start(data)
    magic, version, tag, length, count, fk, lk, fa, la, fs, ls = HEAD.unpack_from(idx, 0)
    ok = magic == b'BDKI' and version == 1 and tag == TAG and length <= len(data) and 0 < count < (16 << 20)
    ok = ok and len(idx) == HEAD.size + count * REC.size

    def head_at(at):
        if at < 0 or at + 16 > length:
            return None
        key, size = struct.unpack_from('<QI', data, at)
        return (key, size) if magic_ok(data[at + 12:at + 16], size) else None

    ok = ok and head_at(fa - 12) == (fk, fs) and head_at(la - 12) == (lk, ls) and la + ls == length
    return ok, count, length


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cache')
    ap.add_argument('--out', default=None)
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    out = a.out or a.cache + '.idx'
    data = open(a.cache, 'rb').read()
    if a.check:
        ok, count, length = check(data, open(out, 'rb').read())
        print(f'deko3d_cache_index: {out}: {"matches" if ok else "does NOT match"} the cache ({count} records, {length} bytes)')
        sys.exit(0 if ok else 1)
    index, end, ver = walk(data)
    if end != len(data):
        print(f'deko3d_cache_index: {len(data) - end} trailing bytes after last valid record')
    blob = make_index(index, end)
    open(out, 'wb').write(blob)
    ok, count, length = check(data, blob)
    print(f'deko3d_cache_index: v{ver}, {count} records, {end} bytes -> {out} ({len(blob)} bytes){"" if ok else " CHECK FAILED"}')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
