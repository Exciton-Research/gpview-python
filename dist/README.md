# Install GPView Python 0.2.4

Use the [platform downloads in the main README](../README.md#download-and-install). The desktop installers include their Python, Qt, VTK and scientific runtimes.

- [`desktop/`](desktop): Windows EXE, separate Apple Silicon and Intel DMGs, Linux AppImage, Debian package and portable archive, plus build manifests and [checksums](desktop/SHA256SUMS).
- [`source/`](source): Python wheel and source distribution for an existing Python environment. Install the wheel with desktop dependencies using `python -m pip install '/absolute/path/to/gpview-0.2.4-py3-none-any.whl[desktop]'`.

Large desktop binaries use Git LFS. The main README's GitHub download links retrieve complete installers; a source checkout without Git LFS contains small pointer files. If using a clone, install Git LFS and run `git lfs pull` in this repository before opening the installers.

Verify a downloaded desktop file against `desktop/SHA256SUMS`. On Linux/macOS use `sha256sum FILE` or `shasum -a 256 FILE`; on Windows use PowerShell `Get-FileHash FILE -Algorithm SHA256`.

These are unsigned development builds. Mac DMGs were structurally checked on Linux and still require native Mac execution checks; they are not notarized. Windows checks used Wine. Linux requires glibc 2.39 or newer and desktop OpenGL drivers. Full [verification results and limits](../packaging/validation/2026-11-29-ui-0.2.4/README.md) are recorded with the source.
