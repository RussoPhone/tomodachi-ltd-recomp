# RecompLauncher (Linux x86-64)

Select your own base-game `.nsp` (v1.0.0, no update) and `prod.keys` in Easy Setup. If your
dump needs a title key, select your own `title.keys` as well. Nothing from the game or console
is included in the release. The native recompile still happens locally and can take hours.

Install the same build dependencies as in [the README](../README.md), plus `xvfb-run` and
`xauth` for the installer's private virtual display (on Arch, `xorg-server-xvfb` and
`xorg-xauth`; on Debian-based systems, `xvfb` and `xauth`). Easy Setup does not install OS
packages. Stock SteamOS and the Flatpak of RecompLauncher do not automatically provide the native
toolchain. Use the project's [container instructions](COMPATIBILITY.md) if those dependencies
are not available to the launcher; Easy Setup in those environments is not verified.

The launcher goes straight into the game. Its settings include fullscreen, window size and
Safe Mode. It can back up the default save directory under `recompdata/project/local/user-nxrt`.
Standalone installs and their profiles are not moved or overwritten. If switching from a
standalone install, back up the old save first; use the launcher restore feature for compatible
RecompLauncher backups, or copy a standalone save manually with both instances closed. Only
the save path is declared for backup; build files, logs and keys are not included.

## Packaging for maintainers

For a ref containing the integration, run `scripts/make-appimage.sh <ref> [output-dir]`
with `appimagetool`. It puts the same AppDir in the Linux-x64 AppImage and portable tarball,
with `recomplauncher.json` at the root of both. The separate source archives are marked
`-source` and are not launcher installs. As before, publish only the project's source and
launcher, never builds generated using game data, dumps or console keys.

Before a stable release, test Easy Setup, Play, and backup/restore on a clean Linux x86-64
system with the dependencies installed. Use a disposable launcher library and a disposable
save for the upgrade test; check that the save survives an update and the standalone save
directory is untouched. This is not a Windows build or a Steam Deck graphics fix.
