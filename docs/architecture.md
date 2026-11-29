# Architecture

```mermaid
flowchart LR
    XEX[Your game.xex] --> RX[ReXGlue code generation]
    RX --> CPP[Generated PowerPC C++]
    CPP --> CC[devkitA64 compiler]
    CC --> NRO[Switch executable]
    DATA[Your shader containers] --> XR[XenosRecomp / DXC]
    XR --> SPV[deko3d SPIR-V]
    SPV --> GLSL[SPIRV-Cross / GLSL conversion]
    GLSL --> PKG[External GLSL package]
    NRO --> RT[SDK runtime + guest game code]
    RT --> D3D[Mapped Direct3D hooks]
    PKG --> GPU[reNut / plume / deko3d]
    D3D --> GPU
```

## Runtime

The SDK supplies the guest kernel-facing services, filesystem, threading, input and audio interfaces. The app loads `game.xex` from a neighboring `game_root` directory. The static executable and original XEX must describe the same game revision.

The app configures a detached native graphics path. D3D hooks use game-specific addresses and device data; the original shader registration functions run before host shader metadata is recorded. Original guest code remains responsible for game logic.

## Dependency layout

- `app/`: Watch Dogs app glue, manifests, address mappings and development settings.
- `tools/`: asset inspection, code generation, shader processing, build and diagnostic tools.
- `patches/`: focused changes to the pinned SDK and XenosRecomp dependency.
- `vendor/`: fetched dependencies; ignored by Git.
- `out/`: local game copy, generated images, shader cache, binaries, logs and emulator profile; ignored by Git.

`prepare_renderer.py` creates an adapted renderer under `out/runtime`. It remaps confirmed hooks and globals, leaves unresolved handlers unregistered, and imports the shared configuration declarations required by that renderer. It preserves upstream source notices.

## Verification boundaries

The graph regression harness checks generator behavior. The heap harness exercises real SDK allocations. The memory probe exercises actual Switch SDK memory mapping in an emulator. Shader checks validate conversion/compilation. None of these independently proves a correct game frame or playable game.
