# Installed-package integration checks

Both repositories have the same `.github/workflows/integration.yml`. Pushes and pull requests test the current repository's event commit with the companion's `main`. Manual runs accept `companion-ref` for coordinated branches, tags or commits. Both shared-backend changes must be available in the selected refs. The workflow builds sdists and wheels from those sdists, installs the wheels and runs tests outside the source trees. It does not publish or deploy.

The numerical matrix covers Python 3.10, 3.12 and 3.14 without VTK, Matplotlib or PySCF. A separate Python 3.12 job includes desktop dependencies and visualization tests. The Python 3.12 numerical job checks the generated HTML in Chromium: atoms, isosurfaces, level control, 2D/3D switching, zoom, reset and a mobile viewport. HTTP requests are blocked. Wheels, cubes, pages, screenshots and reports are retained as artifacts for seven days.

If the companion repository is private, configure the Actions secret `GPVIEW_CI_TOKEN` with read access to both repositories. Otherwise the normal workflow token suffices. No write access is needed. Fork pull requests have GitHub's normal secret restrictions. See [checkout's private companion instructions](https://github.com/actions/checkout#checkout-multiple-repos-private).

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
