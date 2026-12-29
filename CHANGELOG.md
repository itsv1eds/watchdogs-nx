# Changelog

## v1.0.0 — 2026-12-29

First stable, hardware-verified release of the unified self-contained port (`sdk/`, `app/`, `tools/`, `shaders/`), built after joint Codex audit of `makaka393/watchdogs-nx`, `renut_nx_ultimate_base`, and recent SwitchPorts:

- **Physical Switch verification (11-minute continuous run, handheld):** **27.63 FPS median** (`26.74 FPS` mean, sustained **`27–29.4 FPS`** capped at 30), render thread **`11.16 ms/frame`**, GPU **`26.18 ms/frame`**, **0 crashes**, **0 OOM**, `50 ms` DKSH index load, all **5 DLCs** mounted in-place (`0 B` unpacked), DoF CoC fix applied (`6/6` shaders).
- **Updated BDKC v2 shader cache (`19,012` records, `44.8 MiB`):** Precompiled **+2,295** additional variants from the v1.0.0 hardware `pipeline_list.bin` (`8,095` pipelines) and `deko3d.log`, including 4 of the 7 oversized (`>256 KiB` GLSL) vertex shaders (`vs_F12A5409070A1AC0`, `vs_3BE66DAE981A73BB`, `vs_7EB2D923FBE49444`, `vs_08C69BAFAE10908B`). *(3 base shaders + 2 extra huge variants hit the 300 s host `uam` timeout and stay safely guarded on Switch.)*
- **Horizon OS spin-wait & stall relief:** Added `poll_turns.py` (23 guest spin loops / 38 back-edges), `watchdogs_wave38_natives.cpp` (`JobRingPop`), `switch_poll_spin_us = 20`, `switch_poll_rest_us = 25`, and `switch_core_relief_ms = 100` (`stall_watch_switch.cpp` `Relieve()`).
- **Switch memory & kernel stability ports:** Cherry-picked `renut_nx_ultimate_base` **Port 960** (`RexGmIsCommitted` first-touch commit), **Port 774** (`CommandBlockSlack = 256`), **Port 1012** (`StoreIoStatus` release barrier), **Port 1093** (uncached `Deko3DQueryPool`), and **Port 1110** (`WindowFormatLeftUnset` FW 23.0.1 dock/undock crash fix).
- **TU4 & custom fixes preserved:** Fixed stale `kGuestTrafficConfigGlobalVa` (`0x84110C4C → 0x84121ED8`), fixed startup log version label (`0.0.4.2`), restored `renut_wd_dof_coc_epsilon` on both built-in and installed shader tables, restored `perWarpScratchMemorySize = 256 KiB` + `>256 KiB` `uam` guard, optional `REX_HAS_OPUS` guard, and OOM log rate-limiting.
- **Non-destructive in-place STFS DLC & TOML audit fixes:** Removed Switch `dlc/` paths from `watchdogs_startup_overlay.cpp`, guarded `CleanupLegacyTuFiles` with `!keep_stfs`, moved tuned overrides above `[input_p1]` in `app/watchdogs_switch.toml`, added explicit `watchdogs_keep_stfs = true`, and dropped ineffective `startup_card` / `thread_mutant_acquire_fast` keys.
- **Fresh 89-step codegen & PGO+LTO Switch build:** Regenerated TU4 codegen with `store_cards`/`card_groups` (1,276 groups) and 417 localized hot/bulk functions; 13,964 optimized GLSL shaders embedded in `.rodata`; built with `devkitA64` GCC 16.1.0, `BANJO_PGO=use` (878 `.gcda`), `BANJO_SWITCH_LTO=ON` (8 jobs), and `check_hook_calls.py --fix` (`599/599` hooks verified, 21 direct calls rewritten).

## Unreleased — 2026-12-14 (Run 040)

