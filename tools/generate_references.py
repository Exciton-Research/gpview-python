"""Regenerate real-molecule fixtures with PySCF, independently of GPView.

Run with the versions in tools/reference-requirements.txt. No GPView module is
imported here. FCHK export is deliberately limited to Cartesian s/p shells.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pyscf
from pyscf import gto, lib, scf


MOLECULES = {
    "h2": {"name": "Hydrogen", "atom": "H 0 0 -0.37; H 0 0 0.37", "spin": 0},
    "water": {"name": "Water", "atom": "O 0 0 0; H 0 -0.75716 0.58626; H 0 0.75716 0.58626", "spin": 0},
    "oh": {"name": "Hydroxyl radical", "atom": "O 0 0 0; H 0 0 0.97", "spin": 1},
}


def write_fchk(path, mol, mf, unrestricted):
    """Export PySCF coefficients in Gaussian s/px/py/pz AO and MO-major order."""
    lines = ["PySCF reference: " + path.parent.name, "SP " + ("UHF" if unrestricted else "RHF") + " STO-3G"]

    def scalar(label, kind, value):
        text = str(int(value)) if kind == "I" else f"{value:.16e}"
        lines.append(f"{label:<43}{kind}   {text}")

    def array(label, kind, values):
        values = np.asarray(values).ravel()
        lines.append(f"{label:<43}{kind}   N= {len(values):12d}")
        for start in range(0, len(values), 5):
            lines.append(" ".join(str(int(v)) if kind == "I" else f"{v:.16e}" for v in values[start:start+5]))

    for label, value in {
        "Number of atoms": mol.natm, "Charge": mol.charge, "Multiplicity": mol.spin + 1,
        "Number of electrons": mol.nelectron, "Number of alpha electrons": mol.nelec[0],
        "Number of beta electrons": mol.nelec[1], "Number of basis functions": mol.nao,
    }.items():
        scalar(label, "I", value)
    scalar("Total Energy", "R", mf.e_tot)
    array("Atomic numbers", "I", mol.atom_charges())
    array("Nuclear charges", "R", mol.atom_charges())
    array("Current cartesian coordinates", "R", mol.atom_coords())
    angular, counts, centers, exponents, contractions = [], [], [], [], []
    for shell in range(mol.nbas):
        l = mol.bas_angular(shell)
        if l not in (0, 1):
            raise ValueError("reference exporter supports only s and p shells")
        for column in mol.bas_ctr_coeff(shell).T:
            angular.append(l)
            counts.append(mol.bas_nprim(shell))
            centers.append(mol.bas_atom(shell) + 1)
            exponents.extend(mol.bas_exp(shell))
            contractions.extend(column)
    for label, kind, values in (
        ("Shell types", "I", angular), ("Number of primitives per shell", "I", counts),
        ("Shell to atom map", "I", centers), ("Primitive exponents", "R", exponents),
        ("Contraction coefficients", "R", contractions),
    ):
        array(label, kind, values)
    coeff = mf.mo_coeff if unrestricted else [mf.mo_coeff]
    energies = mf.mo_energy if unrestricted else [mf.mo_energy]
    for spin, c, e in zip(("Alpha", "Beta"), coeff, energies):
        array(spin + " MO coefficients", "R", c.T)
        array(spin + " Orbital Energies", "R", e)
    dm = mf.make_rdm1()
    total = dm.sum(axis=0) if unrestricted else dm
    array("Total SCF Density", "R", total[np.tril_indices(mol.nao)])
    if unrestricted:
        array("Spin SCF Density", "R", (dm[0] - dm[1])[np.tril_indices(mol.nao)])
    path.write_text("\n".join(lines) + "\n")


def reference(slug, spec, root):
    mol = gto.M(atom=spec["atom"], unit="Angstrom", basis="sto-3g", cart=True,
                charge=0, spin=spec["spin"], symmetry=False, verbose=0)
    unrestricted = bool(spec["spin"])
    mf = (scf.UHF(mol) if unrestricted else scf.RHF(mol)).run(conv_tol=1.e-12, max_cycle=200)
    if not mf.converged:
        raise RuntimeError(f"SCF did not converge: {slug}")
    folder = root / slug
    folder.mkdir(parents=True, exist_ok=True)
    write_fchk(folder / "wavefunction.fchk", mol, mf, unrestricted)
    overlap = mf.get_ovlp()
    dm = mf.make_rdm1()
    pa, pb = dm if unrestricted else (dm / 2, dm / 2)
    for name, values in (("overlap", overlap), ("alpha", pa), ("beta", pb)):
        np.savetxt(folder / (name + ".txt"), values, fmt="%.16e")
    coords = mol.atom_coords()
    points = np.array([[.17, -.23, .31], [.8, .4, -.6], [-.7, .3, .9], [1.3, -1.1, .2]])
    ao = mol.eval_gto("GTOval_cart", points)
    density = lambda a, p: np.einsum("pi,ij,pj->p", a, p, a)
    alpha_coeff = mf.mo_coeff[0] if unrestricted else mf.mo_coeff
    homo = mol.nelec[0] - 1
    # Explicit fixed grid: the GPView quality-2 box for these small molecules.
    origin = coords.mean(axis=0) - 6.0
    grid = origin + np.indices((40, 40, 40)).reshape(3, -1).T * .3
    grid_ao = mol.eval_gto("GTOval_cart", grid)
    # A second, independent quadrature avoids treating a coarse cube sum as an
    # accurate all-space integral, particularly near oxygen's core orbitals.
    from pyscf.dft.gen_grid import Grids
    quadrature = Grids(mol)
    quadrature.level = 5
    quadrature.build()
    quadrature_ao = mol.eval_gto("GTOval_cart", quadrature.coords)
    slices = mol.aoslice_by_atom()[:, 2:]
    a, b = pa @ overlap, pb @ overlap
    ao_bonds = 2 * (a * a.T + b * b.T)
    bonds = [[float(ao_bonds[i:j, k:l].sum()) if atom != other else 0.
              for other, (k, l) in enumerate(slices)] for atom, (i, j) in enumerate(slices)]
    expected = {
        "schema_version": 1, "name": spec["name"], "basis": "STO-3G", "method": "UHF" if unrestricted else "RHF",
        "geometry_angstrom": spec["atom"], "scf_converged": bool(mf.converged),
        "total_energy_hartree": float(mf.e_tot), "electrons": mol.nelectron,
        "alpha_electrons": mol.nelec[0], "beta_electrons": mol.nelec[1],
        "atomic_numbers": mol.atom_charges().tolist(), "nbasis": mol.nao,
        "blocks": (slices[:, 1] - slices[:, 0]).tolist(), "orbital": homo + 1,
        "occupations": np.asarray(mf.mo_occ).tolist(), "orbital_energies": np.asarray(mf.mo_energy).tolist(),
        "points_bohr": points.tolist(),
        "density_alpha": density(ao, pa).tolist(), "density_beta": density(ao, pb).tolist(),
        "orbital_squared": (ao @ alpha_coeff[:, homo]) ** 2,
        "mayer": bonds,
        "quadrature_electron_count": float(density(quadrature_ao, pa + pb) @ quadrature.weights),
        "grid": {"counts": [40, 40, 40], "origin_bohr": origin.tolist(), "step_bohr": .3,
                 "density_integral": float(density(grid_ao, pa + pb).sum() * .3**3),
                 "orbital_squared_integral": float(((grid_ao @ alpha_coeff[:, homo]) ** 2).sum() * .3**3)},
        "tolerances": {"density_rtol": 2.e-6, "density_atol": 2.e-8,
                       "matrix_atol": 2.e-8, "cube_integral_atol": 5.e-5,
                       "quadrature_electron_atol": 1.e-5},
    }
    expected["orbital_squared"] = expected["orbital_squared"].tolist()
    (folder / "reference.json").write_text(json.dumps(expected, indent=2) + "\n")
    print(f"{slug}: {expected['method']} E={mf.e_tot:.12f}; quadrature N={expected['quadrature_electron_count']:.8f}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[1] / "gpview" / "reference_data")
    args = p.parse_args()
    lib.num_threads(1)
    for slug, spec in MOLECULES.items():
        reference(slug, spec, args.output)
    files = sorted(path for path in args.output.glob("*/*") if path.is_file())
    manifest = {"schema_version": 1, "generator": "tools/generate_references.py",
                "generator_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "software": {"pyscf": pyscf.__version__, "numpy": np.__version__},
                "cases": list(MOLECULES),
                "files": {path.relative_to(args.output).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in files}}
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
