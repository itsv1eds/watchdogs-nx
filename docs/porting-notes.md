# Porting notes

## Executable identity

| Field | Value |
| --- | --- |
| Title ID | `555308B7` |
| Media ID | `36AA5B8D` |
| Base XEX version | `0.0.0.2` |
| Library XDK version | `2.0.21256.0` |
| Image base | `0x82000000` |
| Entrypoint | `0x824B72A8` |
| File | `game.xex` |
| SHA-256 | `542fb28a8440839b837629c98c4a3f558387ef7c9251006b4d34985399ee477b` |

The disc launcher `default.xex` is retained in the game files, but is not the recompilation entrypoint.

## Graphics mapping

The [D3D map](../app/watchdogs_d3d_map.json) records reference addresses, candidate addresses, corroborating checks and unresolved handlers. It is derived from executable structure and state-table indices. It does not enable hooks by itself; [renderer preparation](../tools/prepare_renderer.py) applies the confirmed subset.

The [layout manifest](../app/watchdogs_gpu_layout.json) contains the verified data relocations:

| Data | Watch Dogs address |
| --- | --- |
| Global device qword | `0x83FE0848` |
| VdGlobalDevice import slot | `0x82000A68` |
| HiZ owner | `0x8405C0DC` |
| Physical allocator large-page flag | `0x8405C0C4` |
| Render-state table | `0x83FE0850` |
| Sampler-state table | `0x83FE0D10` |
| Format table | `0x8200C7E0` |
| Device capabilities | `0x820116B0` |
| Full viewport data | `0x82000CA4` |

The device allocation is `0x6080` bytes. The source game's values, not a blanket offset adjustment from another port, were used. Pixel-shader registration is observed at `0x824C7280`.

The renderer imports the game's `XMemFree` at `0x82404E60`, corroborated by calls from the mapped resource destructor at `0x82404CAC`, `0x82404CB8` and `0x82404E44`. `GetCurrentThreadId` is at `0x82402180`; its three-instruction body matches the reference implementation exactly. Preparation checks both target code fingerprints before rewriting imports. Store-card tracking is enabled on Switch via `REX_CARD_VIEWS_ONLY` and `store_cards.py` instrumentation across all 455 generated translation units (`g_banjo_store_cards = true`, lifting `whole_buffers` to `61–78%`).

The SDK's static GPU factory is linked through the Xenos plugin target; runtime rendering uses the explicitly configured native reNut/deko3d backend. The native CPU profiler and stall watcher are linked from the pinned dependency.

## Control flow and CRT

The SDK patch indexes unresolved callers, replaces quadratic absorbed-gap cleanup and classifies branches using the actual emitting function when functions overlap. The graph harness compares the optimized cleanup with the original exhaustive relation on randomized graphs.

The verified CRT jump pair is `setjmp = 0x838B7B90`, `longjmp = 0x838B7E60`. The [inspection script](../tools/map_watchdogs_crt.py) checks the full register save/restore structure and callers. The five XAPI fiber entrypoints used by FC4 were not confirmed in this executable and were not copied into the Watch Dogs configuration.

The first stable-emulator boot exposed an unregistered virtual-dispatch thunk at `0x82CC4F30` (called from `0x832F8F68`). Registering 48 exact four-instruction wrappers moved execution past that call. The next run exposed `0x832F6AD8`, a wrapper that also rearranges arguments. The manifest now includes 137 additional wrapper entrypoints in total.

`tools/map_virtual_thunks.py` recognizes a vtable load, optional immediate argument setup or register moves, a slot load, `mtctr` and `bctr`. Candidates must follow a terminal instruction/padding or have a pointer reference in the executable's data region. This boundary check excludes matching suffixes inside larger functions. The script reports remaining unregistered entries in this pattern family; an empty report is a static check, not gameplay validation. Generation completed with the normal validation enabled.

