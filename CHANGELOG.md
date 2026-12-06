# Changelog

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
