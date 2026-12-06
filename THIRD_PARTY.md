# Source provenance

- Switch-capable ReXGlue SDK: [slicey64/rehatched-nx](https://github.com/slicey64/rehatched-nx), revision `e54087eeb70d75a3fab680ec87b1ea65cd1877e7`, `sdk/`. SDK license: BSD-3-Clause; the parent project and some renderer tools have their own licenses. Original notices are retained in `vendor/`.
- Local SDK changes are explicitly recorded in `patches/rehatched-sdk.patch`: portable ARM CRC32 intrinsics, indexed graph notifications and gap cleanup, branch classification using the actual emitting function when functions overlap, a configurable early startup config filename, inclusive heap-range bounds, checked startup allocations, and real self-process handles for emulator memory mappings. `patches/rehatched-memory-diagnostics.patch` adds sampled allocation-failure diagnostics without changing allocation results. They are local modifications, not upstream behavior.
- FAT3 v8 archive layout reference: [Gibbed.Disrupt](https://github.com/gibbed/Gibbed.Disrupt), `EntrySerializerV08.cs`, `BigFileV3.cs`, and `CompressionSchemeV5.cs` (zlib license). `tools/inspect_assets.py` is a local read-only inspector, not the original Gibbed unpacker.
- Shader translator: the vendored XenosRecomp/reNut toolchain in rehatched-nx. Shader conversion tests are separate from runtime graphics integration.
- `tools/map_d3d.py` uses the vendored rehatched-nx `tools/d3d_match.py` instruction tokenizer. State table indices, default values, literal instruction words and branch relationships provide additional checks. The map is static analysis, not runtime validation.
- Separate stable test emulator: [official Ryujinx 1.3.3 release](https://git.ryujinx.app/projects/Ryubing/releases/tag/1.3.3). Binaries and the isolated profile remain under ignored `out/emulator/`.
- Game data, decrypted images and generated C++ remain local in ignored directories. They are not repository source assets.

## Additional references and license boundaries

- [FC4-NX](https://github.com/Steammaker212/FC4-NX), revision `e0ec632b4ad3d90ca1a65bf918b6f28888542c3b`: the focused `BaseHeap::AllocRange` ceiling fix, guest shader registration observer model, and Disrupt/Dunia renderer fixes (`scale_by_pitch`, `resolve_7e3_bits`, page-keyed resolve slots). Its SDK code retains BSD-3-Clause; the port repository is GPL-3.0.
- [jc2nx](https://github.com/Vasin228/jc2nx): Switch CPU optimization patterns (`REX_FPCR_ONE_MODE`, lockless CAS overrides, libnx `fast_sync`, and command-buffer `p032` optimizations).
- [reNut](https://github.com/masterspike52/reNut), by masterspike52 and contributors: the renderer fetched through the pinned base. The base's notices describe author permission for reuse by its ports; this repository does not grant broader rights to that dependency. The renderer source is not redistributed in this tree.
- [plume](https://github.com/renderbag/plume), deko3d, uam, devkitPro and libnx: renderer/compiler/platform dependencies fetched or supplied by the toolchain, retaining their licenses.
- [Xenia](https://github.com/xenia-project/xenia), by Ben Vanik and contributors: portions of the SDK runtime. Original file notices remain in the fetched dependency and SDK patch context.
- [renderbag/dxc-bin](https://github.com/renderbag/dxc-bin), revision `12395e36295f950361ca842d8cc461492412facc`: the macOS DXC tools fetched by the graphics bootstrap. No DXC binaries are committed here.

Port glue and tools in this repository use GPL-3.0 ([LICENSE](LICENSE)). SDK modifications in `patches/rehatched-sdk.patch` and `patches/rehatched-memory-diagnostics.patch` follow [the SDK's BSD-3-Clause license](LICENSES/ReXGlue-BSD-3-Clause.txt). Renderer/backend patches in `patches/renut-disrupt-renderer.patch` and `patches/plume-deko3d-uam-size-guard.patch` follow the respective upstream dependency licenses. Translator modifications in `patches/xenos-deko-only.patch` follow [XenosRecomp's MIT license](LICENSES/XenosRecomp-MIT.txt).

The pinned base's [original third-party notices](LICENSES/rehatched-THIRD-PARTY-NOTICES.md) are included for reference with documentation links resolved to the pinned upstream revision; statements about that port and its authors describe the dependency, not authorship of the new Watch Dogs glue. Dependencies fetched under `vendor/` are excluded from Git and retain their own notices.

The optional `patches/ryujinx-1.3.3-clip-distance.patch` and `patches/ryujinx-1.3.3-vtg-bounds.patch` modify the official Ryujinx 1.3.3 source (`e2143d43bcb6762340d8a01f20e7b5fdf104f02f`) under [its MIT license](LICENSES/Ryujinx-MIT.txt). They adjust VS-to-compute clip-distance transport and vertex-buffer index bounds; they are host emulator fixes, separate from the Switch port. The stock emulator is preserved.