The following run passed both wrapper traps and reached `0x839108D8`, referenced at `0x8225948C` in a 49-slot runtime vtable starting at `0x82259420`. The upstream vtable scanner requires Complete Object Locator RTTI metadata, so it does not discover every table used by this executable. `tools/map_pointer_tables.py` scans the data region for runs of at least three aligned executable pointers with at least half their targets already registered. New targets must follow a terminal instruction or padding. This identified 449 additional entrypoints, including 15 in the runtime vtable. A second scan after normal validated generation reported no remaining candidates under these rules. The rebuilt NRO passed the previous trap and reached audio-client registration before the next missing callback.

The callback `0x826D0C78` is constructed by `lis` at `0x826D96D4` and `addi` at `0x826D96E8`, then stored in a callback descriptor. The upstream materialized-pointer scan is disabled in `analyze.cpp`. `tools/map_materialized_functions.py` checks short `lis` + `addi/ori` sequences with an allowlist of intervening instructions that preserve the source register. Targets must have an instruction-boundary marker and be at least `0x1000` away from the address-building sequence, avoiding nearby internal address labels. This added 56 entrypoints. Nearby legitimate callbacks may still need explicit evidence and hints.

`tools/codegen.sh` also rejects any unresolved-target diagnostics. This was verified against both the rejected intermediate output and the clean filtered generation log; a successful generator exit alone does not prove the emitted control flow is valid.

## Memory fixes

The SDK originally rounded an inclusive allocation ceiling upward. The focused FC4-NX fix keeps only complete pages below that ceiling; the regression checks `0x19010FFF` and `0xFFFFFFFF` through the real SDK allocator.

Ordinary Ryujinx 1.3.3 rejects the current-process pseudo-handle in process-memory mapping calls. The Switch SDK patch obtains a real self-process handle through a private local HIPC session. It obtains the handle before taking `virtmemLock`, preserves eager alias mapping in an emulator and leaves libnx's loader environment unchanged. The dedicated memory NRO probe passed.

## Shader pipeline

The source uses FAT3 version 8. The inspector checks archive/table bounds and extracts validated Xenos containers. The resumable shader driver uses one or two workers, records its tool/input fingerprints and rejects incompatible cached profiles. It validates output counts and package entries before reporting completion.

All local game-derived output stays outside the public repository. Detailed device logs and unsanitized workstation paths also remain local.

## Stable-emulator geometry path

After the callback fixes, stock Ryujinx 1.3.3 opens the Ubisoft intro movie and then throws `KeyNotFoundException: Output.Position.0.0` while converting a vertex shader for geometry-shader emulation on Apple M1. This is a host exception; the guest crash log from earlier dispatch traps is stale.

The dumped vertex shader writes only clip-distance lane 0. Ryujinx's `Translator.cs` initializes all eight lanes whenever any lane is written, while `ResourceReservations.cs` allocates only the written mask. `VertexToCompute.cs` cannot lower seven synthetic stores; they reach SPIR-V generation without a graphics output block. Disabling output pruning and asynchronous variants did not change the error.

The optional [stable-source patch](../patches/ryujinx-1.3.3-clip-distance.patch) reserves all eight lanes for initialized VS output and matching GS input, preserving the guest write mask, zero-mask case and existing GS output layout. It applies to official tag 1.3.3, commit `e2143d43bcb6762340d8a01f20e7b5fdf104f02f`. Source review, patch application and the isolated arm64 build passed. Two runtime checks passed the previous host shader exception and subsequently reached a guest-memory fault at `0x01200004` in `sub_824D4988`. Those early tests predated the command-buffer and presentation fixes below. This is a modified stable build, not an unmodified-release test or a Canary build.

The test runner accepts an explicit `--emulator /path/to/Ryujinx`, records its path and SHA-256, distinguishes host shader exceptions from guest breaks and checks whether the guest crash log changed. A timeout before the application loads is rejected.

