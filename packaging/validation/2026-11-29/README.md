# GPView Python 0.2.3 desktop package verification

Historical report: the 0.2.3 downloads remain available in the [archived distribution tree](https://github.com/Exciton-Research/gpview-python/tree/a933a3df22ad716ed6cfaebf421b8eca1612306d/dist). Current installers and verification are linked from the main README.

Builds were assembled locally on Linux, without GitHub Actions. Each package includes a private native CPython interpreter, Qt Widgets/PySide6, VTK and the scientific dependencies. There is no GPView C++ runtime dependency. The application wheel's 40 application source/data files match the current source tree byte for byte.

| Delivery | Checks performed | Limit |
| --- | --- | --- |
| Linux x86_64 | 46 private-runtime checks, including real Qt/VTK jobs and eight C++ reference comparisons; actual AppImage execution; relocated Debian-payload desktop render | Software Mesa/Xvfb on the build host; requires glibc 2.39+ and desktop graphics libraries |
| Windows x86_64 | 38 checks in the final trimmed private runtime; silent EXE install to a path containing spaces; installed `pythonw.exe` desktop render and water-density worker; normal uninstall, registry/shortcut/self-removal and preservation of user-added files | Wine 10 on Linux; native Windows execution remains untested |
| macOS arm64 | Valid UDIF/HFS+ image; filesystem check; 9,185-file extraction/hash/permission/link round trip; 764 Mach-O headers and dependencies | Native Mac launch/render tests remain required |
| macOS x86_64 | Valid UDIF/HFS+ image; filesystem check; 9,182-file extraction/hash/permission/link round trip; 764 Mach-O headers and dependencies | Native Mac launch/render tests remain required |

Both Mac images have an actual maximum binary deployment minimum of macOS 14.0. The Mac builds use Python 3.13.18/Qt 6.8.3; Linux and Windows use Python 3.14.10/Qt 6.12.0. All use VTK 9.7.2. Images and installers are unsigned development builds; the Mac applications are not notarized and can trigger Gatekeeper warnings.

The Windows test prefix contains Microsoft's native UCRT and ICU implementations to cover missing Wine APIs, and uses an unprofiled virtual display to avoid Wine's unimplemented ICC-profile API. Those test-environment adjustments are not shipped inside GPView. The Windows desktop image is a direct X11 screen capture because Wine's Qt screen-grab path omits the embedded OpenGL surface; the VTK framebuffer and actual visible window were checked separately.

An additional AppImage launch removed the general Qt/VTK build-library paths. It supplied only a 31-library Mesa/X11 graphics-driver dependency set and rendered successfully. The host normally has NVIDIA graphics libraries and cannot provide software OpenGL to Xvfb without that Mesa stack. This check confirms the package does not require the separate source/build Qt or VTK installations; operating-system graphics drivers remain a prerequisite.

The installed Windows grid job produced an electron-density integral of 10.000763374043848 from the written cube, compared with the independent fixture's 10.00076198304426 (absolute difference about 1.39e-6; tolerance 5e-5 includes cube text rounding). The real worker was the installed console `python.exe`, started by the windowed `pythonw.exe`. The normal uninstaller removed itself and the application while preserving test files at the installation root and inside a former package directory. Registry removal was checked through Python's Windows `winreg` API; Wine's `reg.exe` exit status was inconclusive.

The Linux runtime report includes five independent PySCF reference checks. More detailed numerical differences, benchmarks and limitations are recorded in [the numerical benchmark report](../../../benchmarks/2026-11-28/README.md). Timing comparisons were not rerun on a native Mac or native Windows host.

The published installers are committed in `dist/desktop/` using Git LFS, with direct download links in the repository README. `SHA256SUMS` identifies the binary files retrieved from LFS. Machine-readable reports in this directory distinguish executed runtime checks from image-structure checks.
