# Building from source

The repository is now a self-contained tree (`sdk/`, `app/`, `tools/`, `shaders/`). No `vendor/rehatched-base` checkout is required. Current host workflow is Apple Silicon macOS with devkitPro (`devkitA64`, `libnx`, `deko3d`).

## Prerequisites

- Apple Clang / Xcode Command Line Tools (C++23), CMake 3.25+, Ninja.
- Python 3.14 (Homebrew `/opt/homebrew/bin/python3` for `tomllib` and `compression.zstd`) + `numpy` and `xxhash` (wrapped by `tools/pyshim/python3`).
- Host `spirv-cross`, `zstd`, and devkitPro (`/opt/devkitpro`, `devkitA64`, `libnx`, `deko3d`, `switch-ffmpeg`).
- Your own Xbox 360 copy of *Watch Dogs* (`555308B7`) + **Title Update 4 (`game.xex 0.0.4.2`, Media ID `714CDC0C`)**.

## 1. Host codegen & 89-step post-processing

Build macOS `rexglue` from `sdk/` (to `out/rexglue-mac`), then generate and instrument `app/generated/`:

```sh
./out/rexglue-mac codegen app/renut_manifest.toml
./tools/pyshim/python3 tools/embed_watchdogs_assets.py
RENUT_POST_JOBS=8 ./tools/pyshim/python3 tools/post_codegen.py
./tools/pyshim/python3 tools/poll_turns.py app/generated --check
```

`post_codegen.py` runs `poll_turns.py`, `store_cards.py`, `card_groups.py`, `localize_native.py`, `lr_preserve.py`, `r1_preserve.py`, `inline_leaves.py`, `tail_calls.py`, `byte_loops.py`, `interlocked.py`, `late_forms.py`, and `tiny_calls.py`.

## 2. Translate 13,964 shaders & pack BDKC v2 cache

Translate `out/assets/shader_containers` through `XenosRecomp` → SPIR-V → `tools/deko3d_shaders.py` → `tools/deko3d_glsl_opt.py` (67 passes), package `app/out/renut_switch/deko3d_glsl.bin` + `deko3d_glsl_switch.cpp` + `shader_cache_switch.cpp`, compile generic/runtime variants with host `uam` (`app/thirdparty/uam`, `UAM_BANJO_FLAGS=1471`, `UAM_TIMEOUT=30`), train a 128 KiB ZSTD dictionary (`tools/deko3d_dksh_dict.py`), pack `out/deko3d_shaders/deko3d_shaders.bin`, and build/check its sidecar index:

```sh
./tools/pyshim/python3 tools/deko3d_cache_index.py out/deko3d_shaders/deko3d_shaders.bin --check
```

## 3. Two-phase Switch PGO+LTO build

Pass `-DRENUT_PREBUILT_HOST_SHADERS=out/switch/renut_gpu/host_shaders` if reusing prebuilt host shader headers (`.spirv.h` / `.deko3d.h`). Keep `-DBANJO_RENUT_RELEASE_SHADERS=OFF` to embed `deko3d_glsl.bin` in `.rodata`.

```sh
B=app/out/switch-release
NM=/opt/devkitpro/devkitA64/bin/aarch64-none-elf-gcc-nm
# Configure with devkitA64 toolchain, -DBANJO_SWITCH_LTO=ON, -DBANJO_PGO=use, -DKATAMARI_BUILTIN_CONFIG=ON
# Phase 1: build all non-renut_recomp object targets
OWN=$(ninja -C "$B" -t targets all | sed -nE 's/^(CMakeFiles\/[^:]*\.(obj|o)): .*/\1/p' | grep -v renut_recomp)
ninja -C "$B" -j8 $OWN
# Rewrite direct calls targeting hooked PPC functions
./tools/pyshim/python3 tools/check_hook_calls.py --build "$B" --nm "$NM" --fix
# Phase 2: build renut_recomp + LTO link + elf2nro
ninja -C "$B" -j8 renut
```

## 4. SD staging layout

Copy only these four files to `sdmc:/switch/watchdogs-nx/` alongside your game files (`game_root/` + `update/` + `dlc/`, or `disc1/` + `disc2/` + `Update/` + `dlc/`):

- `watchdogs.nro` (from `app/out/switch-release/renut.nro`)
- `watchdogs.toml` (from `app/watchdogs_switch.toml`)
- `deko3d_shaders.bin`
- `deko3d_shaders.bin.idx`

Do **not** copy an external `deko3d_glsl.bin` beside `watchdogs.nro` when `BANJO_RENUT_RELEASE_SHADERS=OFF`, and remove any old `deko3d_runtime.bin`.

## 5. Public-tree check

```sh
python3 tools/check_public_tree.py
python3 tools/check_public_tree.py --all
```

Legacy mapping/diagnostic scripts under `tools/` remain available for reference.
