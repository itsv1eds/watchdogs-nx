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

The current base is [rehatched-nx](https://github.com/slicey64/rehatched-nx), pinned to a specific revision. The [Far Cry 4 NX](https://github.com/Steammaker212/FC4-NX) port also informed the allocator fix and shader registration approach. Dependencies retain their upstream licenses; see [Third-party notices](THIRD_PARTY.md).

## Current progress

| Area | Verified state |
| --- | --- |
| PowerPC code generation | Completed; 455 generated C++ translation units |
| Graphics integration | Renderer library compiled; 289 hooks registered |
| Game shaders | 13,964 containers converted to deko3d SPIR-V and GLSL; external package built |
| Default shader compilation | 32 representative shaders compiled to DKSH with uam |
| Stable emulator memory test | Passed in ordinary Ryujinx 1.3.3 using an isolated profile |
| Complete game executable | NRO built; intro, Russian startup notice and title screen captured in patched stable Ryujinx 1.3.3 |
| Offline startup progression | Scripted A/X input reaches brightness calibration and the main menu |
| Physical Switch boot, menu & audio | Verified on Switch hardware: stable **60 FPS** main menu (Run 022–023), working XMA2/Dare audio (`470/470` non-zero PCM buffers), full `1280×720` output, clean exit-to-menu |
| 3D cutscenes & gameplay state | **15–25.9 FPS** in 3D gameplay on Switch hardware (Run 022–023, up from ~5 FPS after `jc2nx` CPU optimizations + `store_cards` + 9,921-variant DKSH cache); root cause of dark 3D lighting isolated via Run 023 frame trace (`1200×720` HDR lighting targets vs `1152×648` resolve alias mismatch) |
| Saves, full campaign, Title Update 4 & DLC | Save/load verified on Switch hardware; full campaign, TU4 and DLC remain unverified |

A successful compiler check, memory probe or shader conversion is recorded separately from a successful game run. [Detailed status and limitations](docs/status.md).

## Verified startup output

The latest physical Switch capture below shows Aiden in the menu background (Run 011). The on-screen performance overlay is part of the original capture. Menus render, but the interactive 3D scene is still mostly black and runs at approximately 5–7 FPS. The earlier startup captures were taken in patched stable Ryujinx 1.3.3.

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

## What comes next

- Fix the `ColorAliasesLocked` / `SyncColorViewLocked` pitch/dimension mismatch (`1200×720` 7e3 HDR deferred lighting targets vs `1152×648` resolve views) isolated by the Run 023 frame trace so the lit 3D world renders properly.
- Push 3D gameplay from 15–25.9 FPS to a stable 25–30 FPS on Switch hardware (reduce dynamic stream range copies and remaining CPU frame time).
- Validate extended campaign progression beyond the opening mission.
- Integrate Title Update 4 and DLC with matching code generation.

Verified screenshots, performance measurements and installation instructions will be added after the corresponding checks pass. Game-derived build outputs remain local.

## Credits

This project builds on ReXGlue/Xenia, reNut, plume, deko3d, uam, devkitPro and libnx, and the work behind rehatched-nx, renut-nx, sa2-nx, FC4-NX and related Switch recompilation ports. See [Third-party notices](THIRD_PARTY.md) for attribution and license boundaries.

Port glue and tools are GPL-3.0. The SDK patch follows the SDK's BSD-3-Clause license; the shader translator patch follows XenosRecomp's MIT license. Watch Dogs is a Ubisoft trademark. This is an independent project, unaffiliated with Ubisoft, Microsoft or Nintendo.
