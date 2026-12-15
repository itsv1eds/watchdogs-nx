#!/usr/bin/env python3
import json
import hashlib
from pathlib import Path
import re
import shutil

from renderer_scanout import adapt_scanout

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'vendor/rehatched-base/app/src/renut_engine/gpu'
DEST = ROOT / 'out/runtime/src/renut_engine/gpu'


def extract_declaration(text, start):
    depth = 0
    quoted = False
    escaped = False
    comment = None
    i = start
    while i < len(text):
        char = text[i]
        pair = text[i:i + 2]
        if comment == 'line':
            if char == '\n':
                comment = None
        elif comment == 'block':
            if pair == '*/':
                comment = None
                i += 1
        elif quoted:
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == '"':
                quoted = False
        elif pair in ('//', '/*'):
            comment = 'line' if pair == '//' else 'block'
            i += 1
        elif char == '"':
            quoted = True
        elif char in '({[':
            depth += 1
        elif char in ')}]':
            depth -= 1
        elif char == ';' and depth == 0:
            return text[start:i + 1]
        i += 1
    raise ValueError('Unterminated cvar declaration')


def prepare_keys():
    needed = set(json.loads((ROOT / 'app/watchdogs_runtime_keys.json').read_text()))
    declarations = {}
    for path in sorted((ROOT / 'vendor/rehatched-base/app/src').rglob('*.cpp')):
        text = path.read_text()
        for match in re.finditer(r'REXCVAR_DEFINE_\w+\(\s*(\w+)\s*,', text):
            name = match.group(1)
            if name in needed and name not in declarations:
                declarations[name] = extract_declaration(text, match.start())
    missing = needed - declarations.keys()
    if missing:
        raise ValueError('Missing source for shared renderer keys: ' + ', '.join(sorted(missing)))
    text = '#include <rex/cvar.h>\n#include <string>\n#include <thread>\n#include <cstdint>\n\n'
    text += '\n\n'.join(declarations[name] for name in sorted(needed)) + '\n'
    path = ROOT / 'out/runtime/watchdogs_runtime_keys.cpp'
    if not path.exists() or path.read_text() != text:
        path.write_text(text)


