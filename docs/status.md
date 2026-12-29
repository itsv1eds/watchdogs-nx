# Development status

Last reviewed: **2026-12-29** (`v1.0.0`).

## Summary

| Area | Status | Notes |
| --- | --- | --- |
| Architecture | **Unified self-contained tree** | `sdk/`, `app/`, `tools/`, `shaders/` based on `makaka393/watchdogs-nx` (`88a8d17f`) + `renut_nx_ultimate_base` (`9c895ec8`) Ports 774/960/1012/1093/1110 |
| Target executable | **TU4 `0.0.4.2`** (`555308B7`, Media ID `714CDC0C`) | Fresh codegen + 89-step `post_codegen.py` (`poll_turns`, `store_cards`, `card_groups`, 417 localized hot/bulk functions) + `check_hook_calls.py --fix` (`599/599` hooks) |
| Shaders | **Built & hardware-verified** | 13,964 GLSL shaders embedded in `.rodata` + **`19,012`-record** BDKC v2 ZSTD dict `deko3d_shaders.bin` (`44.8 MiB`) + verified `.idx` (`297 KiB`), loaded in **`50 ms`** |
| Switch build | **Verified on physical Switch (`v1.0.0`)** | 11-min continuous gameplay: **`27.63 FPS` median** (`26.74` mean, sustained **`27–29.4 FPS`**), render thread `11.16 ms/frame`, GPU `26.18 ms/frame`, **0 crashes**, **0 OOM** |
| DLC (in-place STFS) | **Verified on physical Switch** | All **5 DLC packages** registered & mounted read-only from `dlc/` (`0 B` unpacked); `watchdogs_keep_stfs = true` and Switch `dlc/` paths removed from `watchdogs_startup_overlay.cpp` |
| Audio & streaming | **Verified on physical Switch** | XMA2/Dare audio, `.fat`-indexed read-ahead (`rex_io_ahead_kb = 256`, `rex_io_ahead_whole_mb = 0`), optional `REX_HAS_OPUS` |

## Hardware verification notes (`v1.0.0`)

- Measured over 66 × 10 s windows (~11 minutes) on physical Nintendo Switch (handheld mode, `renut_001.log`, `banjo_profiler.log`, `deko3d.log`):
  - `FPS`: min `19.89`, median **`27.63`**, mean **`26.74`**, max **`29.38`** (locked to 30).
  - Frame times: render thread median `11.16 ms`, GPU median `26.18 ms`.
  - Stability: `0` crashes, `0` OOM, `switch_core_relief_ms = 100` recovered stalls cleanly (~`53 ms`).
  - DoF CoC fix (`0.001 → 0.03`): applied to `6/6` shaders.
- After the run, **+2,295** newly discovered variants from `pipeline_list.bin` (`8,095` pipelines) and `deko3d.log` were precompiled on host and merged into `deko3d_shaders.bin` (`16,717 → 19,012` records), including 4 of the 7 oversized (`>256 KiB` GLSL) vertex shaders (`vs_F12A5409070A1AC0`, `vs_3BE66DAE981A73BB`, `vs_7EB2D923FBE49444`, `vs_08C69BAFAE10908B`). The 3 remaining base shaders (`d68120104ca9b720`, `822bfea5140561e6`, `868c7337e890de87`) hit the 300 s host `uam` timeout and remain safely skipped by the runtime `>256 KiB` OOM guard on Switch.
