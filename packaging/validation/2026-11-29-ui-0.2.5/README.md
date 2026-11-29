# GPView Python 0.2.5 workflow verification

Source validation on Linux passes 69 tests, including all scientific comparisons, real Qt/VTK integration, ordered movie encoding, cancellation, cube operations and synchronized dynamics. The [GUI audit](../../../docs/GUI_PARITY.md) maps all 16 active C++ main-menu actions and records remaining differences. [Same-input images and metadata](../../../docs/ui/comparison/comparison.json) retain the published C++ 1.2.1 executable hash and input/image hashes.

The Linux private runtime passes **65 tests**, with zero failures/errors/skips, including offline C++ numerical comparisons. The actual AppImage and a relocated Debian payload both launch and render with external graphics-driver libraries only. Linux retains the glibc 2.39 minimum. [The runtime report](linux-runtime.json), [source integrity](source-integrity.json), [menu mapping](menu-coverage.json) and [AppImage capture](linux-appimage.png) are recorded here.

Windows EXE and Mac DMG builds and verification are in progress; their reports will be added when completed. Native macOS and Windows execution is not established by Linux packaging or Wine checks. Mac images remain unsigned and unnotarized.