The isolated host build uses .NET SDK 9.0.321 and keeps the original 1.3.3 binary. The release checkout's update-client NuGet source returned HTTP 404; the same pinned `Ryujinx.UpdateClient` and `Ryujinx.Systems.Update.Common` version `1.0.44` were restored from nuget.org instead. The updater is disabled in the local build. The tested executable SHA-256 is `282779def06a2fff2aa45e5a59bcc9220f1872590ec92b594dd3141cbeca12dd`.

## Command-buffer integration

The memory fault in `sub_824D4988` was in the original RunCommandBuffer indirect-buffer packet writer at `0x824D4E94`. Native recording/replay now replaces ordinary resource-type-9 runs. Other resource types, including type 10, retain the original dispatch path.

Original Begin (`0x82402D50`) and End (`0x8240C510`) are retained behind observers, preserving Begin's seven-argument ABI including persist tags. Deferred vertices are flushed at the boundaries, and successful Begin starts native recording. Both current-buffer constants use the instruction-verified device offset `0x3660`, replacing the inherited `0x3668`.

The matched function `0x8240B8A0` takes `(device, dword_count, alignment)`. Its inherited handler incorrectly treated the third argument as a size pointer. It now uses the matching inline-data allocator. Preparation verifies the original function fingerprints before applying these adaptations. The resulting NRO ran for 120 seconds without the earlier invalid-memory or host-shader exception; presentation was verified after the subsequent scanout fix.

## Presentation and first verified images

The inherited Present mapping at `0x824D66C8` was a wait/thread wrapper and is now left as original guest code. The actual automatic Present at `0x824BD538` retains its original code and reaches the adapted Resolve/Swap path. Swap `0x824130F8` preserves the original 52-byte header copy to device `+15248`.

Swap snapshots and normalizes the texture fetch on the guest thread, before temporary headers can expire. On the render thread, a compatible exact entry or GPU-written resolve alias is selected by storage, format, dimensions and texture kind. Requested swizzle views are preserved, including hand-over images. A saved fetch is revalidated for stalled-frame lookup; no raw temporary guest pointer is retained for that lookup. The existing alias resolver is reused rather than substituting an unrelated last render target.

The resulting NRO produced native captures of the Ubisoft intro and Russian startup notice at 1280×720. The repository images are losslessly compressed copies, checked against the original decompressed PNG payload. Gameplay remains unverified. Fast diagnosis can use `finish_and_probe.py --seconds 40 --capture-interval 5 --capture-max 3`; longer checks remain necessary after a functional change.

## Offline startup callback and current loading failure

A repeated offline startup reached an unregistered indirect callback at `0x8344FF98`, called through `0x8253BF48` with link register `0x8253BF80`. The target contains a separate instruction sequence loading three static addresses and tail-calling `0x8253BF48`; the supplied callback `0x831E0A58` was already registered. An explicit function hint now includes this runtime-proven target. Incremental generation updated five files and reported no unresolved branches.

The rebuilt NRO passed that trap and rendered a loading screen with gameplay hints. The run then aborted after approximately 179 seconds: MoltenVK reported a GPU hang followed by `VK_ERROR_DEVICE_LOST`, surfaced by the host texture readback path. No new guest dispatch trap or guest crash log was recorded.

Follow-up isolation tests ruled out `uam` PRMT emission (`banjo_deko3d_uam_prmt = false`) and periodic PNG captures (`nfsmw_captura_cada_s = 0`). Switching Ryujinx `backend_threading` to `Off` exposed a host `System.IndexOutOfRangeException` in `VtgAsComputeState.RunVertex()`: `VertexAttribState.UnpackBufferIndex()` masks 5 bits (`0..31`), whereas `VertexBufferEndAddress`, `VertexBufferState` and `VertexBufferInstanced` are 16-element arrays (`Array16`). Unlike `StateUpdater.UpdateVertexAttribState()`, `VtgAsComputeState.RunVertex()` lacked a bounds check for `bufferIndex >= Constants.TotalVertexBuffers` (and an underflow guard for `vbSize <= attributeOffset`). The optional patch [ryujinx-1.3.3-vtg-bounds.patch](../patches/ryujinx-1.3.3-vtg-bounds.patch) adds both guards on top of Ryujinx 1.3.3.

