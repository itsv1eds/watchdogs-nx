# Building from source

This is a development workflow, not a verified fresh-clone installer. The current host is Apple Silicon macOS. Windows, Linux and native desktop game builds are not maintained by these scripts.

## Prerequisites

- Xcode Command Line Tools / Apple Clang with the required C++23 support. Local development used Apple Clang 21.
- CMake 3.25 or later, Ninja and Python 3.
- Host `spirv-cross` and `zstd` commands. `spirv-val` is useful for additional shader validation.
- devkitPro with devkitA64, libnx, Switch portlibs and deko3d. The toolchain defaults to `/opt/devkitpro`, or uses `DEVKITPRO`.
- Your own extracted Xbox 360 game files matching the [supported executable](porting-notes.md).

## 1. Fetch and build the host tools

```sh
bash tools/bootstrap_macos.sh
bash tools/bootstrap_graphics_macos.sh
```

The SDK/base dependency is pinned to `e54087eeb70d75a3fab680ec87b1ea65cd1877e7`. Local patches are applied with checks; unknown dependency changes are not overwritten. The graphics bootstrap fetches DXC from a pinned `renderbag/dxc-bin` revision and builds the Xenos translator and host deko3d tools.

Dependencies are kept under ignored `vendor/`; host build outputs are under ignored `out/`.

## 2. Prepare your game files

```sh
out/python/bin/python tools/prepare_assets.py "/path/to/extracted/game"
```

The folder must contain `game.xex`. A parent folder containing `WD/game.xex` is also accepted. The executable fingerprint is checked before an APFS working clone is made in `out/game_base`; `app/assets` links to that clone. The original files are preserved. This macOS preparation path uses `cp -cR` and requires an APFS destination.

Use the base game revision. TU4 and DLC are not applied by this script.

## 3. Generate PowerPC code

```sh
bash tools/codegen.sh --ignore-stamp
```

Use `--ignore-stamp` after generator changes. Do not substitute `--force`, which permits validation bypasses. Generated game C++ and image dumps stay local.

The committed D3D map is already available; rebuilding it is not part of a normal build. Reproducing the mapping research requires additional locally supplied reference-game inputs.

## 4. Prepare the game shaders

```sh
out/python/bin/python tools/inspect_assets.py out/game_base
mkdir -p out/shader-full
BANJO_HLSL_DUMP_ONLY=1 out/shader-tools/XenosRecomp/XenosRecomp \
  out/assets/shader_containers out/shader-full/reflection.cpp \
  vendor/rehatched-base/app/thirdparty/reblue-XenosRecomp/XenosRecomp/shader_common.h
out/python/bin/python tools/build_game_shaders.py --jobs 1
```

The full set currently contains 13,964 unique containers. `--jobs 2` is available for hosts with sufficient resources. The shader driver is resumable and checks its input/tool fingerprints. If the profile changes, use a new output directory as instructed by the tool.

The generated package is `out/shader-deko3d/deko3d_glsl.bin`. It is game-derived data and must remain local. Default-variant DKSH validation of every shader is separate from SPIR-V/GLSL conversion.

## 5. Compile the Switch executable

```sh
bash tools/configure_switch.sh
cmake --build out/switch --target watchdogs -j2
```

The expected output is `out/switch/watchdogs.nro`. Compiling hundreds of generated translation units can take substantial time. Hardware runs reach interactive mission prompts, but correct 3D rendering and sustained playable frame rates remain unverified.

The application loads this layout:

```text
switch/watchdogs-nx/
  watchdogs.nro
  watchdogs.toml
  deko3d_glsl.bin
  game_root/
    game.xex
    default.xex
    ...your remaining extracted files...
```

Physical Switch boot, menus, audio and interactive mission prompts have been tested using homebrew title takeover with the full application memory budget. Applet mode is not the supported launch path.

For the existing local development cache, stage the normal or diagnostic folder explicitly:

```sh
python3 tools/stage_runtime.py --console --shader-cache out/cache/deko3d_shaders.bin
python3 tools/stage_runtime.py --console --diagnostic --shader-cache out/cache/deko3d_shaders.bin
```

