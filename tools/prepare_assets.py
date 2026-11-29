#!/usr/bin/env python3
"""Prepare a private APFS clone of the supplied WD directory on macOS."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('release', type=Path, help='Extracted game folder, or its parent containing WD')
    args = ap.parse_args()
    source = args.release.resolve()
    if (source / 'WD/game.xex').is_file():
        source /= 'WD'
    assert (source / 'game.xex').is_file(), 'game.xex is required'
    expected = json.loads((ROOT / 'app/watchdogs_d3d_map.json').read_text())['game_xex_sha256']
    assert hashlib.sha256((source / 'game.xex').read_bytes()).hexdigest() == expected, \
        'Unsupported executable revision; see docs/porting-notes.md'
    target = ROOT / 'out/game_base'
    target.parent.mkdir(exist_ok=True)
    if not target.exists():
        subprocess.run(['cp', '-cR', str(source), str(target)], check=True)
    assert hashlib.sha256((source / 'game.xex').read_bytes()).digest() == hashlib.sha256(
        (target / 'game.xex').read_bytes()).digest(), 'Existing working XEX differs from the input'
    assets = ROOT / 'app/assets'
    if assets.is_symlink():
        assert assets.resolve() == target.resolve(), 'assets points to another directory'
    else:
        assert not assets.exists(), 'assets already exists'
        assets.symlink_to('../out/game_base', target_is_directory=True)
    print(f'Working game copy: {target}')
    print('Entrypoint: game.xex; TU4 is not applied by this script')


if __name__ == '__main__':
    main()
