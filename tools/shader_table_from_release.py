#!/usr/bin/env python3
"""The table of the game's shaders that the NRO is built with (app/out/renut_switch_release/shader_cache_switch.cpp), taken out of an
installed release of the port: which textures, constants and vertex inputs each shader of its deko3d_glsl.bin uses. Making it anew
means translating all 13,964 shaders of the game (tools/switch_shaders_watchdogs.ps1); this way it also fits the shader files of that
release for certain.

  python3 tools/shader_table_from_release.py FOLDER_OF_THE_RELEASE [OUT.cpp]      watchdogs_nx.nro and deko3d_glsl.bin lie there

The three arrays (ShaderCacheEntry, ShaderVertexInput, ShaderLiteral: app/src/renut_engine/gpu/shaders/shader_cache.h) lie in the NRO's
data as the compiler laid them. The first is found by the shaders' hashes, the others by what their records can hold and by how the
first one divides them; every step has to find exactly one place.
"""
import os
import struct
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENTRY = '<Q7I8I8I5I'  # hash; dxil and spirv places (4), spec, vertexFetchMemory, textureFetch; memExport[8]; float[8]; vo vc lo lc flags
SIZE = struct.calcsize(ENTRY)


def main():
    folder = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, 'app', 'out', 'renut_switch_release', 'shader_cache_switch.cpp')
    nro = open(os.path.join(folder, 'watchdogs_nx.nro'), 'rb').read()
    glsl = open(os.path.join(folder, 'deko3d_glsl.bin'), 'rb').read(64 << 20)
    _, _, count, _, table, names, _, _ = struct.unpack_from('<4sIIIIIII', glsl, 0)
    step = (names - table) // count
    hashes = [struct.unpack_from('<Q', glsl, table + step * i)[0] for i in range(count)]

    # the entries: the package's hashes, one record apart, in its order
    found, at = [], nro.find(struct.pack('<Q', hashes[0]))
    while at >= 0:
        if at + SIZE * count <= len(nro) and all(struct.unpack_from('<Q', nro, at + SIZE * k)[0] == hashes[k] for k in range(count)):
            found.append(at)
        at = nro.find(struct.pack('<Q', hashes[0]), at + 1)
    if len(found) != 1:
        sys.exit(f'{len(found)} tables of these shaders in the NRO: not a release of this port, or not of this deko3d_glsl.bin')
    entries = [struct.unpack_from(ENTRY, nro, found[0] + SIZE * k) for k in range(count)]
    first_input, inputs = (np.array([e[k] for e in entries], dtype=np.int64) for k in (24, 25))
    first_literal, literals = (np.array([e[k] for e in entries], dtype=np.int64) for k in (26, 27))
    n_inputs, n_literals = int((first_input + inputs).max()), int((first_literal + literals).max())
    raw = np.frombuffer(nro, dtype=np.uint8)

    # the literals: {register, 4 floats}; the registers of one shader rise
    rising = np.ones(n_literals, dtype=bool)
    rising[first_literal[literals > 0]] = False  # the first of a shader may be lower than the last of the one before
    places = []
    for reach in (4 << 20, 64 << 20):  # they lie close to the entries as a rule
        low, high = max(0, found[0] - reach) & ~7, min(len(raw), found[0] + SIZE * count + reach)
        words = raw[low:low + (high - low) // 4 * 4].view('<u4')
        place = np.nonzero(words[:len(words) - 5 * n_literals] <= 1023)[0]
        for k in range(1, 64):
            place = place[words[place + 5 * k] <= 1023]
        for p in place.tolist():
            regs = words[p:p + 5 * n_literals:5].astype(np.int64)
            if (regs <= 1023).all() and (np.diff(regs)[rising[1:]] > 0).all():
                places.append(low + 4 * p)
        if places:
            break
    if len(places) != 1:
        sys.exit(f'{len(places)} places for the literals')

    # the vertex inputs: {usage, its index, fetch constant, format, flags, stride, offset}; most shaders begin with the position (0)
    starts = np.unique(first_input[inputs > 0])
    best = []
    near = (places[0] - 400000) & ~7
    for shift in (0, 4):
        a = raw[near + shift:near + shift + (places[0] - near - shift) // 8 * 8].reshape(-1, 8)
        good = (a[:, 0] <= 13) & (a[:, 1] <= 15) & (a[:, 2] <= 95) & (a[:, 3] <= 62) & (a[:, 4] <= 7) & (a[:, 5] <= 64) & (a[:, 7] <= 1)
        bad = np.concatenate(([0], np.cumsum(~good)))
        for k in np.nonzero(bad[n_inputs:] == bad[:len(bad) - n_inputs])[0].tolist():
            best.append((float((a[k + starts, 0] == 0).mean()), near + shift + 8 * k))
    best.sort(reverse=True)
    if not best or best[0][0] < 0.4 or len(best) > 1 and best[1][0] > best[0][0] / 2:
        sys.exit(f'no single place for the vertex inputs: {best[:3]}')

    def hexes(v):
        return '{ ' + ', '.join(f'0x{x:X}' for x in v) + ' }'
    text = ['#include "shader_cache.h"', 'ShaderCacheEntry g_shaderCacheEntries[] = {']
    for e in entries:
        text.append(f'\t{{ 0x{e[0]:X}, 0, 0, 0, 0, {e[5]}, 0x{e[6]:X}, 0x{e[7]:X}, {hexes(e[8:16])}, {hexes(e[16:24])}, '
                    f'{e[24]}, {e[25]}, {e[26]}, {e[27]}, 0x{e[28]:X} }},')
    text += ['};', 'ShaderVertexInput g_shaderVertexInputs[] = {']
    for i in range(n_inputs + 1):
        text.append('\t{ %d, %d, %d, %d, %d, %d, %d },' % struct.unpack_from('<6BH', nro, best[0][1] + 8 * i))
    text += ['};', 'ShaderLiteral g_shaderLiterals[] = {']
    for i in range(n_literals + 1):
        r, *v = struct.unpack_from('<5I', nro, places[0] + 20 * i)
        text.append(f'\t{{ {r}, {hexes(v)} }},')
    text += ['};', 'const uint8_t g_compressedSpirvCache[] = {0};  // no SPIR-V (deko3d reads none)', 'const size_t g_spirvCacheCompressedSize = 0;',
             'const size_t g_spirvCacheDecompressedSize = 0;', f'const size_t g_shaderCacheEntryCount = {count};',
             'extern const uint32_t g_shaderCacheLayout = 7;', '']
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w', newline='\n') as f:
        f.write('\n'.join(text))
    print(f'shader_table_from_release: {count} shaders, {n_inputs} vertex inputs, {n_literals} literals -> {out}')


if __name__ == '__main__':
    main()