def main():
    mapping = json.loads((ROOT / 'app/watchdogs_d3d_map.json').read_text())
    layout = json.loads((ROOT / 'app/watchdogs_gpu_layout.json').read_text())
    thirdparty = ROOT / 'out/runtime/thirdparty'
    target = ROOT / 'vendor/rehatched-base/app/thirdparty'
    thirdparty.parent.mkdir(parents=True, exist_ok=True)
    if thirdparty.is_symlink():
        if thirdparty.resolve() != target.resolve():
            raise ValueError('Unexpected renderer thirdparty symlink')
    elif not thirdparty.exists():
        thirdparty.symlink_to(target, target_is_directory=True)
    else:
        raise ValueError('Renderer thirdparty path is occupied')
    hooks = {h['reference'][2:]: h for h in mapping['hooks']}
    enabled = []
    disabled = []
    retired = []
    relocated = []
    for source in SOURCE.rglob('*'):
        if not source.is_file():
            continue
        relative = source.relative_to(SOURCE)
        path = DEST / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if source.suffix not in ('.cpp', '.h'):
            if not path.exists() or path.read_bytes() != source.read_bytes():
                shutil.copy2(source, path)
            continue
        text = source.read_text()
        if 'WD_RENUT_HOOK' in (SOURCE / 'd3d/hooks/device.cpp').read_text():
            if not path.exists() or path.read_text() != text:
                path.write_text(text)
            continue
        if str(relative) == 'render/surfaces.cpp':
            # The inherited menu detector names N&B's final-composite shader.
            # Watch Dogs never hits it, so it otherwise ignores the configured
            # render height and silently renders every frame at display size.
            # Newer renut_engine handles this natively via asura_renut_scale_without_composite_list.
            old = '    scale = g_frames_without_composite < kMenuFrames ? render_scale : display_scale;'
            if old in text:
                text = text.replace(old, '    scale = render_scale;  // Watch Dogs: honour the configured height in every scene')
            elif 'asura_renut_scale_without_composite_list' not in text:
                raise ValueError('Expected deko3d render-scale selection not found')
        if relative.parts[0] == 'd3d':
            for name, address in layout['globals'].items():
                pattern = r'(constexpr u32 ' + re.escape(name) + r'\s*=\s*)0x[0-9A-Fa-f]+'
                text, count = re.subn(pattern, lambda m: m.group(1) + address, text)
                if count:
                    relocated.append({'file': str(relative), 'name': name, 'address': address})
        if relative.parts[0] == 'd3d':
            for name, offset in layout.get('device_offsets', {}).items():
                pattern = r'(constexpr u32 ' + re.escape(name) + r'\s*=\s*)(?:0x[0-9A-Fa-f]+|[0-9]+)'
                text = re.sub(pattern, lambda m: m.group(1) + offset, text)
        if relative.parts[:2] == ('d3d', 'hooks'):
            for reference, entry in layout['imports'].items():
                old = '__imp__sub_' + reference
                if old not in text:
                    continue
                image = (ROOT / 'out/game_base_image.bin').read_bytes()
                offset = int(entry['address'], 16) - 0x82000000
                code = image[offset:offset + entry['code_size']]
                if hashlib.sha256(code).hexdigest() != entry['code_sha256']:
                    raise ValueError('Renderer import code changed: ' + entry['name'])
                text = text.replace(old, '__imp__sub_' + entry['address'][2:])
            def remap(match):
                macro, address = match.group(1), match.group(2)
                entry = hooks.get(address)
                if entry is None:
                    raise ValueError('Uninventoried active hook: ' + address)
                if entry['status'] == 'unresolved':
                    disabled.append(entry['handler'])
                    return macro.replace('BANJO_RENUT_HOOK', 'BANJO_RENUT_UNHOOKED_HOOK') + '(sub_' + address
                enabled.append(entry['handler'])
                return macro + '(sub_' + entry['address'][2:]
            text = re.sub(r'^(BANJO_RENUT_HOOK(?:_RAW)?)\(sub_([0-9A-F]+)', remap, text, flags=re.M)
            if relative.name == 'shader.cpp':
                vertex = next(h for h in mapping['hooks'] if h['handler'] == 'XGRegisterVertexShader_hook')
                address = vertex['address'][2:]
                observer = ('BANJO_RENUT_HOOK_RAW(sub_' + address + ') {\n'
                            '  const u32 shader = ctx.r3.u32, physical = ctx.r4.u32;\n'
                            '  __imp__sub_' + address + '(ctx, base);\n'
                            '  RegisterGuestShader(shader, physical, false);\n}\n')
                text, count = re.subn(r'^BANJO_RENUT_HOOK\(sub_' + address +
                                     r', XGRegisterVertexShader_hook\);[^\n]*', observer, text, flags=re.M)
                if count != 1:
                    raise ValueError('Vertex shader registration hook not found')
                pixel = layout['pixel_shader_register']
                image = (ROOT / 'out/game_base_image.bin').read_bytes()
                offset = int(pixel['address'], 16) - 0x82000000
                code = image[offset:offset + pixel['code_size']]
                if hashlib.sha256(code).hexdigest() != pixel['code_sha256']:
                    raise ValueError('Pixel shader registration code changed')
                address = pixel['address'][2:]
                text += ('\nBANJO_RENUT_HOOK_RAW(sub_' + address + ') {\n'
                         '  const u32 shader = ctx.r3.u32, physical = ctx.r4.u32;\n'
                         '  __imp__sub_' + address + '(ctx, base);\n'
                         '  RegisterGuestShader(shader, physical, true);\n}\n')
                enabled.append('XGRegisterPixelShader_observer')
        if relative in (Path('d3d/hooks/device.cpp'), Path('d3d/hooks/draw.cpp')):
            image = (ROOT / 'out/game_base_image.bin').read_bytes()
            for entry in (layout['presentation']['swap'], layout['presentation']['disabled_hook']):
                offset = int(entry['address'], 16) - 0x82000000
                code = image[offset:offset + entry['code_size']]
                if hashlib.sha256(code).hexdigest() != entry['code_sha256']:
                    raise ValueError('Presentation code changed: ' + entry['address'])
        if relative == Path('d3d/hooks/draw.cpp'):
            entry = layout['presentation']['disabled_hook']
            old = 'BANJO_RENUT_HOOK(sub_' + entry['address'][2:] + ', ' + entry['handler'] + ');'
            if text.count(old) != 1:
                raise ValueError('Inherited presentation hook not found')
            text = text.replace(old, old.replace('BANJO_RENUT_HOOK', 'BANJO_RENUT_UNHOOKED_HOOK'))
            enabled.remove(entry['handler'])
            retired.append(entry['handler'])
        if relative == Path('d3d/hooks/device.cpp'):
            entries = layout['command_buffers']
            image = (ROOT / 'out/game_base_image.bin').read_bytes()
            for name, entry in entries.items():
                offset = int(entry['address'], 16) - 0x82000000
                code = image[offset:offset + entry['code_size']]
                if hashlib.sha256(code).hexdigest() != entry['code_sha256']:
                    raise ValueError('Command buffer code changed: ' + name)
            allocator = entries['inline_allocator']['address'][2:]
            old = 'BANJO_RENUT_HOOK(sub_' + allocator + ', RingBufferDeviceAllocate_hook);'
            new = 'BANJO_RENUT_HOOK(sub_' + allocator + ', AllocateInlineData_hook);'
            if text.count(old) != 1:
                raise ValueError('Inline allocator hook not found')
            text = text.replace(old, new)
            enabled[enabled.index('RingBufferDeviceAllocate_hook')] = 'AllocateInlineData_hook'
            begin = entries['begin']['address'][2:]
            end = entries['end']['address'][2:]
            run = entries['run']['address'][2:]
            text += ('\nBANJO_RENUT_HOOK_RAW(sub_' + begin + ') {\n'
                     '  const u32 device = ctx.r3.u32, buffer = ctx.r4.u32;\n'
                     '  FlushDeferredVertices(device);\n'
                     '  __imp__sub_' + begin + '(ctx, base);\n'
                     '  if (buffer && !(ctx.r3.u32 & 0x80000000u))\n'
                     '    BeginRecording(device, buffer);\n'
                     '}\n'
                     '\nBANJO_RENUT_HOOK_RAW(sub_' + end + ') {\n'
                     '  FlushDeferredVertices(ctx.r3.u32);\n'
                     '  __imp__sub_' + end + '(ctx, base);\n'
                     '}\n'
                     '\nBANJO_RENUT_HOOK_RAW(sub_' + run + ') {\n'
                     '  const auto* resource = GuestPtr<const be_u32>(ctx.r4.u32);\n'
                     '  if (!resource || (u32(resource[0]) & 15u) != 9u) {\n'
                     '    __imp__sub_' + run + '(ctx, base);\n'
                     '    return;\n'
                     '  }\n'
                     '  D3DDevice_RunCommandBuffer_hook(ctx.r3.u32, ctx.r4.u32, ctx.r5.u32);\n'
                     '}\n')
            signature = 'void D3DDevice_Swap_hook(u32 device_va, u32 front_buffer, u32 /*parameters*/) {'
            new_sig = 'void D3DDevice_Swap_hook(u32 device_va, u32 front_buffer, u32 parameters) {'
            copy = ('\n  std::array<u32, 6> scanout_fetch{};\n'
                    '  std::array<u32, 2> scanout_rect{};\n'
                    '  const u32 scaler_va = parameters ? parameters : (device_va ? device_va + 14044u : 0u);\n'
                    '  if (const auto* sr = scaler_va ? GuestPtr<const be_u32>(scaler_va) : nullptr) {\n'
                    '    const u32 x1 = u32(sr[0]), y1 = u32(sr[1]), x2 = u32(sr[2]), y2 = u32(sr[3]);\n'
                    '    if (x1 == 0u && y1 == 0u && x2 >= 320u && x2 <= 1920u && y2 >= 240u && y2 <= 1080u)\n'
                    '      scanout_rect = {x2, y2};\n'
                    '  }\n'
                    '  const auto* front = GuestPtr<const d3d::BaseTexture>(front_buffer);\n'
                    '  if (front) {\n'
                    '    const TextureFetch fetch = TextureFetch::FromHeader(front->Format);\n'
                    '    for (u32 i = 0; i < 6; ++i) scanout_fetch[i] = fetch.dword[i];\n'
                    '    if (auto* device = GuestPtr<u8>(device_va))\n'
                    '      std::memmove(device + ' + str(layout['presentation']['cached_header_offset']) +
                    ', front, sizeof(d3d::BaseTexture));\n'
                    '  }\n')
            if text.count(signature) != 1:
                raise ValueError('Swap body not found')
            text = text.replace(signature, new_sig + copy)
            text = text.replace('render_thread::QueueFrame([front_buffer, swap_ordinal] {',
                                'render_thread::QueueFrame([front_buffer, swap_ordinal, scanout_fetch, scanout_rect] {')
            lookup = '      image = FrontBufferImageLocked(front_buffer);'
            trace = ('\n      static u32 scanout_logged = 0;\n'
                     '      static u32 scanout_miss_logged = 0;\n'
                     '      if (scanout_logged++ < 8 || (!image.texture && scanout_miss_logged++ < 16))\n'
                     '        RGPU_INFO("[watchdogs scanout] header {:08X}, image {} {}x{}, fetch '
                     '{:08X} {:08X} {:08X} {:08X} {:08X} {:08X}", front_buffer, '
                     'image.texture != nullptr, image.width, image.height, scanout_fetch[0], scanout_fetch[1], '
                     'scanout_fetch[2], scanout_fetch[3], scanout_fetch[4], scanout_fetch[5]);\n')
            if text.count(lookup) != 1:
                raise ValueError('Scanout lookup not found')
            text = text.replace(lookup, lookup + trace)
            enabled.extend(['WatchDogs_BeginCommandBuffer_observer',
                            'WatchDogs_EndCommandBuffer_observer',
                            'WatchDogs_RunCommandBuffer_replay'])
        if relative == Path('render/textures.cpp') and 'SameDataOrTwin' not in text:
            same_data_old = ('bool SameData(const u32 a[6], const u32 b[6]) {\n'
                             '  constexpr u32 kDimensionMask = 0x600u;  // fetch dword 5 bits 9-10\n'
                             '  return a[1] == b[1] && a[2] == b[2] && (a[5] & kDimensionMask) == (b[5] & kDimensionMask);\n'
                             '}')
            same_data_new = ('bool SameData(const u32 a[6], const u32 b[6]) {\n'
                             '  constexpr u32 kDimensionMask = 0x600u;  // fetch dword 5 bits 9-10\n'
                             '  if (a[2] != b[2] || (a[5] & kDimensionMask) != (b[5] & kDimensionMask))\n'
                             '    return false;\n'
                             '  if (a[1] == b[1])\n'
                             '    return true;\n'
                             '  constexpr u32 kFormatMask = 0x3Fu;\n'
                             '  if (((a[1] ^ b[1]) & ~kFormatMask) == 0) {\n'
                             '    const u32 fa = a[1] & kFormatMask;\n'
                             '    const u32 fb = b[1] & kFormatMask;\n'
                             '    if ((fa == 6u && fb == 50u) || (fa == 50u && fb == 6u))\n'
                             '      return true;\n'
                             '  }\n'
                             '  return false;\n'
                             '}')
            if text.count(same_data_old) != 1:
                raise ValueError('SameData body not found in textures.cpp')
            text = text.replace(same_data_old, same_data_new)
            alias_old = ('  if (SameData(resolved->desc, desc))\n'
                         '    return resolved;')
            alias_new = ('  if (SameData(resolved->desc, desc))\n'
                         '    return resolved;\n'
                         '  if (!resolved->words && ((resolved->desc[1] ^ desc[1]) & ~0x3Fu) == 0 &&\n'
                         '      resolved->desc[2] == desc[2] && ((resolved->desc[5] ^ desc[5]) & 0x600u) == 0) {\n'
                         '    const u32 rf = resolved->desc[1] & 0x3Fu;\n'
                         '    const u32 df = desc[1] & 0x3Fu;\n'
                         '    if (rf == 23u && df == 6u)\n'
                         '      return resolved;\n'
                         '  }')
            if text.count(alias_old) != 1:
                raise ValueError('ResolvedAlias SameData check not found in textures.cpp')
            text = text.replace(alias_old, alias_new)
        text = adapt_scanout(text, relative)
        if not path.exists() or path.read_text() != text:
            path.write_text(text)
    report = {'enabled_count': len(enabled), 'unresolved_handlers_not_registered': disabled,
              'relocated_globals': relocated, 'retired_inherited_handlers': retired,
              'device_offsets': layout.get('device_offsets', {}), 'runtime_verified': False}
    (ROOT / 'out/runtime/renderer-preparation.json').write_text(json.dumps(report, indent=2) + '\n')
    prepare_keys()
    print('Prepared Watch Dogs renderer:', len(enabled), 'hooks;', len(relocated), 'global relocations')


if __name__ == '__main__':
    main()
