<div align="center">

<img src="app/icon.jpg" alt="watchdogs-nx icon" width="128" height="128" />

# watchdogs-nx

**Watch Dogs · Xbox 360 → Nintendo Switch**

An experimental static recompilation port, powered by ReXGlue and a native deko3d renderer.

[![Source checks](https://github.com/itsv1eds/watchdogs-nx/actions/workflows/source-checks.yml/badge.svg)](https://github.com/itsv1eds/watchdogs-nx/actions/workflows/source-checks.yml)
![Status](https://img.shields.io/badge/status-early_development-yellow)
![Target](https://img.shields.io/badge/target-Nintendo_Switch-e60012)
![Renderer](https://img.shields.io/badge/renderer-deko3d-00b7c2)
[![License](https://img.shields.io/badge/license-GPL--3.0-blue)](LICENSE)

[Status](docs/status.md) · [Building](docs/building.md) · [Architecture](docs/architecture.md) · [Porting notes](docs/porting-notes.md) · [Contributing](CONTRIBUTING.md)

</div>

> [!IMPORTANT]
> **Active optimization phase. Boot, menus, audio, cutscenes and in-game mission triggers run crash-free on physical Nintendo Switch hardware, while 3D rendering accuracy and gameplay frame rate are still being optimized. No binary release is distributed.**
> This repository contains port code, configuration and tools. Supply your own Xbox 360 game files; game assets, generated game source, shaders, console keys and firmware are excluded.

## About

`watchdogs-nx` translates the Xbox 360 game's PowerPC executable to C++ with [ReXGlue](https://github.com/rexglue/rexglue-sdk), then compiles it for the Switch's ARM64 CPU. A Direct3D-level renderer adapts guest draw calls through reNut, plume and deko3d.

The current base is [rehatched-nx](https://github.com/slicey64/rehatched-nx), pinned to a specific revision. The [Far Cry 4 NX](https://github.com/Steammaker212/FC4-NX) port informed the allocator fix, shader registration, and Disrupt/Dunia renderer fixes, and [jc2nx](https://github.com/Vasin228/jc2nx) informed the Switch CPU optimizations. Dependencies retain their upstream licenses; see [Third-party notices](THIRD_PARTY.md).

## Current progress

| Area | Verified state |
| --- | --- |
| PowerPC code generation | Completed; 455 generated C++ translation units (instrumented with `store_cards` / `REX_CARD_VIEWS_ONLY`) |
| Graphics integration | Renderer library compiled; 289 hooks registered |
| Game shaders | 13,964 containers converted to deko3d SPIR-V and GLSL; external package built; 10,013 runtime DKSH variants precompiled locally |
| Default shader compilation | 32 representative shaders compiled to DKSH with uam |
| Stable emulator memory test | Passed in ordinary Ryujinx 1.3.3 using an isolated profile |
| Complete game executable | NRO built; intro, Russian startup notice and title screen captured in patched stable Ryujinx 1.3.3 |
| Offline startup progression | Scripted A/X input reaches brightness calibration and the main menu |
| Physical Switch boot, menu & audio | Verified on Switch hardware: stable **60 FPS** main menu (Runs 022–027), working XMA2/Dare audio (`470/470` non-zero PCM buffers), full `1280×720` output, clean exit-to-menu |
| 3D cutscenes & gameplay state | **Full 3D color lighting, shadows, reflections, SSAO & textures verified on physical Switch** (Runs 035–036, `0` crashes, 10,013-variant DKSH cache); Run 037 adds `F3NX` vertex texture barrier (`banjo_deko3d_vertex_texture_barrier`) for cloth/skinning streaks and unlocked DKSH cache + post-present housekeeping to eliminate 5–7 s area-transition freezes |
| Saves, full campaign, Title Update 4 & DLC | Save/load verified on Switch hardware; **in-place STFS DLC loading** (`sdmc:/switch/watchdogs-nx/dlc/`, no SD unpacking) implemented in Run 037 (hardware test pending); full campaign and TU4 remain unverified |

A successful compiler check, memory probe or shader conversion is recorded separately from a successful game run. [Detailed status and limitations](docs/status.md).

## Verified startup output

The physical Switch capture below is an earlier baseline showing Aiden in the menu background (Run 011, when 3D ran at ~5–7 FPS; current builds reach **60 FPS** in menus and **19.7–26.5 FPS** in 3D gameplay). The on-screen performance overlay is part of the original capture. Earlier startup captures were taken in patched stable Ryujinx 1.3.3.

![Aiden in the menu background on physical Nintendo Switch, Run 011](docs/screenshots/aiden-switch.jpg)

<details>
<summary>Earlier startup captures</summary>

![Watch Dogs title screen rendered by the port](docs/screenshots/title-screen.png)

![Ubisoft intro rendered by the port](docs/screenshots/first-boot-ubisoft.png)
![Russian startup notice rendered by the port](docs/screenshots/first-boot-notice-ru.png)

</details>

## Supported input

Development currently targets this **base executable**:

- Title ID: `555308B7`
- Media ID: `36AA5B8D`
- XEX version: `0.0.0.2`
- XDK library version: `2.0.21256.0`
- Entrypoint: `game.xex`

Other revisions are unverified. The exact executable fingerprint and current mappings are documented in [Porting notes](docs/porting-notes.md). TU4 must not be applied to a build generated for the base executable.

## Building

The current development host is **Apple Silicon macOS**, with devkitPro/devkitA64 and libnx for the Switch target. This is a developer workflow; a fresh checkout has not yet completed an end-to-end reproduction.

```sh
git clone https://github.com/itsv1eds/watchdogs-nx.git
cd watchdogs-nx
bash tools/bootstrap_macos.sh
```

Continue with [the build guide](docs/building.md) to prepare your game files, build the host shader tools and compile the Switch executable. Local outputs stay under ignored `out/` and `vendor/` directories.

## DLC (in-place STFS loading)

Place your own Xbox 360 Watch Dogs DLC packages (`LIVE`/`PIRS`/`CON `, Title ID `555308B7`, content type `00000002` — e.g. Bad Blood Part 1 & 2, Conspiracy!, Season Pass, Access Granted Pack) anywhere under `sdmc:/switch/watchdogs-nx/dlc/` (flat files or original `Content/0000000000000000/555308B7/00000002/...` subfolders). The port registers their headers on startup and mounts each STFS package read-only in place without unpacking ~2.65 GB onto the SD card.

## What comes next

- Hardware-verify Run 037 on physical Switch: in-place loading of all 5 Watch Dogs DLC packages, elimination of 5–7 s area-transition hitches (unlocked DKSH cache + coalesced 1 s `fsync`), and cloth/skinned-mesh streak removal (`banjo_deko3d_vertex_texture_barrier`).
- Push 3D gameplay to a stable 25–30 FPS on Switch hardware.
- Validate extended campaign progression beyond the opening mission.
- Integrate Title Update 4 with matching code generation.

Verified screenshots, performance measurements and installation instructions will be added after the corresponding checks pass. Game-derived build outputs remain local.

## Credits

This project builds on ReXGlue/Xenia, reNut, plume, deko3d, uam, devkitPro and libnx, and the work behind [Blume](https://github.com/VibePorter/Blume) (by VibePorter), rehatched-nx, renut-nx, F3NX, ssasr-nx, sa2-nx, FC4-NX, jc2nx, sleeping-dogs-nx and related Switch recompilation ports. See [Third-party notices](THIRD_PARTY.md) for attribution and license boundaries.

Port glue and tools are GPL-3.0. The SDK patch follows the SDK's BSD-3-Clause license; the shader translator patch follows XenosRecomp's MIT license. Watch Dogs is a Ubisoft trademark. This is an independent project, unaffiliated with Ubisoft, Microsoft or Nintendo.
