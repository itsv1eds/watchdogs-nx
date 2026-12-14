<div align="center">

<img src="app/icon.jpg" alt="watchdogs-nx icon" width="128" height="128" />

# watchdogs-nx

**Watch Dogs (Xbox 360, TU4) → Nintendo Switch**

Static recompilation port powered by **ReXGlue** and **reNut's native deko3d renderer**.

[![Source checks](https://github.com/itsv1eds/watchdogs-nx/actions/workflows/source-checks.yml/badge.svg)](https://github.com/itsv1eds/watchdogs-nx/actions/workflows/source-checks.yml)
![Target](https://img.shields.io/badge/target-Nintendo_Switch-e60012)
![Game](https://img.shields.io/badge/game-TU4%20(0.0.4.2)-3fc4d6)
![Renderer](https://img.shields.io/badge/renderer-deko3d-00b7c2)
[![License](https://img.shields.io/badge/license-GPL--3.0-blue)](LICENSE)

[Status](docs/status.md) · [Building](docs/building.md) · [Architecture](docs/architecture.md) · [Changelog](CHANGELOG.md) · [Third-party notices](THIRD_PARTY.md)

</div>

> [!IMPORTANT]
> **No game files or binary releases are distributed.** Supply your own Xbox 360 copy of *Watch Dogs* (`Title ID 555308B7`) + **Title Update 4 (`game.xex 0.0.4.2`)**.

## Current status

- **3D rendering:** Full color lighting, shadows, reflections, SSAO (`R8 ↔ RGBA8` GPU aliasing), DoF sharpness fix (`renut_wd_dof_coc_epsilon`), and cloth/skinning barrier fix (`banjo_deko3d_vertex_texture_barrier`) verified on physical Switch hardware.
- **Performance:** **60 FPS** in menus, **~19 FPS** in 3D gameplay (Run 038) before Run 039/040 upgrades (`wd-s3` codegen, suffix vertex-fetch cache, `renut_batched_uploads`, and `17.2 MB` ZSTD v2 dictionary-compressed shader cache cutting `uam` stalls by 150×).
- **Audio & saves:** XMA2/Dare audio and SD save/load working on Switch hardware.
- **TU4 & DLC:** Targeting **Title Update 4 (`game.xex 0.0.4.2`, Media ID `714CDC0C`)** with automatic `update/` mounting and **in-place STFS DLC loading** (all 5 Xbox 360 DLCs mounted read-only directly from `dlc/` without unpacking ~2.65 GB onto SD).

![Aiden in the menu background on physical Nintendo Switch](docs/screenshots/aiden-switch.jpg)

## SD card layout

Launch via **Title Override** (hold **R** while starting an installed game) or a **39-bit NSP forwarder** — Album applet mode does not have enough memory.

```text
sdmc:/switch/watchdogs-nx/
  watchdogs.nro          # Built Switch executable (TU4 0.0.4.2)
  watchdogs.toml         # Runtime configuration (app/watchdogs.toml)
  deko3d_glsl.bin        # Pre-translated GLSL shaders (13,964 shaders)
  deko3d_shaders.bin     # ZSTD v2 compressed Maxwell DKSH shader cache (~17 MB)
  game_root/             # Your unpacked Xbox 360 game files (with TU4 game.xex)
  update/                # Optional TU4 files (patch.dat, patch.fat, default.xexp)
  dlc/                   # Optional raw Xbox 360 STFS DLC packages (read in place, no unpacking)
```

## Building (Apple Silicon macOS)

Requires devkitPro (`devkitA64`, `libnx`, `deko3d`) and your own Xbox 360 game files. See [docs/building.md](docs/building.md) for the full guide.

```sh
git clone https://github.com/itsv1eds/watchdogs-nx.git
cd watchdogs-nx
bash tools/bootstrap_macos.sh
bash tools/codegen.sh
python3 tools/prepare_renderer.py
cmake --build out/switch --target watchdogs -j4
```

## Credits

Built on [ReXGlue](https://github.com/rexglue/rexglue-sdk), [reNut](https://github.com/masterspike52/reNut), [plume](https://github.com/renderbag/plume), `deko3d`, `uam`, and [rehatched-nx](https://github.com/slicey64/rehatched-nx), with key fixes and optimizations from:
- **[VibePorter/Blume](https://github.com/VibePorter/Blume)** — TU4 (`0.0.4.2`) overrides & `wd-s3` codegen profile, suffix vertex-fetch cache, `renut_batched_uploads`, and `renut_wd_dof_coc_epsilon`.
- **[YottaImoto/F3NX](https://github.com/YottaImoto/F3NX)** & **[ChanseyIsTheBest/ssasr-nx](https://github.com/ChanseyIsTheBest/ssasr-nx)** — in-place STFS DLC mounting, `banjo_deko3d_vertex_texture_barrier`, unlocked DKSH cache + ZSTD v2 compression, and post-present housekeeping.
- **[Steammaker212/FC4-NX](https://github.com/Steammaker212/FC4-NX)**, **[Vasin228/jc2nx](https://github.com/Vasin228/jc2nx)**, and **[BanhMi93P/sleeping-dogs-nx](https://github.com/BanhMi93P/sleeping-dogs-nx)** — Disrupt/Dunia renderer fixes, Switch CPU/sync optimizations, and Horizon spinlock hardening.

Port glue and tools are GPL-3.0 ([LICENSE](LICENSE)); SDK/translator patches retain their upstream licenses ([THIRD_PARTY.md](THIRD_PARTY.md)). Watch Dogs is a Ubisoft trademark; this project is independent and unaffiliated with Ubisoft, Microsoft, or Nintendo.
