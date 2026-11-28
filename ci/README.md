# Installed-package integration checks

These scripts run locally. This repository must not contain `.github/workflows/` or create bot-authored commits. Build sdists and wheels, install the wheels, and run checks outside the source trees. Commit completed milestones using the existing Git identity and push directly to `main` only when requested.

The numerical checks need no VTK, Matplotlib or PySCF. Install the optional desktop dependencies for visualization tests. The Chromium checker exercises atoms, isosurfaces, level control, 2D/3D switching, zoom, reset and a mobile viewport, with HTTP requests blocked. Store the generated wheels, cubes, pages, screenshots and reports locally.

Use matching local checkouts or wheels for the Python core and agent.

## Run locally

From the core checkout with `../gpview-agent` alongside it:

```sh
python -m venv /tmp/gpview-reference-env
. /tmp/gpview-reference-env/bin/activate
python -m pip install build
python -m build --outdir /tmp/gpview-reference-wheels .
python -m build --outdir /tmp/gpview-reference-wheels ../gpview-agent
python -m pip install /tmp/gpview-reference-wheels/*.whl
python -m pip check
```

Change outside the checkouts and run these commands with their absolute paths:

```sh
python /path/to/gpview-python/ci/run_unit_tests.py \
  --core-tests /path/to/gpview-python/tests --agent-tests /path/to/gpview-agent/tests
python /path/to/gpview-python/ci/check_wheels.py --output /tmp/gpview-reference-results
```

Use a new output directory for each run. The checker rejects source/PYTHONPATH imports: both packages must be installed into the selected environment. It invokes the installed core CLI and agent tool registry in isolated subprocesses, without model calls. For H2, water and OH it converts FCHK, generates HOMO and density cubes, computes Mayer bond orders, compares both interfaces, and writes an orbital preview and `report.json`. It verifies packaged hashes and independent references; see [data provenance and limits](../tools/README.md).

For browser checks:

```sh
npm install --prefix /tmp/gpview-browser --no-package-lock playwright@1.65.1
/tmp/gpview-browser/node_modules/.bin/playwright install chromium
GPVIEW_PLAYWRIGHT_ROOT=/tmp/gpview-browser \
  node /path/to/gpview-python/ci/check_previews.mjs /tmp/gpview-reference-results
```

`GPVIEW_CHROMIUM_EXECUTABLE` optionally selects an existing Chromium binary. Install `gpview[visualization]` and pass `--visualization` to include the visualization data/plot tests. C++ parity tests run when `GPVIEW_CPP_REFERENCE` points to the separately built executable; otherwise the local runner reports them as skipped.

For the embedded Qt/VTK desktop, install `gpview[desktop]` and run on a graphical display:

```sh
GPVIEW_QT_TESTS=1 python -I -m unittest discover \
  -s /path/to/gpview-python/tests -p test_desktop.py -v
gpview-gui --smoke-test /tmp/gpview-desktop.png
```

These five integration tests run real Python jobs and check FCHK-to-cube orchestration, responsiveness, cancellation, trajectories, failed-input handling, table output and spectra. They require Qt and an OpenGL-capable display; a local Xvfb with software Mesa is sufficient on Linux. Keep the working directory outside the checkout and unset `PYTHONPATH` when checking installed wheels. `GPVIEW_QT_TESTS=1` can also enable these checks in the combined runner on a display. The console smoke check writes both the full desktop and a viewport image. Packaging and rendering should be checked on each target operating system before claiming platform support.

## Recorded local validation, 2026-11-28

Fresh GPView 0.2.2 and gpview-agent 1.3.1 wheels were installed into a separate Python 3.14 environment. Imports and subprocess jobs ran outside both source trees, without source `PYTHONPATH` entries. Dependency checks passed. The combined runner passed 86 numerical, visualization and agent tests, including all eight C++ parity tests; its five display-only tests were skipped there and then all passed separately on a local Xvfb/Mesa display. This gives **91 distinct passing tests**, with no outstanding skipped checks in this run. The desktop used PySide6 6.12.0 and VTK 9.7.2 on Linux.

All three installed reference workflows passed against their manifest-verified fixtures: core and agent WFX/cube outputs were byte-identical for H2, water and OH; bond orders, grid quadratures and generated orbital previews passed their independent checks. The installed `gpview-gui` console entry point opened the embedded VTK water scene and saved full-interface and viewport screenshots. Wheel contents include the Qt modules, reference fixtures and GUI entry point with the `py3-none-any` tag and no application binaries. The source archive includes the benchmark data, figures and local tools, and contains no GitHub workflows. [The numerical and timing report](../benchmarks/2026-11-28/README.md) records the separate 36-workload benchmark and its scientific limits. These checks do not claim macOS packaging or rendering validation.
