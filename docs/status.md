# Development status

Last reviewed: **2026-11-29**. This page reports evidence from local development, not a claim of playability.

## Completed checks

- Generated 917 files, including 455 PowerPC recompilation translation units. No unresolved-branch diagnostics remained after the function-ownership fix.
- Compiled all 455 generated PowerPC translation units with devkitA64 and linked the complete Switch NRO. Game units retain production optimization; the large function-registration unit uses `-O0` to avoid pathological compiler time.
- Built the complete native renderer object library and its Switch dependencies.
- Matched 286 of 292 reference D3D hooks. Of these, 245 have identical non-branch instruction words; state-table indices corroborate 222 state handlers. The additional pixel-shader registration observer brings the registered total to 287.
- Extracted 13,964 unique shader containers: 9,263 pixel shaders and 4,701 vertex shaders. All were converted to deko3d SPIR-V and GLSL without reported failures.
- Built the external GLSL package, approximately 94 MiB. Full shader metadata matched the independent frontend output byte for byte.
- Compiled 32 representative shaders through uam to DKSH. This does not cover every runtime shader variant.
- Passed allocator boundary checks through the actual SDK `BaseHeap::AllocRange` implementation.
- Passed a guest-memory NRO probe in ordinary Ryujinx 1.3.3: 4 GiB virtual reservation, commit, two aliases and bidirectional reads/writes on four pages. The test used a separate profile and left the normal user configuration unchanged.

## In progress

The first complete NRO was tested in ordinary Ryujinx 1.3.3 with an isolated profile. The native deko3d device, runtime shader compiler self-test, 1280×720 swapchain, guest-memory arena, game-file mount and function table initialized successfully. Guest startup then reached `rex::runtime::InvalidFunctionTrap` through `sub_832F8F18` and aborted before any verified game frame. The missing target was identified as virtual-dispatch wrapper `0x82CC4F30`. After registering 48 wrappers, a second run passed that call and reached another missing wrapper at `0x832F6AD8`. The manifest now contains 137 additional wrapper entrypoints, checked against instruction patterns and entry boundaries/data pointers. Generation and rebuilding passed. The next ordinary-emulator run passed both previous traps, reached the first render-target resolve, and then stopped at an unregistered function, `0x839108D8`, referenced by a 49-slot table at `0x82259420`. A data-pointer table scan found 449 additional targets with instruction-boundary evidence, including 15 in that runtime table. The rebuilt executable passed that trap, registered its audio render client and progressed further through startup. It then stopped at `0x826D0C78`, a callback address constructed by instructions at `0x826D96D4` and `0x826D96E8`. A clobber-aware scan of materialized code pointers added 56 further entrypoints; nearby address labels were excluded after they produced invalid branch splits. Regeneration has zero unresolved-target diagnostics. The rebuilt NRO passed the callback, created further render targets and opened the Ubisoft intro movie. The current failure is a host-side Ryujinx SPIR-V translator exception, `KeyNotFoundException: Output.Position.0.0`, during the first geometry-shader pipeline. This is separate from the previous guest dispatch traps. Disabling vertex-output pruning or asynchronous variants did not resolve it. The optional clip-distance transport patch was then built into a separate emulator from the same 1.3.3 tag and passed this host exception in two runs. Both runs subsequently failed on guest memory access `0x01200004` inside `sub_824D4988`; that path is under investigation. Renderer frame counters advanced, but capture requests returned no present image, so no visual or gameplay result is claimed. The normal user configuration was unchanged.

The local follow-up script rebuilds incrementally, stages runtime files and performs a bounded emulator run with logs and frame captures. These steps do not mark gameplay as verified automatically.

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
