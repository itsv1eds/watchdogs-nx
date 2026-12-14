# Development status

Last reviewed: **2026-12-14**. Hardware evidence below comes from physical Nintendo Switch testing.

## Summary

| Area | Status | Notes |
| --- | --- | --- |
| Target executable | **TU4 `0.0.4.2`** (`Media ID 714CDC0C`) | Upgraded from base `0.0.0.2` using `VibePorter/Blume` overrides + `wd-s3` codegen (`0` unresolved, `289` D3D hooks) |
| 3D rendering | **Verified on Switch** (Runs 035–038) | Full color lighting, shadows, reflections, SSAO (`R8 ↔ RGBA8` GPU aliasing), cloth/skinning barrier fix (`banjo_deko3d_vertex_texture_barrier`), and DoF sharpness fix (`renut_wd_dof_coc_epsilon`) |
| Performance | **60 FPS menus / ~19 FPS 3D** (Run 038) | ZSTD v2 cache (`17.2 MB`, `11,544` variants) cut `uam` blocking stalls from `138.5 s` to `0.92 s`; Run 039/040 adds `wd-s3` codegen, suffix fetch cache, and `renut_batched_uploads` |
| Audio & saves | **Verified on Switch** | XMA2/Dare audio and SD save/load working |
| DLC (in-place STFS) | **Verified on Switch** (Run 037) | All 5 Xbox 360 DLC packages mount read-only from `dlc/` without unpacking; TU4 (`0.0.4.2`) unlocks **Bad Blood** alongside Access Granted Pack & Conspiracy! |

## Recent milestones

- **Run 040 (2026-12-14, staged):** Migrated to **Title Update 4 (`game.xex 0.0.4.2`)** with `VibePorter/Blume`'s audited `wd-s3` codegen (`cr`/`ctr`/`xer`/`non_volatile` locals, `elide_lr_stores`, modeless FP, inline divides/conversions), `store_cards`, automatic `update/` mounting for TU4 `patch.dat`/`patch.fat`, and `sub_824219F8` 60 FPS unlock.
- **Run 039 (2026-12-13):** Ported three `VibePorter/Blume` renderer upgrades — suffix-reusing vertex fetch cache keyed by `(end, start % 16)`, `renut_batched_uploads` companion command lists, and `renut_wd_dof_coc_epsilon` DoF sharpness fix.
- **Run 038 (2026-12-10, hardware-verified):** ZSTD v2 dictionary-compressed DKSH cache (`98.7 MB → 17.2 MB`, `397 ms` load) + Horizon spinlock starvation fix (`sleeping-dogs-nx v1.0.6`). Cut `uam: BLOCKING` stalls from `120` (`138.5 s`) down to `7` (`0.92 s`) and raised gameplay to `~19 FPS`.
- **Run 037 (2026-12-09, hardware-verified):** Added in-place STFS DLC mounting (`F3NX`), `banjo_deko3d_vertex_texture_barrier` (fixed diagonal cloth/skinning streaks), unlocked DKSH cache I/O, and post-present housekeeping.
- **Runs 031–036 (2026-12-08, hardware-verified):** Fixed black 3D world lighting via bidirectional `R8 ↔ RGBA8` GPU SSAO aliasing, `AlphaBackedFmt8` swizzle, and `F3NX` `TwoComponent` / `DXT3A` / `Fmt16*_Expand` backports.
