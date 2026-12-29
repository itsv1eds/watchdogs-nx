#!/usr/bin/env python3
"""Watch Dogs' last pass over the scene (ps_3C94432C151B33B4: the console's FXAA, which also stretches the 1152x648 picture to
1280x720) with the sharpness the stretching takes away put back: the difference of the pixel and its four half-texel corners, which
the pass reads anyway, is added to its result, within a little more than those five samples span (no halos), the less the stronger the
contrast is, and half as much on the edges the FXAA smooths (they would get their steps back). By the green alone, which stands for the
brightness as in the FXAA itself, the same for all three colours: a third of the work, and no coloured fringes. No texture read more.

  python3 tools/sharp_final_pass.py --uam UAM --variants new_strong.rec.variants.txt --out FILE [--amount 1.3] [--edges 0.5] [--over 0.1]

The records keep the ORIGINAL variants' keys (the console looks a shader up by its unchanged GLSL): tools/dksh_merge.py puts them over
a deko3d_shaders.bin, and the pack without them has the game's own pass again.
"""
import argparse
import concurrent.futures as cf
import os
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'pyshim'))
import deko3d_variant_cache as vc  # noqa: E402

STEM = 'ps_3C94432C151B33B4'
ap = argparse.ArgumentParser()
ap.add_argument('--uam', required=True)
ap.add_argument('--flags', default='13708735')
ap.add_argument('--variants', required=True)
ap.add_argument('--out', required=True)
ap.add_argument('--amount', type=float, default=1.3)
ap.add_argument('--edges', type=float, default=0.5)
ap.add_argument('--over', type=float, default=0.1)
ap.add_argument('--glsl', default=os.path.join(ROOT, 'out', 'deko3d_shaders', 'glsl_opt'))
a = ap.parse_args()

base = open(os.path.join(a.glsl, STEM + '.glsl'), encoding='utf-8').read()
lines = base.split('\n')
at = [i for i, l in enumerate(lines) if l.startswith('    vec3 _1129 = ')]
assert len(at) == 1 and lines[at[0]].rstrip().endswith(';'), 'not the shader this was made for'
for name in ('_156', '_288', '_341', '_394', '_447'):
    assert sum(l.lstrip('{ ').startswith(f'vec4 {name} = textureLod(dk_tex_b0,') for l in lines) == 1, name
assert sum(l.startswith('    bool _516 = ') for l in lines) == 1  # the pixel lies on an edge the FXAA smooths
lines.insert(at[0] + 1, f'''    float wd_corners = ((_288.y + _341.y) + (_394.y + _447.y)) * 0.25;
    float wd_lo = min(min(_156.y, _1129.y), min(min(_288.y, _341.y), min(_394.y, _447.y)));
    float wd_hi = max(max(_156.y, _1129.y), max(max(_288.y, _341.y), max(_394.y, _447.y)));
    float wd_amount = clamp(wd_lo / max(wd_hi, 0.004), 0.0, 1.0) * (_516 ? {a.amount * a.edges:.6f} : {a.amount:.6f});
    float wd_over = (wd_hi - wd_lo) * {a.over:.6f};
    float wd_add = clamp(_1129.y + ((_156.y - wd_corners) * wd_amount), wd_lo - wd_over, wd_hi + wd_over) - _1129.y;
    _1129 = max(_1129 + vec3(wd_add), vec3(0.0));''')
sharp = '\n'.join(lines)

items = {}
for line in open(a.variants, encoding='utf-8'):
    stem, _, pairs = line.strip().partition(' ')
    if stem == STEM:
        defines = ''.join('#define SPIRV_CROSS_CONSTANT_ID_%s %su\n' % tuple(p.split('=')) for p in pairs.split(',') if p)
        items[vc.fnv1a64(vc.variant_text(base, defines).encode())] = vc.variant_text(sharp, defines)
env = dict(os.environ, UAM_BANJO_FLAGS=a.flags)


def make(key):
    with tempfile.TemporaryDirectory(prefix='uam_') as d:
        src, dst = os.path.join(d, 'v.glsl'), os.path.join(d, 'v.dksh')
        open(src, 'w', encoding='utf-8', newline='\n').write(items[key])
        r = subprocess.run([a.uam, '-s', 'frag', '-o', dst, src], capture_output=True, env=env, text=True)
        if r.returncode or not os.path.exists(dst):
            return key, None, (r.stderr or r.stdout)[-400:]
        return key, open(dst, 'rb').read(), ''


failed = 0
with open(a.out, 'wb') as f, cf.ThreadPoolExecutor(8) as ex:
    for key, code, note in ex.map(make, items):
        if code is None:
            failed += 1
            print(f'failed {key:016X}: {note}')
            continue
        f.write(struct.pack('<QI', key, len(code)) + code)
print(f'{len(items) - failed} variants of {STEM} made, {failed} failed: {a.out}')
sys.exit(1 if failed else 0)