With that host exception fixed, the MoltenVK `kIOGPUCommandBufferCallbackErrorHang` reproduced deterministically on the first `g_DkAddressWindow` (SSBO slot 15) vertex-shader draw (`VS 9F3DD7864F762970`, paired with simple 217-line `PS A877D981D0BBE19B`, `prim 13`, `count 25728–25736`). Skipping only `VS 9F3DD7864F762970` advanced execution by ~130 seconds until the next batch of 130–151 KiB `g_DkAddressWindow` vertex shaders (`VS C7F23C03B6B350A6` through `VS 5BFF44335CB46518`) triggered the same hang; binding exact per-draw byte ranges instead of the full 16–32 MiB chunk did not avoid the hang. Diagnostically skipping all `g_DkAddressWindow` draws eliminated the hang across 300-second and 420-second runs (0 guest faults, 850 textures loaded), reaching a partial 3D silhouette during the intro transition.

Inspection also showed that `tools/build_game_shaders.py` packed raw `deko3d_glsl.py` output without `deko3d_glsl_opt.py`, leaving `SPIRV_CROSS_CONSTANT_ID_920..923` absent so `banjo_gpu_fetch_spec` performed redundant compiles while `g_DkAddressWindow` shaders retained full unspecialized format-decode branches. Optimizing all 13,964 shaders through `deko3d_glsl_opt.py` and repacking `deko3d_glsl.bin` reduced compiled Maxwell `.dksh` sizes on `vs_9F3DD7864F762970` (27 KiB → 11 KiB) and `vs_5BFF44335CB46518` (57 KiB → 29 KiB). With `sasrt_gpu_clip_spec = false` (avoiding a Ryujinx `VtgAsCompute` `Input.Position.0.0` mismatch when `clipspec` removes `gl_ClipDistance` for `rect_list_gs`), both a 360-second cold-cache run and a 420-second warm-cache run completed with `g_DkAddressWindow` fully enabled and zero MoltenVK GPU hangs (118,181 total draws, 277 address-window draws, 694 DKSH cache hits).

Separately, resolve-alias and scanout flickering was traced to three renderer interactions: `reNut` dropping 1152×648 GPU resolve targets (`AF5774B0`/`AF5776F0`) written as `k_8_8_8_8` (format 6) when sampled as `k_8_8_8_8_AS_16_16_16_16` (format 50), falling back to guest RAM when `FA12D580`/`F9ECDEB0`/`FA12BAD0` (format 6) sampled a non-depth color resolve into `F90AC5F8` (format 23, `!resolved->words`), and `F90AC5F8` sharing base pages (`0x1F3F8` / `0x1F060`) with the 1280×720 double-buffered front buffer. Updating `SameData()` and `ResolvedAlias()` in `tools/prepare_renderer.py` (with `Path('render/textures.cpp')`) and adding a `g_textures` fallback in `FindPresentTextureLocked()` (`tools/renderer_scanout.py`) reduced total `[flash]` warnings from 128 to 2 (startup-only) with zero scanout misses in a 150-second verification run. `tools/optimize_game_shaders.py` reproduces the 13,964-shader `deko3d_glsl_opt.py` optimization and BDKG repacking step, and `tools/stage_runtime.py --console` stages a clean Switch SD card package under `out/console-ready/switch/watchdogs-nx/`.

## First physical Nintendo Switch hardware tests

