# Contributing

The project is in early development. Read [status](docs/status.md) and [porting notes](docs/porting-notes.md) before changing runtime assumptions.

## Useful reports

Include the source commit, platform, game title/media/version identifiers, reproduction steps and relevant log excerpts. Distinguish compiler success, a loaded title screen and actual gameplay. Performance claims should include the tested scene and hardware/configuration.

Do not attach game executables, archives, generated game source, converted shaders, firmware or console keys. Keep personal paths and credentials out of public logs.

## Changes

- Keep dependency revisions and patch provenance explicit.
- Check a new hook's address, arguments and device layout against the target executable.
- Preserve guest behavior; document intentional approximations and verification limits.
- Use focused regression checks for generator/runtime fixes.
- Update the English status/build documentation when behavior changes.

Public CI checks source hygiene and script syntax only. Local game inputs and devkitPro are needed for game-dependent validation.
