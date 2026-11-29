#!/usr/bin/env python3
import argparse
import collections
import importlib.util
import json
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parents[1]
BASE = 0x82000000


def load_matcher():
    path = ROOT / 'vendor/rehatched-base/tools/d3d_match.py'
    spec = importlib.util.spec_from_file_location('reference_matcher', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def executable_ranges(image):
    pe = struct.unpack_from('<I', image, 60)[0]
    assert image[pe:pe + 4] == b'PE\0\0'
    count = struct.unpack_from('<H', image, pe + 6)[0]
    start = pe + 24 + struct.unpack_from('<H', image, pe + 20)[0]
    result = []
    for i in range(count):
        row = start + i * 40
        size, rva = struct.unpack_from('<II', image, row + 8)
        if struct.unpack_from('<I', image, row + 36)[0] & 0x20000000:
            result.append((BASE + rva, BASE + rva + size))
    return result


def words_at(image, start, count):
    return struct.unpack_from('>%dI' % count, image, start - BASE)


def find_state_table(image, reference, address, count, ranges):
    defaults = [words_at(reference, address + i * 12 + 8, 1)[0] for i in range(count)]
    candidates = []
    for offset in range(0, len(image) - count * 12, 4):
        if struct.unpack_from('>I', image, offset + 8)[0] != defaults[0]:
            continue
        getter, setter = struct.unpack_from('>II', image, offset)
        if not all(any(lo <= value < hi for lo, hi in ranges) for value in (getter, setter)):
            continue
        if all(struct.unpack_from('>I', image, offset + i * 12 + 8)[0] == defaults[i]
               for i in range(1, count)):
            pointers = [words_at(image, BASE + offset + i * 12, 2) for i in range(count)]
            if all(any(lo <= value < hi for lo, hi in ranges)
                   for pair in pointers for value in pair):
                candidates.append(BASE + offset)
    if len(candidates) != 1:
        raise ValueError('State table search is ambiguous: ' + str(candidates))
    return candidates[0]


def target(word, address):
    op = word >> 26
    if op not in (16, 18):
        return None
    bits = 26 if op == 18 else 16
    displacement = word & ((1 << bits) - 4)
    if displacement & (1 << (bits - 1)):
        displacement -= 1 << bits
    return (displacement if word & 2 else address + displacement) & 0xffffffff


def unique_blob(image, reference, address, size):
    blob = reference[address - BASE:address - BASE + size]
    matches = []
    cursor = 0
    while True:
        offset = image.find(blob, cursor)
        if offset < 0:
            break
        if offset % 4 == 0:
            matches.append(BASE + offset)
        cursor = offset + 1
    if len(matches) != 1:
        raise ValueError('Data blob search is ambiguous: ' + str(matches))
    return matches[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--output', type=Path, default=ROOT / 'out/d3d-map.json')
    ap.add_argument('--instruction-diffs', action='store_true',
                    help='Include instruction-word differences in a local diagnostic report')
    args = ap.parse_args()
    matcher = load_matcher()
    hooks = {}
    folder = ROOT / 'vendor/rehatched-base/app/src/renut_engine/gpu/d3d/hooks'
    for path in sorted(folder.glob('*.cpp')):
        for line_no, line in enumerate(path.read_text().splitlines(), 1):
            hit = re.match(r'BANJO_RENUT_HOOK\(sub_([0-9A-F]+),\s*(.*?)\);', line)
            raw = re.match(r'BANJO_RENUT_HOOK_RAW\(sub_([0-9A-F]+)\)', line)
            if hit or raw:
                address = int((hit or raw).group(1), 16)
                hooks[address] = {'handler': hit.group(2) if hit else 'raw_' + raw.group(1),
                                  'source': path.name, 'line': line_no, 'raw': bool(raw)}
    ref_image = (ROOT / 'out/reference-ab-image.bin').read_bytes()
    image = (ROOT / 'out/game_base_image.bin').read_bytes()
    ref_starts = matcher.function_starts(str(ROOT / 'vendor/rehatched-base/app/generated'))
    starts = matcher.function_starts(str(ROOT / 'app/generated/game'))
    ranges = executable_ranges(image)
    index = collections.defaultdict(list)
    lengths = {}
    for i, address in enumerate(starts):
        if not any(lo <= address < hi for lo, hi in ranges):
            continue
        end = starts[i + 1] if i + 1 < len(starts) else address + matcher.MAX_INSNS * 4
        count = min((end - address) // 4, matcher.MAX_INSNS)
        words = words_at(image, address, count)
        signature = tuple(matcher.token(w) for w in words)
        index[signature].append(address)
        lengths[address] = count
    ref = matcher.functions(ref_image, ref_starts)
    data = {}
    for name, address, size in [('viewport', 0x8202C36C, 24),
                                ('format_table', 0x8202C448, 128),
                                ('device_caps', 0x8202C658, 0x130)]:
        data[name] = {'reference': '0x%08X' % address,
                      'address': '0x%08X' % unique_blob(image, ref_image, address, size),
                      'bytes_compared': size}
    tables = {}
    for kind, address, count in [('Render', 0x8273C278, 101), ('Sampler', 0x8273C738, 20)]:
        tables[kind] = {'reference': address,
                        'address': find_state_table(image, ref_image, address, count, ranges),
                        'entries': count}
    mappings = {}
    for address, hook in hooks.items():
        signature = tuple(ref.get(address, []))
        candidates = index.get(signature, []) if signature else []
        hook.update({'reference': '0x%08X' % address,
                     'instructions_compared': len(signature),
                     'candidates': ['0x%08X' % a for a in candidates],
                     'status': 'unresolved'})
        if len(candidates) == 1 and len(signature) >= 8:
            mappings[address] = candidates[0]
            hook['status'] = 'unique_instruction_shape'
        if signature:
            reference_words = words_at(ref_image, address, len(signature))
            literal_matches = [a for a in candidates
                               if all(x == y or x >> 26 in (16, 18)
                                      for x, y in zip(reference_words, words_at(image, a, len(signature))))]
            if len(literal_matches) == 1:
                mappings[address] = literal_matches[0]
                hook['status'] = 'unique_literal_code'
        if hook['handler'] == 'D3DDevice_GetDeviceCaps_hook' and len(candidates) == 1:
            destination = candidates[0]
            first, _, third = words_at(image, destination, 3)
            assert first >> 26 == 15 and third >> 26 == 14
            low = third & 0xffff
            low = low - 0x10000 if low & 0x8000 else low
            loaded_address = (((first & 0xffff) << 16) + low) & 0xffffffff
            if loaded_address != int(data['device_caps']['address'], 16):
                raise ValueError('GetDeviceCaps does not reference the verified caps table')
            mappings[address] = destination
            hook['status'] = 'instruction_shape_and_data_reference'
        state = re.fullmatch(r'(Get|Set)(Render|Sampler)StateHook<(\d+)>', hook['handler'])
        if state:
            operation, kind, number = state.groups()
            table = tables[kind]
            field = 0 if operation == 'Get' else 4
            row = int(number) * 12 + field
            expected = words_at(ref_image, table['reference'] + row, 1)[0]
            if expected != address:
                raise ValueError('Reference hook does not match its state table: ' + hook['handler'])
            destination = words_at(image, table['address'] + row, 1)[0]
            if '0x%08X' % destination not in hook['candidates']:
                raise ValueError('State function changed its instruction shape: ' + hook['handler'])
            mappings[address] = destination
            hook['status'] = 'state_table_and_instruction_shape'
    edges = collections.defaultdict(set)
    for address, destination in mappings.items():
        count = len(ref[address])
        rw = words_at(ref_image, address, count)
        dw = words_at(image, destination, count)
        for i, (a, b) in enumerate(zip(rw, dw)):
            ta, tb = target(a, address + i * 4), target(b, destination + i * 4)
            if ta is not None and tb is not None and ta in ref:
                if matcher.token(a) == matcher.token(b):
                    edges[ta].add(tb)
    for address, hook in hooks.items():
        evidence = edges.get(address, set())
        if len(evidence) == 1:
            candidate = next(iter(evidence))
            if '0x%08X' % candidate in hook['candidates']:
                mappings[address] = candidate
                if hook['status'] not in ('state_table_and_instruction_shape', 'unique_literal_code'):
                    hook['status'] = 'instruction_shape_and_call_edge'
        if address in mappings:
            destination = mappings[address]
            count = len(ref[address])
            rw, dw = words_at(ref_image, address, count), words_at(image, destination, count)
            changes = [{'offset': i * 4, 'reference_word': '0x%08X' % a,
                        'game_word': '0x%08X' % b} for i, (a, b) in enumerate(zip(rw, dw))
                       if a != b and a >> 26 not in (16, 18)]
            branch_layout_equal = True
            for i, (a, b) in enumerate(zip(rw, dw)):
                ta, tb = target(a, address + i * 4), target(b, destination + i * 4)
                if ta is not None and address <= ta < address + count * 4:
                    branch_layout_equal &= tb is not None and ta - address == tb - destination
            if not branch_layout_equal:
                raise ValueError('Matched function changed its internal branch layout: ' + hook['handler'])
            hook.update({'address': '0x%08X' % destination,
                         'internal_branch_layout_equal': branch_layout_equal,
                         'identical_except_branches': not changes})
            if args.instruction_diffs:
                hook['non_branch_word_changes'] = changes
    counts = collections.Counter(h['status'] for h in hooks.values())
    report = {'game_xex_sha256': '542fb28a8440839b837629c98c4a3f558387ef7c9251006b4d34985399ee477b',
              'reference_commit': 'e54087eeb70d75a3fab680ec87b1ea65cd1877e7',
              'maximum_instructions': matcher.MAX_INSNS,
              'runtime_verified': False, 'hooks_enabled': False,
              'global_data': data,
              'state_tables': {kind: {key: ('0x%08X' % value if key != 'entries' else value)
                                     for key, value in table.items()} for kind, table in tables.items()},
              'counts': dict(counts), 'hooks': list(hooks.values())}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(counts, indent=2), flush=True)


if __name__ == '__main__':
    main()
