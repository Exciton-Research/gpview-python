# Standalone GPView Python desktop

The packages contain the Python application, a private CPython runtime, NumPy, SciPy, PySide6 Qt Widgets, VTK, Matplotlib, image libraries and FFmpeg. Users do not install Python or Qt separately. The application and calculation implementation are Python; `gpview-cpp` is not a runtime dependency. Builds run locally without GitHub Actions or bot commits.

| Target | Output | Runtime |
| --- | --- | --- |
| Linux x86_64 | AppImage, Debian package, portable tarball | Python 3.14.10, Qt 6.12.0, VTK 9.7.2 |
| Windows x86_64 | Per-user EXE installer with Start menu and desktop shortcuts and an uninstaller | Python 3.14.10, Qt 6.12.0, VTK 9.7.2 |
| Apple Silicon / Intel Mac | Separate unsigned DMGs containing `GPView Python.app` and an Applications link | Python 3.13.18, Qt 6.8.3, VTK 9.7.2 |

The recorded Linux build requires glibc 2.39 or newer, standard desktop graphics drivers and fonts. Its launcher selects Qt XCB by default, including XWayland on Wayland desktops; an explicit `QT_QPA_PLATFORM` setting is preserved. The Debian package declares the system graphics/font dependencies. Windows targets Windows 10 1809 or newer. Mac bundles target macOS 14 or newer. The Mac bindings use Qt 6.8 because the inspected 6.12 Mac bindings have a macOS 26 minimum in their Mach-O headers. The compiler's actual minimum OS is checked instead of relying only on wheel filenames.

All packages are development builds without publisher signing or notarization. Image structure checks on Linux do not establish successful macOS launch or rendering. Windows checks performed through Wine are identified separately from native Windows tests.

See the [recorded 0.2.4 package checks](validation/2026-11-29-ui-0.2.4/README.md) for executed tests, screenshots, artifact hashes and platform limitations.

## Build inputs and provenance

Use Python 3.12 or newer for the packaging tools. Build the GPView wheel first. `python-lock.json` pins the portable CPython source URLs and SHA-256 values. `wheel-lock.json` pins all platform dependency wheels; normal builds use pip's `--require-hashes`. The Mac requirement list selects its compatible binding/runtime versions. The source-built application wheel receives its own hash for each build.

Every payload includes `build-info.json` with its application revision, target, Python/Qt/VTK versions and input hashes. Wheel copyright/license files and the Python license are retained. Linux native-library notices and a hash inventory are collected separately. Optional Mac Qt SQL drivers are omitted because GPView does not use databases and those drivers require external vendor libraries.

Outputs are written to `dist/desktop/`, with build manifests and `SHA256SUMS`. The published 0.2.4 installers are committed using Git LFS, with direct downloads in the repository README. Other generated build outputs remain ignored. Source archives include the packaging tools, assets and input locks.

```sh
python -m pip install build
python -m build --outdir build/installer-wheels
python tools/package_desktop.py --target all --stage-only --jobs 4 \
  --wheel build/installer-wheels/gpview-0.2.4-py3-none-any.whl
```

`--pip /path/to/pip.pyz` supports build environments without an installed pip module. Temporary downloads stay under the build directory. To update dependency versions deliberately, edit the relevant requirement list and use `--refresh-wheel-lock`; review and commit the resulting hashes before distributing a build. Clear that target's old wheel cache when changing its Python ABI or dependency versions.

## Linux

```sh
python tools/package_desktop.py --target linux-x86_64 \
  --wheel build/installer-wheels/gpview-0.2.4-py3-none-any.whl \
  --appimage-tool /path/to/linuxdeploy-plugin-appimage
```

The host needs `dpkg-deb`, `ldd` and the native XCB/Wayland/font libraries required by Qt. Additional extracted system-library prefixes can be passed repeatedly with `--linux-library-dir`. The packager copies their resolved dependencies, excludes graphics drivers/glibc, inventories native hashes, and derives the minimum glibc from the bundled ELF files. Use libraries from the intended baseline distribution. `--appimage-tool` is optional; without it the tarball and Debian package are still built.

