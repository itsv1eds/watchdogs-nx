# Development status

Last reviewed: **2026-11-29**. This page reports evidence from local development, not a claim of playability.

## Completed checks

- Generated 917 files, including 455 PowerPC recompilation translation units. No unresolved-branch diagnostics remained after the function-ownership fix.
- Compiled all 455 generated PowerPC translation units with devkitA64 and linked the complete Switch NRO. Game units retain production optimization; the large function-registration unit uses `-O0` to avoid pathological compiler time.
- Built the complete native renderer object library and its Switch dependencies.
- Matched 286 of 292 reference D3D hooks. Of these, 245 have identical non-branch instruction words; state-table indices corroborate 222 state handlers. The additional pixel-shader registration observer brings the registered total to 287. Three command-buffer observers/replay hooks were added, and one inherited misidentified Present hook was retired, giving 289 registered hooks.
- Extracted 13,964 unique shader containers: 9,263 pixel shaders and 4,701 vertex shaders. All were converted to deko3d SPIR-V and GLSL without reported failures.
- Built the external GLSL package, approximately 94 MiB. Full shader metadata matched the independent frontend output byte for byte.
- Compiled 32 representative shaders through uam to DKSH. This does not cover every runtime shader variant.
- Passed allocator boundary checks through the actual SDK `BaseHeap::AllocRange` implementation.
- Passed a guest-memory NRO probe in ordinary Ryujinx 1.3.3: 4 GiB virtual reservation, commit, two aliases and bidirectional reads/writes on four pages. The test used a separate profile and left the normal user configuration unchanged.

## In progress

The latest NRO completed a bounded 120-second run in the isolated, patched stable Ryujinx 1.3.3 build. The previous shader-translator and guest-memory exceptions did not recur. The normal user configuration was unchanged. Original command-buffer Begin/End now feed native recording and replay; both command-buffer offsets and the inline allocator ABI were corrected against the guest instructions.

Front-buffer header handling now restores the original cached header and resolves copied headers by their normalized GPU storage identity. Native 1280×720 captures show the Ubisoft intro, Russian startup notice and Watch Dogs title screen. A 40-second run completed without prior exceptions. A subsequent 165-second test used the SDK input script: Xbox A at 60 seconds, X at 75 seconds and A at 90 seconds after the first input poll. Native captures verify the offline connection prompt, brightness calibration and main menu. Physical controller input, audio and gameplay remain unverified. Stock, unmodified Ryujinx 1.3.3 still needs the documented host clip-distance fix for this geometry-shader path.

A repeated startup exposed the missing indirect callback `0x8344FF98`. Adding its instruction-verified function hint allowed the rebuilt NRO to reach a loading screen with gameplay tips. That run ended after approximately 179 seconds with a MoltenVK GPU hang and host `VK_ERROR_DEVICE_LOST`. No new guest dispatch trap or guest crash log was recorded.

Further emulator-side and renderer-side diagnostics narrowed two distinct host issues on Apple Silicon macOS (patched stable Ryujinx 1.3.3):
- With `backend_threading = Off`, Ryujinx hit an `IndexOutOfRangeException` in `VtgAsComputeState.RunVertex()` because `UnpackBufferIndex()` yields a 5-bit index (`0..31`) while the vertex-buffer state arrays hold 16 entries. Adding the documented bounds check (`patches/ryujinx-1.3.3-vtg-bounds.patch`) resolved that host exception.
- The remaining MoltenVK `kIOGPUCommandBufferCallbackErrorHang` was isolated to vertex shaders reading `g_DkAddressWindow` (SSBO slot 15), starting with `VS 9F3DD7864F762970` and continuing with subsequent 130–151 KiB bound-fetch shaders. A diagnostic build skipping `g_DkAddressWindow` draws completed 300-second and 420-second runs with zero GPU hangs or guest faults, progressing past 75% loading and rendering a partial 3D silhouette during the intro transition (not playable gameplay).
- Profiling also verified two local optimizations: lowering `masseffect_io_ranges_min_kb` to `32` matches Watch Dogs' 32 KiB `windy_city.dat` reads (lifting range-cache hits from 0% to 8–10%, ~23.8 MiB served from RAM), and running `deko3d_glsl_opt.py` across all 13,964 shaders (with `sasrt_gpu_clip_spec = false` for Ryujinx `VtgAsCompute` compatibility) reduced Maxwell `.dksh` bytecode by 50–60% on address-window shaders (`vs_9F3DD7864F762970`: 27 KiB → 11 KiB; `vs_5BFF44335CB46518`: 57 KiB → 29 KiB).
- With the optimized 13,964-shader `deko3d_glsl.bin` package and `g_DkAddressWindow` fully enabled (zero shaders skipped), both a 360-second cold-cache run and a 420-second warm-cache run completed with zero `VK_ERROR_DEVICE_LOST` GPU hangs, zero host exceptions and zero guest faults (118,181 draws including 277 address-window draws; 694 DKSH cache hits + 153 added; GPU 8.01 ms/frame).
- Resolve-alias and scanout flicker fixes in `tools/prepare_renderer.py` and `tools/renderer_scanout.py` (`SameData()` 32-bpp alias `k_8_8_8_8` ↔ `k_8_8_8_8_AS_16_16_16_16` for `AF5774B0`/`AF5776F0`, `ResolvedAlias()` non-depth color alias `23 → 6` for `F90AC5F8`, and `FindPresentTextureLocked()` `g_textures` fallback when another resolve overwrites `g_resolve_targets[BasePage]`) reduced total `[flash]` warnings from 128 to 2 (startup-only) in a 150-second run with zero scanout misses, zero GPU hangs and 65,299 draws.
- Added `tools/optimize_game_shaders.py` to reproduce the parallel `deko3d_glsl_opt.py` shader optimization + BDKG packing step, and `--console` mode in `tools/stage_runtime.py` to stage a clean Nintendo Switch SD card folder (`out/console-ready/switch/watchdogs-nx/`).

The local follow-up script rebuilds incrementally, stages runtime files and performs a bounded emulator run. An explicit `--emulator` selects the isolated modified stable build; no run automatically marks gameplay verified.

## Unverified and incomplete

- Intro, startup notice, title screen, brightness calibration and main menu are visually verified. An in-game frame is not yet verified.
- Scripted startup input is verified; physical controller input, gameplay, audio, save/load and campaign behavior are not verified.
- No frame-rate or memory-budget claims.
- No physical Switch test.
- TU4 compatibility was checked against the base patch signature, but the update is not applied. DLC is not integrated.
- Six reference handlers remain unregistered: display-mode query, DrawVerticesUP, volume-texture level query, vertex/pixel shader creators and vertex-declaration query. A missing match does not prove a function is absent; runtime usage still needs investigation.
- The complete shader set has not been compiled through every uam specialization.
- Fresh-clone reproduction of the entire workflow has not been completed.

Startup screenshots are included; there are no gameplay screenshots or playable binary releases at this stage. Source-check CI only validates repository/script hygiene; it does not build or run the proprietary game.
