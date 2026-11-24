"""Independent PySCF references for real closed- and open-shell molecules."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
import gpview
from gpview.density import bond_orders
from gpview.fchk_wfx import fchk_to_wfx, read_fchk
from gpview.wfx_eval import Wfx, _amplitudes, density_value, grid_geometry


DATA = Path(gpview.__file__).with_name("reference_data")
CASES = ("h2", "water", "oh")


def primitive_overlap(wfx):
    """Analytic all-space integral of unnormalized s/px/py/pz primitives.

    This test oracle uses Gaussian products, not GPView's orbital evaluator,
    normalization code or sampled cube grid.
    """
    coordinates = np.array(wfx.coordinates).reshape(-1, 3)[np.array(wfx.centers) - 1]
    alpha = np.array(wfx.exponents)
    p = alpha[:, None] + alpha
    centers = (alpha[:, None, None] * coordinates[:, None, :] +
               alpha[None, :, None] * coordinates[None, :, :]) / p[..., None]
    distance2 = ((coordinates[:, None, :] - coordinates[None, :, :])**2).sum(axis=2)
    result = np.exp(-alpha[:, None] * alpha / p * distance2)
    powers = np.array([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)])[np.array(wfx.types) - 1]
    for axis in range(3):
        left = centers[..., axis] - coordinates[:, None, axis]
        right = centers[..., axis] - coordinates[None, :, axis]
        li, lj = powers[:, None, axis], powers[None, :, axis]
        moment = np.where(li, left, 1.) * np.where(lj, right, 1.)
        moment += np.where(li * lj, 1 / (2*p), 0.)
        result *= np.sqrt(np.pi / p) * moment
    return result


class ReferenceMoleculeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name)

    def case(self, slug):
        folder = DATA / slug
        ref = json.loads((folder / "reference.json").read_text())
        output = self.output / (slug + ".wfx")
        fchk_to_wfx(folder / "wavefunction.fchk", output, unrestricted=ref["method"] == "UHF")
        return folder, ref, Wfx(output)

    def test_frozen_fixture_hashes_and_independent_provenance(self):
        manifest = json.loads((DATA / "manifest.json").read_text())
        self.assertEqual(manifest["cases"], list(CASES))
        self.assertIn("pyscf", manifest["software"])
        for filename, expected in manifest["files"].items():
            with self.subTest(filename=filename):
                self.assertEqual(hashlib.sha256((DATA / filename).read_bytes()).hexdigest(), expected)

    def test_conversion_preserves_real_orbitals_occupations_and_energy(self):
        for slug in CASES:
            with self.subTest(molecule=slug):
                folder, ref, wfx = self.case(slug)
                parsed = read_fchk(folder / "wavefunction.fchk")
                self.assertTrue(ref["scf_converged"])
                self.assertAlmostEqual(parsed["scalars"]["total energy"], ref["total_energy_hartree"], places=12)
                self.assertEqual(wfx.electrons, ref["electrons"])
                self.assertEqual(wfx.atomic_numbers, ref["atomic_numbers"])
                np.testing.assert_allclose(wfx.occupations, np.asarray(ref["occupations"]).ravel(), atol=1e-8)
                np.testing.assert_allclose(wfx.energies, np.asarray(ref["orbital_energies"]).ravel(), rtol=1e-8, atol=1e-8)
                overlap = np.loadtxt(folder / "overlap.txt")
                for spin in ("alpha", "beta"):
                    if spin + " mo coefficients" in parsed["arrays"]:
                        coeff = np.array(parsed["arrays"][spin + " mo coefficients"]).reshape(ref["nbasis"], -1)
                        np.testing.assert_allclose(coeff @ overlap @ coeff.T, np.eye(ref["nbasis"]), atol=2e-9)

    def test_point_densities_and_orbitals_match_independent_ao_evaluation(self):
        for slug in CASES:
            with self.subTest(molecule=slug):
                _, ref, wfx = self.case(slug)
                geometry = grid_geometry(wfx, 2, self.output)
                samples = [_amplitudes(wfx, geometry, *point) for point in ref["points_bohr"]]
                for channel in ("total", "alpha", "beta", "spin"):
                    if ref["method"] == "RHF":
                        if channel != "total":
                            continue
                        job = "density"
                    else:
                        job = "density-" + channel
                    alpha, beta = np.array(ref["density_alpha"]), np.array(ref["density_beta"])
                    expected = {"total": alpha + beta, "alpha": alpha, "beta": beta, "spin": alpha - beta}[channel]
                    actual = [density_value(wfx, job, values) for values in samples]
                    np.testing.assert_allclose(actual, expected, rtol=ref["tolerances"]["density_rtol"],
                                               atol=ref["tolerances"]["density_atol"])
                c = np.array(wfx.coefficients).reshape(-1, wfx.nprim)[ref["orbital"] - 1]
                actual = [(c @ values["value"])**2 for values in samples]
                np.testing.assert_allclose(actual, ref["orbital_squared"], rtol=2e-6, atol=2e-8)

    def test_all_space_electron_counts_independent_of_cube_resolution(self):
        for slug in CASES:
            with self.subTest(molecule=slug):
                folder, ref, wfx = self.case(slug)
                coeff = np.array(wfx.coefficients).reshape(-1, wfx.nprim)
                norms = np.diag(coeff @ primitive_overlap(wfx) @ coeff.T)
                np.testing.assert_allclose(norms, np.ones_like(norms), atol=1e-6)
                occupations = np.array(wfx.occupations)
                self.assertAlmostEqual(float(norms @ occupations), ref["electrons"], delta=1e-5)
                self.assertAlmostEqual(ref["quadrature_electron_count"], ref["electrons"], delta=1e-5)
                overlap = np.loadtxt(folder / "overlap.txt")
                for spin in ("alpha", "beta"):
                    dm = np.loadtxt(folder / (spin + ".txt"))
                    self.assertAlmostEqual(float(np.trace(dm @ overlap)), ref[spin + "_electrons"], places=9)

    def test_real_molecule_mayer_bond_orders(self):
        for slug in CASES:
            with self.subTest(molecule=slug):
                folder, ref, _ = self.case(slug)
                np.testing.assert_allclose(bond_orders(folder / "wavefunction.fchk", folder / "overlap.txt"),
                                           ref["mayer"], atol=ref["tolerances"]["matrix_atol"])


if __name__ == "__main__":
    unittest.main()
