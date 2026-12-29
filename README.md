<div align="center">

<img src="app/icon.jpg" alt="watchdogs-nx icon" width="128" height="128" />

# watchdogs-nx

**Watch Dogs (Xbox 360, TU4) → Nintendo Switch**

Self-contained static recompilation port powered by **ReXGlue**, **reNut's native deko3d renderer**, and **Horizon spin/stall hardening**.

[![Source checks](https://github.com/itsv1eds/watchdogs-nx/actions/workflows/source-checks.yml/badge.svg)](https://github.com/itsv1eds/watchdogs-nx/actions/workflows/source-checks.yml)
![Target](https://img.shields.io/badge/target-Nintendo_Switch-e60012)
![Game](https://img.shields.io/badge/game-TU4%20(0.0.4.2)-3fc4d6)
![Renderer](https://img.shields.io/badge/renderer-deko3d-00b7c2)
[![License](https://img.shields.io/badge/license-GPL--3.0-blue)](LICENSE)

[Status](docs/status.md) · [Building](docs/building.md) · [Architecture](docs/architecture.md) · [Changelog](CHANGELOG.md) · [Third-party notices](THIRD_PARTY.md)

</div>

> [!IMPORTANT]
> **No copyrighted Xbox 360 game files (`game_root/`, `update/`, `dlc/`) are distributed.** Prebuilt Switch release binaries (`watchdogs.nro`, `watchdogs.toml`, `deko3d_shaders.bin`, `.idx`) are published under [GitHub Releases (`v1.0.0`)](https://github.com/itsv1eds/watchdogs-nx/releases/tag/v1.0.0). Supply your own Xbox 360 copy of *Watch Dogs* (`Title ID 555308B7`) + **Title Update 4 (`game.xex 0.0.4.2`, Media ID `714CDC0C`)**.

## Hardware performance (`v1.0.0`)

Verified on physical Nintendo Switch (handheld, 11-minute gameplay session, `frame_cap = "30"`):
- **27.63 FPS median** (`26.74 FPS` mean, sustained **`27–29.4 FPS`**), render thread `11.16 ms/frame`, GPU `26.18 ms/frame`.
- **0 crashes**, **0 OOM**, **`50 ms`** DKSH shader cache load, all **5 DLC packages** mounted in place (`0 B` unpacked).

## What changed in the unified architecture

After our joint audit with Codex across `makaka393/watchdogs-nx`, `renut_nx_ultimate_base`, and recent SwitchPorts, the repository is now a self-contained tree (`sdk/`, `app/`, `tools/`, `shaders/`) resolving the 7 root causes behind earlier hangs and crashes:

1. **Horizon OS spin-wait deadlock:** `poll_turns.py` instruments 23 guest spin loops (38 back-edges) + `watchdogs_wave38_natives.cpp` (`switch_poll_spin_us = 20`, `switch_poll_rest_us = 25`), paired with `switch_core_relief_ms = 100`.
2. **First-touch memory commit fault (Port 960):** `RexGmIsCommitted` + `commit_first_touch_rule.h` commit uncommitted guest pages on first access.
3. **deko3d command buffer overrun (Port 774):** `CommandBlockSlack = 256` prevents vertex-bind writes past 1 MiB command blocks.
4. **Missing TU4 thunks & native kernels:** Added `watchdogs_thunks.cpp` (4 `bctr` dispatchers + 7 TU4 thunks) and `JobRingPop`.
5. **SD streaming bottlenecks:** Dunia/Disrupt v8 `.fat`-indexed read-ahead (`rex_io_ahead_kb = 256`, `rex_io_ahead_index = true`, `rex_io_ahead_whole_mb = 0`).
6. **Rendering & stability fixes:** Ports 1012 (`StoreIoStatus`), 1093 (uncached deko3d query pool), and 1110 (`WindowFormatLeftUnset` on FW 23.0.1); fixed TU4 traffic config VA `0x84121ED8`; restored `renut_wd_dof_coc_epsilon` (6 CoC shaders) and `perWarpScratchMemorySize = 256 KiB`.
7. **Unified shader & store-card pipeline:** 13,964 optimized GLSL shaders embedded in `.rodata` (no external `deko3d_glsl.bin` needed), **19,012-record** BDKC v2 ZSTD dictionary `deko3d_shaders.bin` (`44.8 MiB`) + `.idx`, and `store_cards`/`card_groups` instrumentation.

## SD card layout

Launch via **Title Override** (hold **R** while starting an installed game) or a **39-bit NSP forwarder** — Album applet mode lacks memory.

```text
sdmc:/switch/watchdogs-nx/
  watchdogs.nro          # Built Switch executable (embedded 13,964 GLSL shaders)
  watchdogs.toml         # Runtime configuration (app/watchdogs_switch.toml)
  deko3d_shaders.bin     # BDKC v2 ZSTD Maxwell DKSH cache (19,012 records, ~45 MiB)
  deko3d_shaders.bin.idx # Sidecar cache index (~297 KiB)
  game_root/             # Extracted game files (or disc1/ + disc2/)
  update/                # Optional TU4 files (or Update/)
  dlc/                   # Raw Xbox 360 STFS DLC packages (mounted in place, never unpacked)
```

> Do **not** place an external `deko3d_glsl.bin` beside `watchdogs.nro` — it is already embedded in `.rodata`, and an external copy triggers a redundant 64 MiB heap read. Delete any stale `deko3d_runtime.bin` when upgrading.

## Building (Apple Silicon macOS)

Requires devkitPro (`devkitA64`, `libnx`, `deko3d`), host `spirv-cross`/`zstd`/Python 3.14, and your own TU4 game files. See [docs/building.md](docs/building.md).

```sh
./out/rexglue-mac codegen app/renut_manifest.toml
./tools/pyshim/python3 tools/post_codegen.py
cmake -S app -B app/out/switch-release -G Ninja -DBANJO_PGO=use -DBANJO_SWITCH_LTO=ON
cmake --build app/out/switch-release --target renut -j8
```

## Credits

Built on [ReXGlue](https://github.com/rexglue/rexglue-sdk), [reNut](https://github.com/masterspike52/reNut), [plume](https://github.com/renderbag/plume), `deko3d`, and `uam`, incorporating work from:
- **[makaka393/watchdogs-nx](https://github.com/makaka393/watchdogs-nx)** — unified self-contained layout, `poll_turns`, `stall_watch_switch`, `watchdogs_thunks`, `.fat` read-ahead, `wd_fields.inc`, and 67-pass GLSL optimizer.
- **[ChanseyIsTheBest/renut_nx_ultimate_base](https://github.com/ChanseyIsTheBest/renut_nx_ultimate_base)** — Ports 774, 960, 1012, 1093, and 1110 stability fixes.
- **[VibePorter/Blume](https://github.com/VibePorter/Blume)**, **[BanhMi93P/watchdogs-nx](https://github.com/BanhMi93P/watchdogs-nx)**, and **[YottaImoto/F3NX](https://github.com/YottaImoto/F3NX)** — TU4 overrides, suffix fetch cache, `renut_wd_dof_coc_epsilon`, in-place STFS DLC mounting, and ZSTD v2 DKSH caching.

Port glue and tools are GPL-3.0 ([LICENSE](LICENSE)); SDK/renderer/translator code retains upstream licenses ([THIRD_PARTY.md](THIRD_PARTY.md)). Watch Dogs is a Ubisoft trademark; this project is unaffiliated with Ubisoft, Microsoft, or Nintendo.
