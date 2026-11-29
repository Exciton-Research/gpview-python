# GPView Python 0.2.4 desktop verification

This version adds contextual/collapsible controls, inline analysis requirements, a calculation dock that leaves the viewport visible, persistent searchable workspace history, camera presets and camera-preserving appearance updates, cube legends, ordered atom picking and geometry measurements, and plot navigation. [The desktop guide](../../../docs/DESKTOP.md) contains screenshots from real water-reference calculations.

| Delivery | Checks completed | Limits |
| --- | --- | --- |
| Linux x86_64 | **55 passed**, zero failures/errors/skips, using the private packaged interpreter; actual AppImage execution; relocated Debian-payload rendering | Software Mesa/Xvfb; glibc 2.39+ and system desktop graphics drivers required |
| Windows x86_64 | **47 passed**, zero failures/errors/skips; silent EXE installation to a path with spaces; installed windowed launcher, geometry measurements, history and wavefunction worker; full uninstall and user-data preservation | Wine 10 on Linux; native Windows execution remains untested |
| Apple Silicon Mac | UDIF/HFS+ consistency; **9,189-file** extraction/hash/mode/symlink round trip; **764 Mach-O** architectures/dependencies checked | Structural verification on Linux; native Mac execution remains untested |
| Intel Mac | UDIF/HFS+ consistency; **9,186-file** extraction/hash/mode/symlink round trip; **764 Mach-O** architectures/dependencies checked | Structural verification on Linux; native Mac execution remains untested |

Both Mac images have a maximum binary deployment minimum of macOS 14.0. They use Python 3.13.18 and Qt 6.8.3. Linux and Windows use Python 3.14.10 and Qt 6.12.0. All use VTK 9.7.2. Installers are unsigned development builds; the Mac applications are not notarized.

The Linux run includes eight offline comparisons with the original compiled C++ routines and five independent PySCF molecular-reference checks. The numerical implementation was not changed for this UI release. All **44** application source/data files in the installer wheel match the final application tree byte for byte. No GPView C++ calculation runtime is included.

The eleven real Qt integration tests cover asynchronous FCHK-to-grid analysis with a responsive event loop, bond-order matrix results, cancellation, camera/frame preservation, inline validation and NTO input context, paired cube coordinates/legends, plots, measurements during trajectory playback, actual Qt mouse-event atom picking, and two-job history navigation after reopening the application. Three additional unit checks cover known signed dihedrals, angles, distances and degenerate geometries.

The Windows EXE test used the installed `pythonw.exe` launcher and verified that its calculation worker was the adjacent installed console `python.exe`. The written water cube's density integral is checked against the independent fixture. The UI's ordered water selection gives a bond angle of 104.50°. Uninstall removed all **5,431** owned payload files, itself, shortcuts and installer registry entries while preserving user-added files at the install root and inside a former package directory.

Wine uses the same private native-UCRT/ICU and unprofiled-display adjustments described in [the previous package report](../2026-11-29/README.md); these test-environment adjustments are not shipped in GPView. The AppImage and relocated Debian launch checks supplied only the Mesa/X11 graphics-driver dependency set externally, without the separate source/build Qt or VTK library paths.

`artifacts.json` records the six installer sizes and SHA-256 values. Machine-readable reports distinguish actual runtime checks from Mac image-structure verification. Source archives and wheels are also supplied in `dist/source`. Building and publishing runs locally without GitHub Actions or bot commits.
