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
python /path/to/gpview/ci/run_unit_tests.py \
  --core-tests /path/to/gpview/tests --agent-tests /path/to/gpview-agent/tests
python /path/to/gpview/ci/check_wheels.py --output /tmp/gpview-reference-results
```

Use a new output directory for each run. The checker rejects source/PYTHONPATH imports: both packages must be installed into the selected environment. It invokes the installed core CLI and agent tool registry in isolated subprocesses, without model calls. For H2, water and OH it converts FCHK, generates HOMO and density cubes, computes Mayer bond orders, compares both interfaces, and writes an orbital preview and `report.json`. It verifies packaged hashes and independent references; see [data provenance and limits](../tools/README.md).

For browser checks:

```sh
npm install --prefix /tmp/gpview-browser --no-package-lock playwright@1.65.1
/tmp/gpview-browser/node_modules/.bin/playwright install chromium
GPVIEW_PLAYWRIGHT_ROOT=/tmp/gpview-browser \
  node /path/to/gpview/ci/check_previews.mjs /tmp/gpview-reference-results
```

`GPVIEW_CHROMIUM_EXECUTABLE` optionally selects an existing Chromium binary. Install `gpview[visualization]` and pass `--visualization` to include desktop tests. C++ parity tests run when `GPVIEW_CPP_REFERENCE` points to the separately built executable; otherwise CI reports them as skipped.
