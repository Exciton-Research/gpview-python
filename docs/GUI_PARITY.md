# C++ and Python desktop workflow audit

GPView Python **0.2.5** provides Qt entry points for all **16 active main-menu actions** registered in `gpview-cpp/src/gui/MainGUI.cpp`. The disabled, commented-out RDG menu is excluded from that count; Python also exposes RDG through Cube analysis. This is menu/workflow coverage, not a claim that every option in every C++ dialog has been reproduced.

| C++ menu action | Python Qt entry point |
| --- | --- |
| File / Open a File | File / Open |
| File / Save Single Screenshot | File / Save screenshot |
| File / Exit | File / Quit |
| Graphics / Visualize a Single Cube | Graphics / Visualize a single cube |
| Graphics / Visualize a Pair of Cubes | Graphics / Visualize a pair of cubes; independent field indices in View |
| Graphics / Plot DOS and Spectrum | Graphics / Plot DOS and spectrum, also available in Plots |
| Graphics / Matrix Contours and Color Maps | Graphics / Matrix contours and color maps; Plot settings selects contour or map |
| Graphics / View NonAdiabaticESMD | Graphics / View NonAdiabaticESMD; Dynamics sidebar and synchronized charts dock |
| Graphics / Images to Movie | Graphics / Images to movie; explicit frame ordering and background encoding |
| Analysis / Extract G09 rwf dumped files | Analysis / Extract G09 RWF dump |
| Analysis / Density Matrix Analysis / 1TDM Analysis | Analysis / Density matrix analysis / Transition-density analysis |
| Analysis / Density Matrix Analysis / DM Analysis | Analysis / Density matrix analysis / Bond orders |
| Analysis / Interface G09 fchk file | Analysis / Formatted checkpoint; conversion, NO, NDO and NTO |
| Analysis / Interface G09 wfx file | Analysis / Wavefunction grid; grid field, spin and occupation options in the sidebar |
| Analysis / Cube Analysis / Single Cube | Analysis / Cube analysis / Single cube; square, scale and both unit conversions |
| Analysis / Cube Analysis / Two Cubes | Analysis / Cube analysis / Two cubes; sum and difference |

Additional Qt controls include cube scalar ranges, bond scales, cut-plane origin/normal, legacy single/paired `.par` exchange, molecule VDW overlay, frame images and trajectory movies, geometry-to-XYZ export and FCHK Mulliken-charge export. Matrix controls expose labels, color bars, axes, contour count and map mode. Spectrum controls expose broadening kernel/width, normalization and legends. Exports use a separate Python worker with cancellation, overwrite confirmation and Workspace results.

The integrated Qt layout remains different from FLTK: it embeds the VTK viewport, retains Workspace and Atoms inspectors, and shows asynchronous calculation progress. C++ keeps separate control and rendering windows. No C++ calculation or rendering executable is shipped inside Python.

## Same-input rendering comparison

The following captures use the exact same [`water.xyz`](https://github.com/Exciton-Research/gpview-cpp/blob/main/examples/water.xyz) and [`synthetic-orbital.cube`](https://github.com/Exciton-Research/gpview-cpp/blob/main/examples/synthetic-orbital.cube) files. These are synthetic interface examples, not quantum-chemistry reference calculations. Images are 800 × 600 with the C++ light-blue background and front perspective. Cube settings are three contours, isovalues/scalar range −0.05 to +0.05, opacity 0.3, bounds enabled and bond scales 30.

| Input | C++ 1.2.1 release | Python 0.2.5 renderer |
| --- | --- | --- |
| Water XYZ | ![C++ water using the common input](ui/comparison/water-cpp.png) | ![Python water using the common input](ui/comparison/water-python.png) |
| Signed synthetic cube | ![C++ signed cube using common settings](ui/comparison/cube-cpp.png) | ![Python signed cube using common settings](ui/comparison/cube-python.png) |

[The machine-readable capture record](ui/comparison/comparison.json) contains input and image hashes, the C++ executable hash, display parameters and measured image differences. It records differences rather than applying a pixel-parity pass threshold. The C++ build uses VTK 9.1 and Python uses VTK 9.7.2. Lighting, cube atom glyph sizes and orientation markers remain visibly different. C++ uses internal actor scaling; each image fits its renderer's visible bounds, so raw camera distances are not claimed equal. Python avoids the padded molecule bounds when fitting cubes. These images do not establish pixel equality or native Windows/macOS rendering.

To reproduce with both programs installed on a graphical desktop:

```sh
python tools/compare_desktop_views.py --cpp /path/to/gpview \
  --examples /path/to/gpview-cpp/examples --output comparison
```

The **Use C++ cube display defaults** button in View / Advanced cube settings restores the common contour, scalar, opacity, bond-scale and background settings without removing Python's camera and inspector controls.

## Verification and remaining differences

Real Qt tests exercise menu routing, worker cube output, parameter round trips, ordered movie encoding, frame export, cancellation, synchronized dynamics, matrix map settings and the existing wavefunction workflows. Independent PySCF fixtures and offline compiled C++ numerical comparisons remain separate scientific checks.

Complete equivalence of every legacy dialog option is still unverified. The specialized LCMO conversion and FCHK-to-Gaussian-input writer are not exposed by the Qt FCHK submenu; multiple-input batch plot/movie controls are less extensive than the legacy dialogs. Python uses Matplotlib for charts and VTK for the molecular viewport; C++ uses VTK for both. The unsupported restricted-open-shell and spherical/higher-shell calculation limits remain unchanged. Native Mac and Windows runtime checks are distinguished from Linux/Wine and structural package checks in the release report.
