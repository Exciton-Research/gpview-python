# GPView

GPView computes molecular orbitals, natural orbitals, density grids, bond orders and transition-density properties from Gaussian wavefunctions. It also displays molecular structures, Gaussian cube fields, transition-density matrices, spectra, and GPV-ESMD trajectories from Python. The 3D views use VTK. The charts use Matplotlib. Each view can open interactively or write an image.

The application and analysis implementation are Python, using NumPy/SciPy and the Python Qt/VTK bindings. The original C++ application is not a runtime dependency; it is used separately for offline validation and benchmarking.

![GPView Python 0.2.4 Qt desktop with the Atoms inspector, selected water atoms and a 104.50 degree bond angle](docs/ui/atoms.png)

The Qt desktop combines the VTK molecule view with ordered atom selection and geometry measurements. See the [illustrated desktop guide](docs/DESKTOP.md) for analysis, workspace and cube screenshots. Images show the running Linux application; click an image to view it at full size.

## Download and install

GPView Python **0.2.5** installers include Python, Qt, VTK, NumPy and SciPy. Download the package for your operating system:

| System | Download | Requirement |
| --- | --- | --- |
| Windows x86_64 | [EXE installer](https://github.com/Exciton-Research/gpview-python/raw/refs/heads/main/dist/desktop/GPView-Python-0.2.5-windows-x86_64-setup.exe) | Windows 10 1809 or newer |
| Apple Silicon Mac | [Unsigned DMG](https://github.com/Exciton-Research/gpview-python/raw/refs/heads/main/dist/desktop/GPView-Python-0.2.5-macos-arm64-unsigned.dmg) | macOS 14 or newer |
| Intel Mac | [Unsigned DMG](https://github.com/Exciton-Research/gpview-python/raw/refs/heads/main/dist/desktop/GPView-Python-0.2.5-macos-x86_64-unsigned.dmg) | macOS 14 or newer |
| Linux x86_64 | [AppImage](https://github.com/Exciton-Research/gpview-python/raw/refs/heads/main/dist/desktop/GPView-Python-0.2.5-linux-x86_64.AppImage), [Debian package](https://github.com/Exciton-Research/gpview-python/raw/refs/heads/main/dist/desktop/GPView-Python-0.2.5-linux-x86_64.deb), [portable archive](https://github.com/Exciton-Research/gpview-python/raw/refs/heads/main/dist/desktop/GPView-Python-0.2.5-linux-x86_64.tar.gz) | glibc 2.39+, desktop OpenGL drivers |

Run the Windows installer and open its GPView Python shortcut. On Mac, drag the application from the DMG to Applications. On Linux, make the AppImage executable (`chmod +x GPView-Python-0.2.5-linux-x86_64.AppImage`) and open it, or install the Debian package with your package manager.

These are unsigned development builds. Mac images passed structural checks but have not been run on a native Mac and are not notarized. Windows runtime and installer checks passed under Wine; native Windows execution remains untested. Linux runtime, AppImage and relocated Debian-payload rendering checks passed. See [verification results](packaging/validation/2026-11-29-ui-0.2.5/README.md) and [SHA-256 checksums](dist/desktop/SHA256SUMS).

Installers are stored in [`dist/desktop`](dist/desktop) with Git LFS; the download links above retrieve the binary files. Source clones need Git LFS to materialize them. The [Python wheel and source distribution](dist/source) are also committed for users installing into their own Python environment; desktop dependencies are installed with `python -m pip install '/path/to/gpview-0.2.5-py3-none-any.whl[desktop]'`.

This package is the shared calculation backend for the sibling `gpview-agent` terminal application. Both require Python 3.10 or newer. The agent depends on GPView 0.2.x and uses its conversion, linear algebra, grid, RWF, density-matrix, cube-reading and spectral routines directly. Install both from this directory with `python -m pip install -e . -e ../gpview-agent`. The agent's browser views do not require the optional VTK/Matplotlib dependencies. `gpview` starts the agent, `gpview-analyze` runs this package's calculation CLI, and `gpview-view` opens its desktop views.

## Qt desktop

To build the standalone packages locally, use [the desktop packaging guide](packaging/README.md). Installation into an existing Python environment is also supported:

```sh
python -m pip install ".[desktop]"
gpview-gui
gpview-gui molecule.fchk
python -m gpview gui orbital.cub
```

The desktop uses PySide6 Qt Widgets with an embedded VTK viewport. It opens local H2, water and OH examples, molecular structures and trajectories, wavefunctions, single or paired cubes, and numeric matrices. View controls include atom labels, representations, cube fields, signed isovalues, opacity, wireframe, bounds, orientation axes and frame playback. The Plots menu embeds the existing matrix, DOS, spectrum and optimization plots in Qt.

The updated interface groups controls by the loaded data, keeps calculation progress below the viewport, and retains searchable inputs, results and logs across restarts. The Atoms inspector supports ordered viewport/table selection, distances, angles and signed dihedrals. Camera presets, camera-preserving appearance changes and plot navigation are built in. See the [desktop guide and screenshots](docs/DESKTOP.md).

![GPView Python cube controls and VTK density isosurface with its bounding box and color legend](docs/ui/cube.png)

Water electron-density cube generated locally from the bundled RHF wavefunction. The View sidebar exposes isovalues, opacity and bounds; the completed calculation remains visible below the viewport.

The Analysis tab runs FCHK conversion, NO/NDO/NTO, grid generation, bond orders, transition-density analysis and RWF extraction through the same Python backend as `gpview-analyze`. A grid requested from an FCHK first creates a WFX in a separate Python stage. Calculations run in Python subprocesses so the Qt event loop stays responsive; Cancel stops the active process and pending stages. Existing outputs require confirmation, and selected input files cannot be overwritten. Results appear in the viewport, matrix table, log and output-file list. Unrestricted FCHK inputs are detected when converting for a grid; choose the appropriate alpha, beta, total or spin field for the intended analysis.

Qt/VTK need a graphical desktop and a working OpenGL driver. A local startup/render check is `gpview-gui --smoke-test desktop.png`; it saves the full interface and a separate viewport PNG. Run the interactive integration tests on a display with `GPVIEW_QT_TESTS=1 python -m unittest discover -s tests -p test_desktop.py -v`. These checks exercise real Python jobs, cancellation, trajectories, tables and plots. Headless numerical installations do not need Qt or VTK.

## C++ workflow access in Qt

Version 0.2.5 adds Graphics and Analysis menu entry points for the legacy desktop workflows, cube arithmetic and unit conversion, advanced cube parameters and `.par` exchange, synchronized dynamics charts, ordered image-to-movie encoding, trajectory movies/frame images, XYZ export and FCHK charge export. Long exports run in the same cancellable worker system as calculations. The integrated Qt layout is retained.

See the [menu-by-menu audit and same-input rendering comparison](docs/GUI_PARITY.md) for verified coverage and remaining differences. Menu coverage does not imply that every legacy dialog option or rendered pixel is identical.

## Command-line views

From this directory, use Python 3.10 or newer in a virtual environment.

```sh
python -m pip install ".[visualization]"
gpview-view --help
gpview-view molecule ../fixCOM/tests/rr.xyz --labels -o molecule.png
```

The example uses the XYZ file from the surrounding legacy checkout. For a standalone checkout, supply your own XYZ path. The console command is named `gpview-view` so it can coexist with the separate `gpview-agent` terminal command. `python -m gpview` accepts the same arguments.

For an interactive window, omit `-o`. Use a graphical Python environment with a Matplotlib GUI backend, such as Tk or Qt. On a headless Linux machine, chart exports use Agg. Molecular and cube image exports require a working VTK OpenGL backend, such as EGL or Mesa's OSMesa. With OSMesa installed, set `VTK_DEFAULT_OPENGL_WINDOW=vtkOSOpenGLRenderWindow` to select it explicitly.

## Wavefunction analysis

Install the calculation package with `python -m pip install .`. Its numerical dependencies are NumPy and SciPy. Run `gpview-analyze --help` or `python -m gpview analyze --help`.

```sh
gpview-analyze fchk-to-wfx job.fchk -o job.wfx
gpview-analyze grid job.wfx --job density -o density.cub
gpview-analyze grid job.wfx --job orbital --orbital 5 -o mo5.cub
gpview-analyze grid job.wfx --job gradient-norm -o gradient.cub
gpview-analyze grid job.wfx --job laplacian -o laplacian.cub
gpview-analyze no job.fchk --overlap overlap.txt -o results
gpview-analyze ndo job.fchk --overlap overlap.txt -o results
gpview-analyze nto job.fchk --x-plus-y xpy.txt --x-minus-y xmy.txt -o results
gpview-analyze bond-order job.fchk --overlap overlap.txt --kind mayer -o bonds.txt
gpview-analyze transition job.fchk --matrix tdm.txt --overlap overlap.txt -o charge-transfer.txt
gpview-analyze rwf overlap.dump --record 514 --nbasis 20 -o results
```

| C++ analysis | Python implementation |
| --- | --- |
| `ReadG09fchk.cpp` MO conversion | `fchk-to-wfx` expands contracted Gaussian primitives and writes MO coefficients, occupations and energies. Use `--unrestricted` for separate alpha and beta coefficients. |
| NO and NDO density diagonalization | `no` and `ndo` use the FCHK CI density by default. `--mode rho` reads `pdmAO-N.txt` in the output directory. `--mode unrestricted` reads `pdmaAO-N.txt` and `pdmbAO-N.txt`. Unrestricted NDO also needs `denscf-alpha.txt` and `denscf-beta.txt`. Use `--nstates` for several states. |
| NTO singular-value decomposition | `nto --source cis` reads X+Y and X−Y matrices. `--source tdm --overlap S.txt` reads `ptdmaAO-N.txt` in the output directory. `--source unrestricted` follows the C++ routine, which reads `ptdmaAO-N.txt` for both spin branches and uses the respective alpha/beta MO coefficients. Active-space options are `--nfc`, `--nfv`, `--noa`, `--nva`, `--nob` and `--nvb`. |
| `ReadG09wfx.cpp` real-space evaluation | `grid` evaluates orbital amplitude, density, density-gradient norm, Laplacian, NTO hole/particle/transition fields and NDO attachment/detachment fields. Density and derivative jobs support alpha, beta, total and spin channels. |
| `AnaDensityMatrix.cpp` | `bond-order` computes Mayer, Wiberg or Mulliken matrices. Spin densities are derived from the FCHK total and spin SCF densities, or supplied explicitly with both `--alpha` and `--beta`. `transition` computes overlap-weighted atom charge-transfer numbers or square, RMS and absolute contractions. `--heavy` retains heavy atoms. `--mode sctnm` computes the heavy-atom `sqrt(abs(CTNM))` output. |
| `ReadG09rwf.cpp` text extraction | `rwf` handles packed symmetric matrices, MO coefficients, record 522 energies, record 633 state/transition densities and record 635 response amplitudes. It accepts a single text dump with its length and `right):` payload marker. Record 635 needs active-space dimensions and `--mseek`. |

Matrix readers accept square arrays or packed lower triangles, with Fortran D exponents. Atom partitions follow the C++ contiguous per-atom AO blocks; shell-to-atom mappings must be grouped by atom. Bond-order output is a symmetric atom-by-atom matrix with a zero diagonal. Charge transfer uses `(T @ S) * (S @ T)` before atom contraction, matching the legacy formula.

For callers with AO matrices and atom-block counts instead of an FCHK file, `gpview.density.bond_orders_from_matrices(alpha, overlap, blocks, kind="mayer", beta=None)` and `transition_from_matrix(matrix, blocks, overlap=None, mode="charge-transfer", atomic_numbers=None, heavy=False)` expose the same calculations. Omitted beta means a zero matrix; the FCHK API derives both spin matrices from total and spin SCF density. All three bond-order methods apply the same Gaussian spin-density convention. Transition modes include `charge-transfer`, `sctnm`, `square`, `rms`, `absolute` and `diagonal`; diagonal uses the sum of absolute AO diagonal entries on each atom and RMS off the atom diagonal. Heavy-atom selection requires atomic numbers with the matrix API.

NO eigenvalues descend. NDO eigenvalues ascend. NTO output retains the legacy paired hole/particle order and scaling. Hole and detachment cubes retain the legacy negative sign. Use `--job hole-full`, `particle-full` or `transition-full` on NTO WFX files, and `attachment` or `detachment` on NDO WFX files. The spin variants append `-alpha`, `-beta`, `-total` or `-spin`. The density derivative names are `gradient-norm` for the full density or `gradient-alpha`, `gradient-beta`, `gradient-total`, `gradient-spin`. Spin-resolved calculations use the C++ layout: a full alpha block followed by a full beta block, each with `Number of Occupied Molecular Orbitals` entries. Use `--method CI` to include the fractional-occupation tail of NO densities; the default SCF path uses the electron count.

The grid is in bohr with legacy quality levels 0, 1 and 2 corresponding to steps of 0.9, 0.6 and 0.3. The minimum grid has 40 points per axis. An optional `local.lpar` file in the cube output directory supplies Cartesian coordinates defining a local region.

Grid evaluation uses bounded NumPy batches of 1,024 voxels by default. The same Python angular polynomials, orbital accumulation order, spin conventions, and thresholds are used by both implementations. Use `gpview-analyze grid ... --engine scalar` to run the original scalar Python evaluator for comparison, or `--batch-size N` to control batch memory. Neither engine calls the C++ program.

The numerical reference is the checked-in `gpview-cpp/src`, read alongside the GPView 1.2 Software Manual, especially pages 19–40. SciPy uses the standard LAPACK drivers (`dsyev`, `dgesvd`) selected by Armadillo's `"std"` routines. NO/NDO retain the C++ sequence: diagonalize `R D R`, save `U.T R C.T` as the MO rotation, then multiply that rotation by `C` in the WFX writer, where `R = sqrt(S)`. The Python port preserves C++ scaling, ordering, thresholds and spin-block conventions.

The following behavior is intentional compatibility with the source:

- NTO rows are phase-adjusted by their first largest-magnitude coefficient, then coefficients **less than** `1e-6` are zeroed using the signed comparison in C++.
- Gradient norm is the square root of the sum of squared per-orbital gradients. In the unrestricted gradient routine, the total and spin choices use the alpha block; beta derivatives use the leading occupation block, as in C++.
- The unrestricted AO-TDM NTO routine reads the alpha TDM file for both spin branches. The Python port does the same.
- Bond orders retain the C++ Gaussian alpha-density rescaling check and output threshold of `1e-8`.
- The manual defines positive hole and detachment densities (pages 31 and 38); C++ cube outputs use negative hole/detachment values. Cube output follows C++.

| Manual pages | Calculation / source reference |
| --- | --- |
| 19–20 | RWF records: `ReadG09rwf.cpp`, including 514, 522, 524/526, 528/530, 633 and 635. |
| 21–23 | CTNM, heavy-atom SCTNM, and the two contracted-TDM definitions: `AnaDensityMatrix.cpp`. Python `rms` is the manual's method 1 (square root of the **sum**, with no division); `absolute` is method 2. `square` exposes the sum before its square root. |
| 24–30 | MO and NTO conversion: `fchk2wfx*`, `computentoRCS`, `computeNTObyTDMAO*`, `ntofchk2wfx*` in `ReadG09fchk.cpp`. |
| 31–32 | Single-pair and full NTO hole/particle/transition fields in `ReadG09wfx.cpp`. Stored NTO weights enter squared for hole/particle and linearly for transition density. |
| 33–37 | NO/NDO from Total-CI and Total-Rho-CI: `computeNO`, `computeNDO`, `computerhoNO*`, `computerhoNDO*`. Rho-CI factors of two follow the individual C++ paths. |
| 38 | Attachment/detachment: signed NDO eigenvalues and the C++ `1e-6` windows. |
| 39–40 | Grid steps of 0.9/0.6/0.3 bohr and `local.lpar`; Python looks beside the output cube, matching the C++ `outdir` lookup. |

Numerical comparisons against the compiled, unmodified C++ routines are in `tests/test_cpp_parity.py`. They use nonorthogonal overlap, mixed MO coefficients, distinct spin blocks, negative NTO coefficients and fractional occupations. Comparisons allow NO/NDO eigenvector sign freedom and the precision of C++ text outputs; they do not imply bitwise equivalence across LAPACK versions or degenerate eigenspaces. With the C++ dependencies installed:

```sh
python tests/build_cpp_reference.py /tmp/gpview-reference
GPVIEW_CPP_REFERENCE=/tmp/gpview-reference python -m unittest discover -s tests -p 'test_cpp_parity.py' -v
```

The builder accepts `GPVIEW_CPP_SOURCE`, `CXXFLAGS` and `LDFLAGS` for an alternate source/library location. It links the original source files without replacing their numerical routines.

FCHK-to-WFX conversion supports Cartesian s, p, sp, d and f shells; WFX primitive types 1–20 are supported. Spherical 5d/7f shells and higher angular momenta raise an explicit error. Restricted open-shell conversion requires a separate implementation. The restricted CIS NTO workflow requires at least as many active virtual orbitals as occupied orbitals and no frozen virtuals; the latter would overrun the SVD matrix in the checked-in C++ loop. User-defined LCMO conversion and automatic Gaussian-log parameter extraction are not exposed by this CLI. The C++ comparisons use synthetic fixtures. Independent PySCF references for H2, water and unrestricted OH now verify real-molecule s/p conversions, point densities, normalization, electron counts and Mayer bond orders. Validation against the manual's reference molecules remains pending.

The real-molecule data ships in the core wheel. [Reference-data documentation](tools/README.md) records provenance, regeneration and numerical limits, including the difference between a coarse cube sum and an all-space electron count. The local [installed-package checks](ci/README.md) build and install both packages and run three FCHK → analysis → cube → browser-preview workflows. Verification runs locally; this repository must not contain GitHub Actions workflows or create bot-authored commits.

## Visualization audit

The source inventory follows the File and Graphics callbacks in `gpview-cpp/src/MainGUI.cpp` through their readers and renderers. The table maps the implemented legacy views to their Python entry points.

| C++ implementation | Python command | Coverage |
| --- | --- | --- |
| `GPVDisplayMolecule.cpp`, `DisplayMolecule.cpp`, `GenFunc.cpp` | `molecule`, `xyz` | Cartesian structure display, atom labels, Gaussian Mulliken charges, van der Waals overlay, single/multiple/hidden bonds, and ball-and-stick, liquorice, space-filling and fast presets. XYZ and Gaussian-log frame selection, animation, XYZ export, individual and batch screenshots and movies. |
| `DisplayMolecule::pdb`, `pdb_setting` | `molecule protein.pdb --style ribbon` | All four molecular presets plus protein ribbon, sphere-and-tube and point-and-line styles. Uses the PDB reader's connectivity and residue records. |
| `DisplayMolecule::cube`, `CubeSetting.cpp`, `Display2Cube.cpp`, `GPVPlot2Cube.cpp` | `cube A.cub [B.cub]` | Isosurfaces, wireframe, contour counts and ranges, scalar coloring, opacity, bounding box, bond scales, orientation axes, plane intersections, paired views with shared camera, PNG export and legacy parameter files. The single-cube menu callbacks in `GPVPlot1Cube.cpp` are empty. The implemented single-cube pipeline runs through File/Open in the original. |
| `GPVPlotTransitionDM.cpp`, `ContourPlot.cpp` | `matrix` | Contours and color maps, custom or swapped axis labels, level count, label and tick sizes, color bar, outline, background and batch export. |
| `GPVPlotDosSpect.cpp`, `ChartPlot.cpp`, `ReadG09log.cpp` | `dos`, `spectrum`, `optimization` | Gaussian and Lorentzian broadening, normalization, legends, oscillator strengths, Gaussian excited-state input and SCF energy by optimization step. |
| `GPVNAMDView.cpp`, `ChartPlot.cpp` | `namd`, `chart` | Synchronized geometry, potential energy surfaces and active energy, state populations, selected NACT entry, hopping probability, selected bond length and average populations. Frame selection, playback, time-step control and individual chart export. |
| `GPVImage2AVI.cpp`, `Image2AVI.cpp`, `DisplayMolecule::video_win2avi` | `movie`, `molecule -o trajectory.avi` | Ordered PNG, JPEG, BMP, TIFF and PNM frames, trajectory movies, frame rate and quality. The Python writer selects the codec and container from the output extension (AVI, MP4 or OGV). |

The Python interface exposes the original FLTK settings through command options. VTK windows support trackball rotation, zoom and pan. F12 captures the current view to the next available `gpview-0001.png`-style filename in the working directory. Matplotlib windows use their figure toolbar. The analysis commands below generate cubes, matrices and tables that these viewers can open.

## Structures and animation

```sh
gpview-view molecule job.log --frame 3 --labels --charges
gpview-view optimization job.log -o scf.png
gpview-view xyz job.log -o geometries.xyz
gpview-view molecule trajectory.xyz --bonds multiple --fps 12 -o trajectory.avi
gpview-view molecule trajectory.xyz --frames-dir png-frames
gpview-view molecule path1.xyz path2.xyz --batch-dir movies --batch-format mp4
gpview-view movie png-frames/frame-*.png --fps 12 -o trajectory.avi
```

Supported Cartesian inputs include XYZ, PDB, Gaussian GJF/COM, LOG/OUT, FCHK/FCH and WFX, GAMESS GAMIN/INP, GAMESS-UK GUKIN, MOPAC MOP/MOPCRT/MPC, MP geometry blocks, NWChem NW and Q-Chem QCIN. Internal-coordinate decks require conversion to Cartesian coordinates first. Atomic numbers and element symbols work in XYZ. FCHK and WFX coordinates are converted from bohr to angstrom. Gaussian logs prefer input orientations and fall back to standard orientations. Charge labels appear on frames with an associated Mulliken table.

The frame slider and arrow keys select a frame. Space plays or pauses. Frame and atom indices start at one. A trajectory movie or `--frames-dir` exports the whole sequence. The `--frame` option selects a single still or the initial interactive frame.

## Cube fields

```sh
gpview-view cube hole.cub particle.cub --iso -0.025 0.025 --count 2 --opacity 0.65 --axes
gpview-view cube orbital.cub --field 2 --plane 0 0 0 0 0 1 --save-par orbital.par -o cut.png
gpview-view cube orbital.cub --field 2 --load-par orbital.par --wireframe -o wire.png
```

The field index starts at one and follows storage order, including interleaved orbital-ID cubes. The reader preserves the origin and all three grid vectors. Positive grid counts use bohr and negative counts use angstrom. The plane takes an origin in angstrom and a normal vector in world coordinates. Its lines trace the intersections with the selected isosurfaces. Paired views center each molecule and share the same camera and display settings. Press **B** for bounds, **V** for wireframe and **+** or **−** for opacity. Single and paired legacy `.par` layouts are supported. The paired layout stores integer bond scales and has no cut-plane record.

`gpview.cubeio.read_cube(path, field=1)` provides the same parser without importing VTK. It retains coordinates in the file's units, signed axes, atom records and the selected scalar field; `gpview.cubes.read_cube` adapts that data for rendering in angstrom. `cubeio.convert_units` updates coordinates and axis signs together. Both frontends use `gpview.constants.BOHR_TO_ANGSTROM = 0.529177210903`.

## Matrices and spectra

```sh
gpview-view matrix transition.txt --levels 12 --xlabel Electron --ylabel Hole -o contours.png
gpview-view matrix state1.txt state2.txt --mode map --batch-dir maps
gpview-view dos energies.txt --kind lorentzian --sigma 0.08 -o dos.png
gpview-view spectrum excited.log --sigma 0.15 --normalize -o absorption.png
```

Matrix columns run along x, and rows run upward along y. Both axes start at one. Rectangular inputs retain their dimensions. Use `--flat` for a square matrix stored as one row or column. A DOS file contains energies. A spectrum file contains energy and oscillator strength per row. Gaussian logs supply excitation energies in eV and oscillator strengths directly. Broadening uses the legacy 1,000-point grid and peak-height kernels. Gaussian sigma is the standard deviation and Lorentzian sigma is the half width at half maximum, in input energy units.

Spectral input and broadening are available in `gpview.spectra` without visualization dependencies; the existing `gpview.plots` imports remain available. Both frontends default to sigma 0.01 and reject nonpositive or nonfinite widths.

## Excited-state dynamics

```sh
gpview-view namd path79 --dt 0.5 --coupling 1 --state 1 --pair 1 4
gpview-view namd path79 --frame 12 --dt 0.5 -o frame12.png
gpview-view chart average gpv_popu_avg.txt --dt 0.5 -o population.png
gpview-view chart bond trajectory.xyz --pair 1 4 -o bond.png
```

A run directory supplies `gpv_geom_ang.xyz`. GPView loads the available chart files below. Individual paths can be supplied with `--geometry`, `--pes`, `--population`, `--nact`, `--probability` and `--average`. The standalone `chart` command also accepts each table without a trajectory. The time coordinate is the recorded step multiplied by `--dt` in femtoseconds. Geometry frame one corresponds to step zero.

| File | Fields after the step number |
| --- | --- |
| `gpv_en.txt` | State energies, active energy, kinetic energy, total energy. The plot shows the state energies and the active trace. |
| `gpv_popu.txt` | One population per state. |
| `gpv_nact_plot.txt` | Square state-pair matrix in row-major order. `--coupling` selects its zero-based flattened entry. |
| `gpv_prob.txt` or the archive's `gpv_calprob.txt` | Per-state probabilities, random draw, selected state. `--state` selects a zero-based probability column. |
| `gpv_popu_avg.txt` | Mean population per state, followed by the trajectory count. |

## Python and verification

The [recorded Python/C++ benchmark](benchmarks/2026-11-28/README.md) passes 36 numerical comparisons and eight additional C++ parity tests. It also checks frozen independent PySCF references for H2, water and unrestricted OH. NumPy batches speed up Python density computation by 50–97× over scalar Python; C++ remains faster in the measured end-to-end small-system CLI workloads. The report includes raw samples, accuracy tolerances, compiler/source hashes, figures, reproduction instructions and validation limits. All verification runs locally.

The 3D constructors return a scene. The plotting functions return Matplotlib figures, which can also be used in notebooks or scripts.

```python
from gpview.cubes import CubeSettings, cube_scene
from gpview.plots import spectrum_plot

scene = cube_scene("orbital.cub", settings=CubeSettings(count=2, iso=(-0.03, 0.03)),
                   offscreen=True)
scene.image().save("orbital.png")
spectrum_plot("excited.log", sigma=0.1).savefig("spectrum.pdf")
```

Run the regression suite from this directory after installing the package.

```sh
python -m unittest discover -s tests -v
```

The tests check input conventions, bond orders, skew-grid isosurface coordinates, multi-field ordering, legacy parameter layouts, spectral weights and time-series alignment. Linux render checks used the archived methaniminium trajectory in `GPV_ESMD/test/metha/set3/metha1.tar.gz`, its Gaussian output and synthetic cube/PDB fixtures. Verification covers numerical behavior and successful rendering. Pixel-level agreement with the original Windows/macOS desktop application has not been measured.

The original GPView sources credit Tian Shi and Ping Wang. The visualization audit uses their C++ implementation as the reference.
