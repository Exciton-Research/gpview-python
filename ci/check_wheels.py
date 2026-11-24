"""Run the three packaged reference workflows using installed core and agent wheels."""
import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import gpview
import gpview_agent


DATA = Path(gpview.__file__).with_name("reference_data")
AGENT_CALL = """
import json, sys
from gpview_agent.loop import registry
name, arguments = json.loads(sys.argv[1])
result = registry.call(name, arguments)
print(json.dumps(result))
if not result.get('ok'):
    sys.exit(1)
"""


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def core(*arguments):
    result = subprocess.run([sys.executable, "-I", "-m", "gpview", "analyze", *map(str, arguments)],
                            capture_output=True, text=True, check=True, timeout=120)
    return json.loads(result.stdout)


def agent(name, **arguments):
    result = subprocess.run([sys.executable, "-I", "-c", AGENT_CALL, json.dumps([name, arguments])],
                            capture_output=True, text=True, check=True, timeout=120)
    return json.loads(result.stdout)


def check_installed_packages():
    prefix = Path(sys.prefix).resolve()
    for module in (gpview, gpview_agent):
        if not Path(module.__file__).resolve().is_relative_to(prefix):
            raise RuntimeError(f"{module.__name__} must be installed in this environment; source/PYTHONPATH imports are forbidden")
    from gpview_agent.loop import registry  # noqa: F401
    if any(name.split(".")[0] in {"vtk", "vtkmodules", "matplotlib", "pyscf"} for name in sys.modules):
        raise RuntimeError("reference workflows must work without visualization or PySCF imports")
    for filename in ("tools/viewer_template.html", "examples/water.xyz", "skills/wfx-grids/SKILL.md"):
        if not (Path(gpview_agent.__file__).parent / filename).is_file():
            raise RuntimeError(f"agent wheel is missing {filename}")


def workflow(slug, output):
    from gpview.cubeio import read_cube
    folder = DATA / slug
    ref = json.loads((folder / "reference.json").read_text())
    destination = output / slug
    canonical, conversational = destination / "core", destination / "agent"
    canonical.mkdir(parents=True)
    conversational.mkdir(parents=True)
    source = str(folder / "wavefunction.fchk")
    unrestricted = ref["method"] == "UHF"
    flags = ["--unrestricted"] if unrestricted else []
    core("fchk-to-wfx", source, *flags, "-o", canonical / "wavefunction.wfx")
    agent("fchk_to_wfx", path=source, output=str(conversational / "wavefunction.wfx"), unrestricted=unrestricted)
    density_job = "density-total" if unrestricted else "density"
    for name, job in (("orbital", "orbital"), ("density", density_job)):
        core("grid", canonical / "wavefunction.wfx", "--job", job, "--quality", 2,
             "--orbital", ref["orbital"], "-o", canonical / (name + ".cub"))
        agent("wfx_to_cube", path=str(conversational / "wavefunction.wfx"), job=job, quality=2,
              orbital=ref["orbital"], output=str(conversational / (name + ".cub")))
    core("bond-order", source, "--overlap", folder / "overlap.txt", "-o", canonical / "mayer.txt")
    bonds = agent("mayer_bond_order", alpha=str(folder / "alpha.txt"), beta=str(folder / "beta.txt"),
                  overlap=str(folder / "overlap.txt"), blocks=ref["blocks"], output=str(conversational / "mayer.txt"))
    matrix = np.loadtxt(canonical / "mayer.txt")
    np.testing.assert_allclose(matrix, ref["mayer"], atol=ref["tolerances"]["matrix_atol"])
    from_pairs = np.zeros_like(matrix)
    for pair in bonds["bonds"]:
        i, j = pair["atom1"] - 1, pair["atom2"] - 1
        from_pairs[i, j] = from_pairs[j, i] = pair["mayer"]
    np.testing.assert_allclose(from_pairs, matrix, atol=ref["tolerances"]["matrix_atol"])
    for name in ("wavefunction.wfx", "orbital.cub", "density.cub"):
        if (canonical / name).read_bytes() != (conversational / name).read_bytes():
            raise AssertionError(f"{slug}: core and agent disagree on {name}")
    density = read_cube(canonical / "density.cub")
    orbital = read_cube(canonical / "orbital.cub")
    if list(density.counts) != ref["grid"]["counts"]:
        raise AssertionError(f"unexpected cube dimensions for {slug}")
    np.testing.assert_allclose(density.origin, ref["grid"]["origin_bohr"], atol=1e-8)
    voxel_volume = abs(np.linalg.det([vector for _, vector in density.axes]))
    density_integral = float(np.sum(density.values) * voxel_volume)
    orbital_integral = float(np.dot(orbital.values, orbital.values) * voxel_volume)
    for actual, expected in ((density_integral, ref["grid"]["density_integral"]),
                             (orbital_integral, ref["grid"]["orbital_squared_integral"])):
        np.testing.assert_allclose(actual, expected, atol=ref["tolerances"]["cube_integral_atol"], rtol=0)
    page = conversational / "orbital.html"
    preview = agent("view_isosurface", path=str(conversational / "orbital.cub"), output=str(page))
    if preview["triangles"] <= 0 or not preview["levels"] or "__DATA__" in page.read_text():
        raise AssertionError(f"{slug}: preview is missing a populated isosurface")
    files = sorted(path for path in destination.rglob("*") if path.is_file())
    return {"molecule": slug, "method": ref["method"], "electrons": ref["electrons"],
            "quadrature_electron_count": ref["quadrature_electron_count"],
            "sampled_cube_integral": density_integral,
            "sampled_cube_note": "Fixed-grid quadrature regression; not a converged all-space electron count.",
            "orbital_squared_integral": orbital_integral, "preview_triangles": preview["triangles"],
            "preview": str(page.relative_to(output)),
            "input_sha256": sha256(folder / "wavefunction.fchk"),
            "outputs": {path.relative_to(output).as_posix(): sha256(path) for path in files},
            "status": "passed"}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True, help="new directory for cubes, browser pages and report.json")
    args = p.parse_args()
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=True)
    check_installed_packages()
    manifest = json.loads((DATA / "manifest.json").read_text())
    for filename, expected in manifest["files"].items():
        if sha256(DATA / filename) != expected:
            raise AssertionError(f"packaged reference hash mismatch: {filename}")
    report = {"schema_version": 1, "versions": {name: importlib.metadata.version(name) for name in ("gpview", "gpview-agent")},
              "python": sys.version, "reference_software": manifest["software"], "cases": []}
    try:
        for slug in manifest["cases"]:
            print(f"Running installed reference workflow: {slug}", flush=True)
            report["cases"].append(workflow(slug, args.output))
    except (AssertionError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        report["status"] = "failed"
        report["error"] = str(exc)
        if isinstance(exc, subprocess.CalledProcessError):
            report["stdout"], report["stderr"] = exc.stdout, exc.stderr
        raise
    else:
        report["status"] = "passed"
    finally:
        (args.output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"Three workflows passed. Results: {args.output / 'report.json'}")


if __name__ == "__main__":
    main()
