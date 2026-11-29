# GPView Python 0.2.5 workflow verification

This release connects the 16 active C++ main-menu workflows to the integrated Qt desktop. It adds cube arithmetic, unit conversion and RDG; scalar ranges, bond scales, cut planes and legacy parameter files; ordered image-to-movie and trajectory export; geometry/charge export; synchronized dynamics; and matrix/spectrum controls. [The menu audit and matched-input captures](../../../docs/GUI_PARITY.md) distinguish workflow coverage from remaining dialog and rendering differences.

| Delivery | Executed checks | Limits |
| --- | --- | --- |
| Linux x86_64 | **65 passed**, zero failures/errors/skips in the private packaged interpreter; actual AppImage launch; relocated Debian payload rendering | Software Mesa/Xvfb; glibc 2.39+ and desktop graphics drivers required |
| Windows x86_64 | **57 passed**, zero failures/errors/skips using the EXE-installed private interpreter; silent install to a path with spaces; windowed GUI and console worker; complete uninstall | Wine 10 on Linux; native Windows execution untested |
| Apple Silicon Mac | Filesystem check; **9,196-file** extraction/hash/mode/symlink round trip; **764 Mach-O** architecture/dependency checks | Structural checks on Linux; native Mac execution untested |
| Intel Mac | Filesystem check; **9,193-file** extraction/hash/mode/symlink round trip; **764 Mach-O** architecture/dependency checks | Structural checks on Linux; native Mac execution untested |

Source validation passes 69 tests on Linux. The packaged Linux run includes eight offline comparisons with compiled original C++ routines and independent PySCF reference checks. All **51 application source/data files** in each of the four platform payloads match the release wheel and application source byte for byte. No GPView C++ calculation runtime is bundled with Python.

Real Qt tests exercise menu routing, asynchronous wavefunction calculations, input protection, actual cube output, parameter exchange, ordered movie encoding (including decoded frame order), frame images, export cancellation, synchronized dynamics geometry/chart cursors, matrix map options, atom picking, measurements and persistent job history. The C++ display preset and same-input rendering comparison record appearance differences; they do not assert pixel equality.

The Windows test used the installed `pythonw.exe` GUI and adjacent `python.exe` worker. The 57-test installed suite also exercised real movie/frame exports and cancellation. Wine uses a 90-second worker-test deadline to accommodate cold DLL/graphics startup; the default Linux/source deadline is 30 seconds. Uninstall removed all **5,438 owned files**, itself, shortcuts and installer registration, while preserving user-added files at the install root and inside an application package directory. Native-UCRT/ICU and display adjustments are test-environment settings, not shipped application patches.

Both Mac images have a maximum binary deployment minimum of macOS 14.0. They use Python 3.13.18 and Qt 6.8.3. Linux and Windows use Python 3.14.10 and Qt 6.12.0; all use VTK 9.7.2. Mac images are unsigned and unnotarized development builds. Structural verification does not establish successful Mac execution.

Reports: [Linux runtime](linux-runtime.json), [Windows installed runtime](windows-runtime.json), [Windows installer/uninstaller](windows-installer.json), [installed GUI worker](windows-gui-worker.json), [Apple Silicon](macos-arm64.json), [Intel](macos-x86_64.json), [application integrity](source-integrity.json), [menu coverage](menu-coverage.json), and [installer sizes/hashes](artifacts.json).

![Actual AppImage Qt/VTK window](linux-appimage.png)

![Actual EXE-installed Windows window under Wine](windows-installed.png)

Development, building and publication run locally, without GitHub Actions, pull requests or bot-authored commits. See the [downloads](../../../dist/README.md).