The normal folder is `out/console-ready/switch/watchdogs-nx/`; the separate diagnostic folder is `out/console-diagnostic/switch/watchdogs-nx/`. The latter enables info logs, CPU stack sampling and GPU timing/shader breakdowns every ten seconds. Profiling changes frame time; use it to diagnose a short repeatable scene, and compare performance using the normal configuration. Both folders need the matching extracted `game_root/` already on the SD card, or `--include-assets` when staging. No helper automatically writes to a mounted SD card.

The optional `--shader-cache` copies a local cache with the matching compiler tag. It is game-derived data and must remain local. A fresh checkout does not include it; prepare variants using the dependency's `tools/deko3d_variant_cache.py` and the matching optimized GLSL/pipeline list. Large generic shaders may exceed the runtime compiler guard, so omitting this cache is not equivalent to the verified hardware setup.

## Diagnostics

Check host and Switch cross-compilation prerequisites (CMake, Ninja, devkitA64, libnx, deko3d, patched `uam`, and optional local artifacts) across macOS/Linux/Windows:

```sh
python3 tools/toolchain_manifest.py
```

Batch-compile all 13,964 optimized GLSL shaders through `uam` with SHA-256 incremental caching, bounded concurrency, per-shader timeouts, error-signature grouping, and quarantine tracking (`out/shader_build/manifest.jsonl`, `report.json`, `quarantine.txt`):

```sh
python3 tools/compile_shader_batch.py --jobs 6 --timeout 20 \
  --merge-bdkc out/cache/deko3d_shaders-run013-recovered.bin \
  --out-bdkc out/cache/deko3d_shaders-full.bin
# Re-run only quarantined shaders after translator/uam fixes:
python3 tools/compile_shader_batch.py --only-failed --jobs 4 --timeout 40
```

Recover intact RNPL v7 records from a truncated/corrupted `pipeline_list.bin` or inspect I/O streaming, GPU memory growth, shader cache misses, and physical allocation pressure from saved console logs:

```sh
python3 tools/recover_pipeline_list.py out/console-logs/run013-486p/pipeline_list.bin \
  --glsl out/shader-deko3d/glsl_opt \
  --output out/console-logs/run013-486p/pipeline_list-recovered.bin
python3 tools/smoke_io_streaming.py out/console-logs/run013-486p
```

For a saved hardware run containing `watchdogs_*.log`, `deko3d.log` and optionally `rex_profile.log`, print a compact summary and check whether the current cache covers failed runtime variants:

```sh
python3 tools/summarize_console_run.py out/console-logs/run012 \
  --cache out/cache/deko3d_shaders-run012.bin \
  --output out/console-logs/run012/summary.json
```

The memory diagnostic patch records request/range/free-span details for the first eight contiguous allocation failures and subsequent power-of-two counts. It also samples the paired parent-heap error messages. Allocation behavior is unchanged; the counts still expose repeated failures without tens of thousands of duplicate log writes.

```sh
bash tools/check_graph.sh
out/python/bin/python tools/compile_switch_smoke.py --count 3 --jobs 2
bash tools/build_memory_probe.sh
```

The graph harness tests the generator without game assets. The compile smoke test needs a configured game build and does not link or prove gameplay. The memory probe is a standalone NRO built from the actual Switch SDK memory implementation.

Ordinary Ryujinx 1.3.3 is used for local testing, with a separate profile under `out/emulator/profile`. Supply your own emulator installation, firmware and keys. `tools/run_stable_emulator.py` expects the executable under `out/emulator/Ryujinx.app`; it always supplies the separate root path and checks that the normal user configuration remains unchanged.

```sh
python3 tools/stage_runtime.py
python3 tools/run_stable_emulator.py \
  out/emulator/profile/sdcard/switch/watchdogs-nx/watchdogs.nro --seconds 120
```

The staging helper currently creates a developer test layout and enables bounded frame captures. It is not a public release packager. Emulator startup, memory probes, screenshots and playable gameplay are tracked as separate results.

The emulator runner also checks the NRO folder's `deko3d.log` for fence stalls lasting at least 32 seconds. A changed graphics log containing such a stall fails validation even without a host exception. An unchanged log from an earlier run is ignored. Both the legacy SD-root and application-local guest crash logs participate in validation.
