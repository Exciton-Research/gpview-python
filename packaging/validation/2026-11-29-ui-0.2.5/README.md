# GPView Python 0.2.5 workflow verification

Source validation on Linux passes 69 tests, including all scientific comparisons, real Qt/VTK integration, ordered movie encoding, cancellation, cube operations and synchronized dynamics. The [GUI audit](../../../docs/GUI_PARITY.md) maps all 16 active C++ main-menu actions and records remaining differences. [Same-input images and metadata](../../../docs/ui/comparison/comparison.json) retain the published C++ 1.2.1 executable hash and input/image hashes.

Installer build and installed-runtime reports are recorded here as the release is verified. Native macOS and Windows execution is not established by Linux packaging or Wine checks. Mac images remain unsigned and unnotarized.