Physical Nintendo Switch testing (Title Override, 3.2 GiB process memory) verified native `deko3d` execution through the intro (30.0 FPS), main menu (11.5–14.6 FPS at stock 1020/460.8 MHz handheld clocks) and world loading with zero GPU hangs across 214,110 draws (26,003 through `g_DkAddressWindow`) and 740 natively compiled Maxwell `.dksh` shaders (`0 failed`). Hardware profiling and crash logs identified four concrete issues and corresponding fixes:

- **Unregistered end-of-loading callback `0x833990D0`:** A 12-byte tail-call thunk (`lis r11, 0x8339; addi r4, r11, -0x56D8; b 0x833914D8`) followed by `0x00000000` padding before `sub_833990E0`. Added `0x833990D0 = {}` to `app/watchdogs_functions.toml` and regenerated incrementally (6 files updated, 0 unresolved branches).
- **OOM (`std::bad_alloc`) in `uam` on 600 KiB generic vertex shader:** Past `0x833990D0`, `banjo_deko3d_async_variants = true` triggered a blocking compile of the unspecialized generic variant of `vs_B5DAB26C7F7928EB.glsl` (599,525 bytes, 128 `SPIRV_CROSS_CONSTANT_ID_920..923` / `g_DkAddressWindow` references), exhausting heap memory on the compiler thread. Setting `banjo_deko3d_async_variants = false` in `app/watchdogs.toml` compiles the specialized variant directly (folding unused fetch-format branches).
- **CPU/I/O/OC tuning from `rex_profile.log`:** Four guest worker threads spun at ~30,140 `svcSleepThread(yield)` calls/s (~119% CPU total), `shadersobj.dat` issued 1,009+ 16 KiB rereads below the 32 KiB range-cache floor, and `banjo_deko3d_compile_wait_boost` dropped overclocked GPU clocks to 76.8 MHz during shader compiles. Updated `app/watchdogs.toml` with `switch_yield_backoff_us = 400`, `switch_yield_backoff_after = 4`, `masseffect_io_ranges_min_kb = 16`, `banjo_deko3d_compile_wait_boost = false`, `banjo_deko3d_uam_prmt = false`, and `input_xbox_layout = false` (letter-matched face buttons).
- **Menu background striping, 3D white-out exposure, `1152×648` border, and exit-to-menu crash:** Subsequent Switch runs (`256 KiB` `perWarpScratchMemorySize`, 4,322 cached `.dksh` variants) reached colored 3D cutscenes and interactive gameplay with working audio, exposing four concrete engine/renderer issues matching `FC4-NX` (Disrupt/Dunia family):
  1. `Deko3DCommandList::discardTexture` was a no-op, leaving stale GPU heap tiles behind sub-allocated menu/loading targets; patched in [plume-deko3d-uam-size-guard.patch](../patches/plume-deko3d-uam-size-guard.patch) to clear discarded color/depth targets and restore bound framebuffer state.
  2. Multi-threaded command-buffer recording reused guest `D3DSurface` headers (`0xFA0FB...`) before replay, Watch Dogs' `1×1` scene luminance resolved to `Fmt16_16_16_16_Expand` (`guest format 29`, 4×FP16, `RGBA16F` host) outside `R32_FLOAT`-only CPU readback, guest mip-chain resolves (`levels 1..8`) were dropped or overwrote mip 0, and biased cubemap/mip resolves (`exp_bias = -5`) fell back to unscaled copies; all are fixed in [renut-disrupt-renderer.patch](../patches/renut-disrupt-renderer.patch).
  3. `D3DDevice_Swap` now reads `D3DVIDEO_SCALER_PARAMETERS::ScalerSourceRect` (`device + 14044`) so `1152×648` 3D gameplay scales cleanly across `1280×720`.
  4. Exiting gameplay to the main menu trapped in `sub_8376CBD0` on `CameraGameSensingComponent`'s unregistered 2-slot secondary vtable thunk `0x83ECAB38` (`addi r3, r3, -4; b 0x83ECB7C8`); 10 verified unclaimed standalone thunks/callbacks were added to `app/watchdogs_functions.toml`, and `banjo_renut_core_layout = false` + `switch_guest_stack_mb = 4` were set in `app/watchdogs.toml`.