Migration to **Title Update 4 (`game.xex 0.0.4.2`, Media ID `714CDC0C`)** & `wd-s3` codegen (credit [VibePorter/Blume](https://github.com/VibePorter/Blume)):

- **TU4 (`0.0.4.2`) remapping & Bad Blood support:** Remapped all 289 D3D hooks, GPU layout globals (`kRenderStateTable`, `kSamplerStateTable`, `kGlobalQwordVa`, `kHiZOwnerVa`, `kGameNoLargePagesVa`), command buffers (`0x82422D68` / `0x8242C430` / `0x824F45B8`), `D3DDevice_Swap` (`0x82432F90`), `setjmp`/`longjmp` (`0x83959930` / `0x83959C00`), and the 60 FPS unlock hook (`sub_824219F8`). Added automatic `update/` directory mounting in `watchdogs_app.h` for TU4 `patch.dat`/`patch.fat`, unlocking **DLC Bad Blood**.
- **`wd-s3` codegen + `store_cards`:** Enabled `VibePorter/Blume`'s audited `wd-s3` codegen profile (`app/watchdogs_codegen_flavor.toml`) and TU4 function/thunk overrides (`app/watchdogs_functions.toml`) with `store_cards` instrumentation.
- **Documentation cleanup:** Condensed `README.md` and `docs/status.md` into concise, up-to-date summaries.

## Unreleased — 2026-12-13 (Run 039)

Watch Dogs Disrupt renderer optimizations and DoF sharpness fix ported from [VibePorter/Blume](https://github.com/VibePorter/Blume):

- **Suffix-reusing vertex fetch cache (`draw.cpp`, credit `VibePorter/Blume`):**
  - Re-keyed `FetchPoolEntry` / `FetchPoolCopy` from `(src, size)` to `(end = src + size, phase = start % 16)` with 8,192 direct-mapped entries (`kFetchPoolBits = 13`). Watch Dogs binds the same guest buffer across dozens of fetch constants 16 bytes apart ending at the same address; suffix hits now reuse the cached copy at `(src - e.start)` with zero extra copies instead of thrashing (`572 MB/s` in Run 037).
- **Batched texture uploads (`video.{h,cpp}`, `textures.{h,cpp}`, `app/watchdogs.toml`, credit `VibePorter/Blume`):**
  - Added `renut_batched_uploads = true`: records non-render-target texture uploads into a companion command list submitted immediately before the main list behind a single barrier, eliminating dozens of mid-list full GPU barriers per frame.
- **Depth-of-Field CoC sharpness fix (`shader_library.cpp`, `app/watchdogs.toml`, credit `VibePorter/Blume`):**
  - Added `renut_wd_dof_coc_epsilon = true`: patches the `0.001f → 0.03f` CoC floor literal in Watch Dogs' 6 depth-of-field shaders at shader-table load time (in writable RAM) so in-focus world pixels encode alpha `128` instead of `127`, removing scene-wide DoF blur without rebuilding the DKSH cache.

## Unreleased — 2026-12-09 (Run 038)

ZSTD v2 dictionary-compressed DKSH shader cache & Switch spinlock starvation hardening (following Run 037 hardware verification):

- **ZSTD v2 dictionary-compressed DKSH shader cache (`banjo_renut_deko3d.cpp`, from `ssasr-nx` / `F3NX`):**
  - Added `BDKC` version 2 reader with shared read-only `ZSTD_DDict` and per-thread `ZSTD_DCtx` in `ReadDkshUnlocked`, enabling lock-free concurrent reads and decompression of dictionary-compressed shader caches (~4–5× smaller on SD) alongside raw v1 records.
  - Precompiling all `--generic` variants across all 13,964 shaders + Run 037 runtime variants eliminates the 120 `uam: BLOCKING` stalls (`138.5 s` total, `swap -> present max 7.13 s`) observed on physical Switch when entering new Chicago districts.
- **Switch spinlock starvation fix (`xboxkrnl_threading.cpp`, from `sleeping-dogs-nx v1.0.6`):**
  - In `xeKeKfAcquireSpinLock`, sleep `100 µs` after 16 spins on Switch so a high-priority spinning guest thread cannot permanently starve a preempted lower-priority owner on Horizon (`svcSleepThread(0)` does not yield to lower-priority threads).

## Unreleased — 2026-12-09

In-place STFS DLC loading, cloth/skinned-mesh streak fix, and area-transition anti-stutter optimizations (`YottaImoto/F3NX` Port 553 backports, Run 037 staged):

- **In-place STFS DLC loading (`content_manager.{h,cpp}`, `dlc_install.cpp`, `watchdogs_app.h`, `watchdogs_gpu.cmake`):**
  - Ported `F3NX`/`rr6-nx`'s in-place STFS mounting (`RegisterPackageFile`, `InstallContent(..., extract_files=false)`, read-only `StfsContainerDevice` mounting) and recursive DLC scanner into `watchdogs-nx`.
  - All 5 Xbox 360 Watch Dogs DLC packages (Bad Blood Part 1 & 2, Digital Trip Conspiracy!, Season Pass, Access Granted Pack) can be placed under `sdmc:/switch/watchdogs-nx/dlc/` (flat or in Xbox 360 subfolder layout) and mounted directly without unpacking ~2.65 GB onto the SD card.
  - Added `license == 0 → 1` fallback for `kMarketplaceContent` so unlocked/headerless-license DLC packages remain accessible.
- **Vertex texture barrier for cloth/skinned-mesh streaks (`textures.{h,cpp}`, `surfaces.cpp`, `draw.cpp`):**
  - Ported `F3NX` Port 161 (`banjo_deko3d_vertex_texture_barrier = true`): emits a `GRAPHICS_AND_COMPUTE` `SHADER_READ` barrier + texture cache invalidate before vertex-shader texture fetches following any GPU write, addressing intermittent black diagonal streaks on Aiden's coat / skinned meshes.
- **Area-transition anti-stutter & FPS optimizations (`banjo_renut_deko3d.cpp`, `device.cpp`, `app/watchdogs.toml`):**
  - Ported `F3NX` Port 473 (`renut_dksh_unlocked_reads = true`) and Port 525 + Port 537 (`lp3_dksh_store_unlocked = true`): per-thread unbuffered read handles outside `g_cache.mutex`, unlocked DKSH cache stores, and coalesced 1 s background `fsync` on a non-detached thread (libnx-safe), eliminating 5–7 s area-transition freezes caused by `fsync` under the shader-cache mutex.
  - Added fast 4 MB buffered cache walk + `.idx` sidecar index in `LoadCache()` to speed up boot-time DKSH cache loading.
  - Ported `F3NX` Port 161 post-present housekeeping (`device.cpp`): submits and presents the frame before texture/stream-cache eviction and memory reporting so housekeeping overlaps with GPU execution.
  - Lowered `banjo_renut_textures_reserve_mb` from `768` to `512` in `app/watchdogs.toml` to reduce cold host texture eviction bursts on area transitions.

## Unreleased — 2026-12-08

Physical Switch 3D lighting & SSAO pipeline fixes + `YottaImoto/F3NX` (Port 553) backports (Runs 028–035):

- **SSAO `R8 ↔ RGBA8` bidirectional GPU aliasing & `AlphaBackedFmt8` swizzle (`resolve_copy_ps.hlsl`, `draw.cpp`, `textures.cpp`):**
  - Fixed `R8 → RGBA8` (`param0 == 8.0`) to sample via `RawViewSlotLocked` from `.a` for 4-channel `Fmt8` (`D3DFMT_A8`, `swz 0x124`) resolve destinations (`AF1D98B0`), restoring blurred SSAO (`160×336 RGBA8`) from `0.0000` to `0.73–1.00`.
  - Added exact O(1) reverse GPU tiled `RGBA8 → R8` reinterpretation (`param0 == 9.0` in `resolve_copy_ps.hlsl`, `ReinterpretRgba8ToR8Locked` in `draw.cpp`, `Rgba8ToR8ResolveSource` + `newer_rgba8_for_r8` in `textures.cpp`) so blurred `160×336 RGBA8` SSAO resolves read back as `640×336 Fmt8` without falling back to zeroed guest RAM.
  - Added `AlphaBackedFmt8` handling in `SwizzleMapping` (`textures.cpp`) so direct fetches of `D3DFMT_A8` (`Fmt8`, `swz 0x124`) stored in 4-channel host formats (`R16G16B16A16_UNORM`) read `.a` instead of `.r` (`0.0000`).
- **Backports from `YottaImoto/F3NX` (Renut Port 553):**
  - Two-component `RGGG` texture swizzle (`TwoComponent` in `textures.cpp`, Port 418) for `BC5`/DXN normal maps, `R8G8`, `R16G16`, and `R32G32` formats.
  - Exact guest dimensions for decoded block formats `DXT3A`/`CTX1` (`bs = 1` in `textures.cpp`, Port 397).
  - Fixed `Fmt16*_Expand` → `SNORM`/`UNORM` mapping in `format.cpp`.
- **Register-placed surface height & exponent-bias staleness (`surfaces.cpp`):** Included color exponent bias bits (`0x03FFFFFF`) in `GetHostSurfaceRegsLocked` staleness checks and raised `fallback_h` from `64` to `336` for `reg_pitch >= 160`, fixing height truncation of `160×336` SSAO and `256×256` luminance/bloom targets.

## Unreleased — 2026-12-07

Major physical Switch hardware, CPU performance, and 3D rendering milestones (Runs 001–027, Run 028 staged):

- **Physical Switch boot, menus, audio, save/load & 60 FPS unlock:** Verified crash-free boot, **60 FPS** main menu (`watchdogs_unlock_fps`), XMA2/Dare audio, `1280×720` scanout scaling, save/load, and clean exit-to-menu after registering missing vtable/callback thunks and patching `deko3d` `discardTexture` + `perWarpScratchMemorySize` (256 KiB).
- **Switch CPU & threading optimizations (5 FPS → 19.7–26.5 FPS in 3D gameplay):** Ported `REX_FPCR_ONE_MODE`, lockless CAS overrides (`app/include/watchdogs_recomp_overrides.h`), native libnx `fast_sync` (`app/include/fast_sync.h`, `app/src/fast_sync_switch.cpp`), guest priority boost, `command_buffers.cpp` `p032` optimizations, `banjo_renut_tags` 100% hit rate (chunks 23 & 26), and `store_cards` (`REX_CARD_VIEWS_ONLY`, `whole_buffers = 61–78%`), alongside a locally precompiled `10,013`-variant DKSH shader cache.
- **3D rendering pipeline overhaul (Run 028, `5d3bec5`):**
  - Added exact O(1) GPU tiled `R8 → RGBA8` reinterpretation (`resolve_copy_ps.hlsl` `param0 == 8.0`) for Watch Dogs' half-res SSAO buffers (`640×336 R8 → 160×336 RGBA8`) and GPU slice copying for `120×2176` 2D resolves sampled as `120×120×17` stacked 2D arrays.
  - Ported `FC4-NX` page-keyed resolve retention (`banjo_renut_resolve_any_size`, `banjo_renut_resolve_format_slots`, `banjo_renut_depth_words_supersede`), `scale_by_pitch`, `resolve_7e3_bits`, and `banjo_deko3d_barrier_merge = false`.
  - Fixed guest mip-chain allocation and `(dest_level, slice)` subresource resolves (including MSAA mip > 0), `Fmt16_16_16_16_Expand` (`format 29`) `1×1` auto-exposure luminance readback, `GridReadbackKey` origin/page identity, raw-pitch `TargetKey` with scoped `ColorSyncAliasesLocked`, 64-bit `EdramSpanOf` rounding, unconditional MRT register placement checks, and partial stencil clear in `RestoreDepthFromColorLocked`.

## Unreleased — 2026-11-29

Initial public development snapshot.

- Added the Watch Dogs base executable configuration and a pinned Switch-capable SDK bootstrap.
- Integrated the mapped native Direct3D renderer and guest shader registration observers.
- Converted the complete 13,964-container shader set locally; game-derived outputs are excluded.
- Added generator graph fixes, inclusive heap-range handling and stable-emulator process-handle compatibility.
- Passed the dedicated ordinary Ryujinx guest-memory probe.
- Started the complete Switch executable build. Gameplay remains unverified.
