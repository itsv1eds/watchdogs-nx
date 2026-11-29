# Development status

Last reviewed: **2026-11-29**. This page reports evidence from local development, not a claim of playability.

## Completed checks

- Generated 917 files, including 455 PowerPC recompilation translation units. No unresolved-branch diagnostics remained after the function-ownership fix.
- Compiled all 455 generated PowerPC translation units with devkitA64 and linked the complete Switch NRO. Game units retain production optimization; the large function-registration unit uses `-O0` to avoid pathological compiler time.
- Built the complete native renderer object library and its Switch dependencies.
- Matched 286 of 292 reference D3D hooks. Of these, 245 have identical non-branch instruction words; state-table indices corroborate 222 state handlers. The additional pixel-shader registration observer brings the registered total to 287. Three additional command-buffer observers/replay hooks bring it to 290.
- Extracted 13,964 unique shader containers: 9,263 pixel shaders and 4,701 vertex shaders. All were converted to deko3d SPIR-V and GLSL without reported failures.
- Built the external GLSL package, approximately 94 MiB. Full shader metadata matched the independent frontend output byte for byte.
- Compiled 32 representative shaders through uam to DKSH. This does not cover every runtime shader variant.
- Passed allocator boundary checks through the actual SDK `BaseHeap::AllocRange` implementation.
- Passed a guest-memory NRO probe in ordinary Ryujinx 1.3.3: 4 GiB virtual reservation, commit, two aliases and bidirectional reads/writes on four pages. The test used a separate profile and left the normal user configuration unchanged.

## In progress

The latest NRO completed a bounded 120-second run in the isolated, patched stable Ryujinx 1.3.3 build. The previous shader-translator and guest-memory exceptions did not recur. The normal user configuration was unchanged. Original command-buffer Begin/End now feed native recording and replay; both command-buffer offsets and the inline allocator ABI were corrected against the guest instructions.

Renderer counters and recorded draws advance, but native capture requests return no present image. Visual output, input and playability remain unverified. The next investigation concerns front-buffer header identity and presentation. Stock, unmodified Ryujinx 1.3.3 still needs the documented host clip-distance fix for this geometry-shader path.

The local follow-up script rebuilds incrementally, stages runtime files and performs a bounded emulator run. An explicit `--emulator` selects the isolated modified stable build; no run automatically marks gameplay verified.

## Unverified and incomplete

- No verified title screen or in-game frame.
- No gameplay, input, audio, save/load or campaign validation.
- No frame-rate or memory-budget claims.
- No physical Switch test.
- TU4 compatibility was checked against the base patch signature, but the update is not applied. DLC is not integrated.
- Six reference handlers remain unregistered: display-mode query, DrawVerticesUP, volume-texture level query, vertex/pixel shader creators and vertex-declaration query. A missing match does not prove a function is absent; runtime usage still needs investigation.
- The complete shader set has not been compiled through every uam specialization.
- Fresh-clone reproduction of the entire workflow has not been completed.

There are no gameplay screenshots or playable binary releases at this stage. Source-check CI only validates repository/script hygiene; it does not build or run the proprietary game.