- **G-buffer `Fmt16_16_16_16_Edram` preservation, 8-bit stencil restore, and 60 FPS unlock:** Hardware Run 010 confirmed zero crashes, zero menu/loading flicker, full `1280×720` output, and resolved white exposure, while revealing unlit/black indoor 3D geometry (with a 16-pixel strip at the top edge) and a 30 FPS menu ceiling:
  1. `ColorFormatMatches` in `GetHostSurfaceRegsLocked` omitted Xenos `Fmt16_16_16_16_Edram` (`low == 21`, `0x1A20AB55`), falsely flagging valid `576×324` (`FA0FC0C0`) and `128×32` (`FA0FBD00`) G-buffer/lighting surfaces as foreign-format headers and shrinking their height to 16 pixels; fixed alongside a `DestinationPacket::ScreenScissorBR` fallback for genuinely stale headers.
  2. `RestoreDepthFromColorLocked` previously restored only `SV_Depth` and cleared stencil to `0`, causing Disrupt's stencil-masked (`EQUAL 1 / 2`) deferred light volumes to fail stencil testing; upgraded `RestoreDepthFromColorLocked` and `depth_restore_ps.hlsl` to restore all 8 stencil bit-planes and respect per-target color write masks (`written_channels`).
  3. Watch Dogs' main loop (`sub_824019F0`) spun in `NtYieldExecution` (`sub_82402C88`, ~1,657 yields/s) until `(now - *(u64*)(r3 + 208)) >= 0.033333335f` (`0x8200DBF8`) before overwriting `*(u64*)(r3 + 208) = now`; `REX_HOOK_RAW(sub_824019F0)` (`watchdogs_unlock_fps = true`) zeroes `*(u64*)(r3 + 208)` on entry so frames run uncapped up to 60 Hz VSync without altering variable-timestep simulation `dt`.
- **Switch CPU optimizations & Run 028 3D rendering overhaul:**
  1. Ported `REX_FPCR_ONE_MODE`, lockless CAS overrides (`app/include/watchdogs_recomp_overrides.h`), native libnx `fast_sync` (`app/include/fast_sync.h`, `app/src/fast_sync_switch.cpp`), guest thread priority boost (`0x3B → 0x2D`), `command_buffers.cpp` `p032` optimizations, `banjo_renut_tags` chunk 23/26 coverage (`100.0%` hit rate), and `store_cards` (`REX_CARD_VIEWS_ONLY`), raising 3D gameplay from ~5 FPS to **19.7–26.5 FPS** (`60 FPS` menus, `0` crashes).
  2. Added exact O(1) GPU tiled `R8 → RGBA8` reinterpretation (`resolve_copy_ps.hlsl` `param0 == 8.0`) for half-res SSAO (`640×336 R8 → 160×336 RGBA8`), GPU slice copy for `120×2176` 2D resolves sampled as `120×120×17` stacked arrays, `FC4-NX`-style page-keyed resolve slots (`banjo_renut_resolve_any_size`, `banjo_renut_resolve_format_slots`, `banjo_renut_depth_words_supersede`), full guest mip-chain allocation and `(dest_level, slice)` subresource copies, accurate `format 27–32` / `36–38` readback packing (fixing `Fmt16_16_16_16_Expand` `29` vs `Fmt32_32_Float` `37`), raw-pitch `TargetKey` with scoped `ColorSyncAliasesLocked` (`1152 ↔ 1200`), 64-bit `EdramSpanOf` tile rounding, unconditional MRT register placement checks, partial stencil clear in `RestoreDepthFromColorLocked`, and `banjo_deko3d_barrier_merge = false`.