For installation, make the AppImage executable and open it, or install the `.deb` with the system package manager. The tarball contains an executable `GPView` launcher. An AppImage can also be extracted with `--appimage-extract` and launched through `squashfs-root/AppRun` on machines without FUSE.

## Windows EXE

Install NSIS 3.10 or newer on the build host. It can create the native 64-bit installer on Linux without executing Windows code:

```sh
python tools/package_desktop.py --target windows-x86_64 \
  --wheel build/installer-wheels/gpview-0.2.4-py3-none-any.whl \
  --makensis /path/to/makensis --nsis-dir /path/to/nsis
```

NSIS uses anonymous `/tmp` files on Linux even when `TMPDIR` is set. On constrained hosts, `--nsis-proot /path/to/proot` redirects those files into the workspace; ordinary hosts with enough temporary space do not need it. The installer uses zlib compression and disables duplicate-block scanning for the large Python/Qt tree. Compiler temporary-file redirection affects the build tool only.

The builder snapshots its NSIS recipe and prepares a separate Windows release payload. It omits dependency test suites, bytecode caches, pip and unused Qt SDK/QML/SQL assets while retaining runtime libraries, reference data and license files. The generated uninstaller deletes owned files individually and removes empty directories; user-added files are preserved.

Run `GPView-Python-0.2.4-windows-x86_64-setup.exe`, then use the GPView Python shortcut. Installation is per user under Local AppData and does not require administrator privileges. The shortcut starts the private `pythonw.exe`; calculation workers use the adjacent console `python.exe` so their output can be captured by Qt. `GPView.cmd` supports console use with `--analysis-worker` or `--version`.

## macOS DMG

On a Mac, the builder uses `hdiutil` to create and verify the image. Linux can assemble the same bundle from the pinned native Mac interpreter and wheels, then create a real HFS+/UDIF image using `mkfs.hfsplus` and the pinned HFS/DMG tools:

```sh
python tools/build_dmg_tools.py
python tools/package_desktop.py --target macos-arm64 --target macos-x86_64 --jobs 2 \
  --wheel build/installer-wheels/gpview-0.2.4-py3-none-any.whl \
  --mkfs-hfs /path/to/mkfs.hfsplus \
  --hfsplus build/dmg-tools/hfsplus --dmg-tool build/dmg-tools/dmg
```

The Linux tool build needs GCC, GNU patch, zlib headers and its shared library. `--include-dir` supplies extracted headers, and `--archive` reuses a downloaded source archive after checksum verification. The GPL-licensed image utility has a small documented patch that preserves executable permissions and symbolic links in both directions. Its license is retained beside the patch. The image utility is not included in the application runtime.

Drag `GPView Python.app` to Applications. A normal Finder launch chooses Documents, or the home directory, as its writable working directory. This packager does not claim Developer ID signing or notarization.

## Verify the delivered application

Use the private interpreter, outside the source tree, with no source `PYTHONPATH`:

```sh
/path/to/bundle/python/bin/python3 -I /path/to/source/packaging/verify_runtime.py \
  --tests /path/to/source/tests --desktop --output runtime-tests.json
```

On Windows use the bundle's `python\python.exe`. `--desktop` requires a graphical display and runs real Qt/VTK jobs, cancellation, molecule/trajectory rendering, table output and spectra. Without it the scientific and visualization-data checks run headlessly. `--cpp-reference` additionally enables eight offline comparisons with the separately compiled original C++ routines. The driver requires GPView to import from the private interpreter prefix and rejects skipped checks.

On Linux, an independent disk-image check is:

```sh
python tools/verify_dmg.py /path/to/image.dmg --arch arm64 \
  --expected build/standalone/macos-arm64/disk --work build/verify-mac \
  --dmg-tool build/dmg-tools/dmg --hfsplus build/dmg-tools/hfsplus \
  --fsck /path/to/fsck.hfsplus
```

It checks the UDIF trailer, filesystem consistency, a complete extraction round trip including file hashes/modes/symlinks, every Mach-O architecture, non-system absolute dependencies and actual minimum OS versions. A native Mac should additionally mount the DMG, copy the app to a different directory, run its desktop/viewport smoke check, and run the private-interpreter tests. Structural reports explicitly retain `native_runtime_tested: false` until native execution is checked.
