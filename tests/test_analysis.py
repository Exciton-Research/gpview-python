import math
import tempfile
import unittest
from pathlib import Path

class PortTests(unittest.TestCase):

    def test_rwf_overlap_triangle(self):
            from gpview.rwf import extract_record

            with tempfile.TemporaryDirectory() as tmp:
                dump = Path(tmp) / "overlap.rwfdump"
                dump.write_text("record 514 length 3 right): 1.0D+00 0.2D+00 1.0D+00\n")
                result = extract_record(str(dump), tmp, 514, 2)
                text = Path(result["files"][0]).read_text()
                self.assertIn("1.0e+00", text)
                self.assertTrue(result["files"][0].endswith("overlap.txt"))

    def test_norm_and_fchk_shell_expansion(self):
            from gpview.fchk_wfx import fchk_to_wfx, norm_const_un

            norm = norm_const_un(1.0, 0, 0, 0)
            self.assertAlmostEqual(norm, (2.0 / 3.1415926) ** 0.75, places=12)
            with tempfile.TemporaryDirectory() as tmp:
                fchk = Path(tmp) / "job.fchk"
                _write_fchk(fchk, nbasis=1, contraction=0.5)
                wfx = Path(tmp) / "job.wfx"
                result = fchk_to_wfx(str(fchk), str(wfx))
                self.assertEqual(result["primitives"], 1)
                text = wfx.read_text()
                self.assertIn(f"{0.5 * norm:.8e}", text)
                self.assertIn("H1", text)

    def test_natural_orbitals_reverse_and_ndo_does_not(self):
            from gpview.fchk_wfx import natural_difference_orbitals, natural_orbitals, natural_transition_cis

            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                fchk = root / "job.fchk"
                _write_fchk(fchk, nbasis=2, ci=(4.0, 0.0, 1.0), scf=(0.5, 0.0, 0.0))
                overlap = root / "overlap.txt"
                overlap.write_text("1.0\n0.0 1.0\n")
                natural_orbitals(str(fchk), str(overlap), tmp)
                occupations = _wfx_occupations(root / "state-current-NO-fchk2wfx.wfx")
                self.assertAlmostEqual(occupations[0], 4.0)
                self.assertAlmostEqual(occupations[1], 1.0)
                ndo = root / "ndo.fchk"
                _write_fchk(ndo, nbasis=2, ci=(0.2, 0.0, 0.0), scf=(0.5, 0.0, 0.0))
                natural_difference_orbitals(str(ndo), str(overlap), tmp, keyword="diff")
                difference = _wfx_occupations(root / "diff-NDO-fchk2wfx.wfx")
                self.assertAlmostEqual(difference[0], -0.3)
                self.assertAlmostEqual(difference[1], 0.0)
                (root / "xpy.txt").write_text("0.5\n")
                (root / "xny.txt").write_text("0.5\n")
                natural_transition_cis(str(fchk), str(root / "xpy.txt"), str(root / "xny.txt"), tmp)
                nto = _wfx_occupations(root / "state1-NTO-fchk2wfx.wfx")
                self.assertAlmostEqual(nto[0], 0.5 * math.sqrt(2.0))
                self.assertAlmostEqual(nto[1], 0.5 * math.sqrt(2.0))
                beta = "Beta MO coefficients R N= 4\n1.0 0.0 0.0 1.0\nBeta Orbital Energies R N= 2\n-0.4 -0.2\n"
                fchk.write_text(fchk.read_text() + beta)
                (root / "pdmaAO-1.txt").write_text("4\n0 1\n")
                (root / "pdmbAO-1.txt").write_text("1\n0 3\n")
                natural_orbitals(str(fchk), str(overlap), tmp, mode="unrestricted")
                unrestricted = _wfx_occupations(root / "state1-NO-fchk2wfx.wfx")
                self.assertAlmostEqual(unrestricted[0], 8.0)
                self.assertAlmostEqual(unrestricted[1], 2.0)
                self.assertAlmostEqual(unrestricted[2], 6.0)
                self.assertAlmostEqual(unrestricted[3], 2.0)

def _write_fchk(path: Path, nbasis: int, contraction: float = 1.0, ci=(1.0,), scf=(0.0,)) -> None:
    coordinates = "0.0 0.0 0.0"
    shells = " ".join(["0"] * nbasis)
    ones = " ".join(["1"] * nbasis)
    exponents = " ".join(["1.0"] * nbasis)
    contractions = " ".join([str(contraction)] * nbasis)
    identity = []
    for row in range(nbasis):
        identity.extend("1.0" if row == col else "0.0" for col in range(nbasis))
    lines = [
        "job",
        f"Number of atoms I {1}",
        f"Charge I {0}",
        f"Multiplicity I {1}",
        f"Number of electrons I {2}",
        f"Number of alpha electrons I {1}",
        f"Number of beta electrons I {1}",
        f"Number of basis functions I {nbasis}",
        "Atomic numbers I N= 1",
        "1",
        "Nuclear charges R N= 1",
        "1.0",
        "Current cartesian coordinates R N= 3",
        coordinates,
        f"Shell types I N= {nbasis}",
        shells,
        f"Number of primitives per shell I N= {nbasis}",
        ones,
        f"Shell to atom map I N= {nbasis}",
        ones,
        f"Primitive exponents R N= {nbasis}",
        exponents,
        f"Contraction coefficients R N= {nbasis}",
        contractions,
        f"Alpha Orbital Energies R N= {nbasis}",
        " ".join(["-0.5"] * nbasis),
        f"Alpha MO coefficients R N= {nbasis * nbasis}",
        " ".join(identity),
        f"Total CI Density R N= {len(ci)}",
        " ".join(str(value) for value in ci),
        f"Total SCF Density R N= {len(scf)}",
        " ".join(str(value) for value in scf),
    ]
    path.write_text("\n".join(lines) + "\n")

def _wfx_occupations(path: Path) -> list[float]:
    import re

    match = re.search(
        r"<Molecular Orbital Occupation Numbers>\s*(.*?)\s*</Molecular Orbital Occupation Numbers>",
        path.read_text(),
        re.S,
    )
    return [float(token) for token in match.group(1).split()]

import numpy as np
from gpview import fchk_wfx
from gpview.linalg import eig_sym, svd_std
from gpview.density import bond_orders, transition_matrix
from gpview.wfx_eval import Wfx, _amplitudes, density_value, grid_geometry
from gpview.analysis import main


class NumericalTests(unittest.TestCase):
    def test_degenerate_svd_and_large_eigenproblem(self):
        rng = np.random.default_rng(81)
        q, _ = np.linalg.qr(rng.normal(size=(30, 30)))
        a = q @ np.diag(np.arange(30)) @ q.T
        w, v = eig_sym(a)
        np.testing.assert_allclose(a @ v, np.array(v)*w, atol=1e-12)
        # Independent left/right eigenvectors cannot safely pair degenerate singular spaces.
        a = np.array([[0., 1.], [-1., 0.]])
        u, s, v = svd_std(a)
        np.testing.assert_allclose(np.array(u) @ np.diag(s) @ np.array(v).T, a, atol=1e-12)

    def test_nonorthogonal_natural_orbitals_reconstruct_density(self):
        s = np.array([[1, .3], [.3, 1.]])
        w, v = np.linalg.eigh(s)
        root = (v*np.sqrt(w)) @ v.T
        c = (v/np.sqrt(w)) @ v.T
        p = np.array([[1., .1], [.1, .5]])
        occupations, coefficients = fchk_wfx._transform(p.tolist(), root.tolist(), c.tolist(), True)
        # The saved C++ vectors rotate MOs; the writer multiplies by C again.
        rotations = np.array(coefficients)
        np.testing.assert_allclose(rotations @ rotations.T, np.eye(2), atol=1e-12)
        coefficients = rotations @ c
        np.testing.assert_allclose(coefficients @ s @ coefficients.T, np.eye(2), atol=1e-12)
        np.testing.assert_allclose(coefficients.T @ np.diag(occupations) @ coefficients, p, atol=1e-12)

    def test_cpp_density_occupation_window_and_gradient_accumulation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"job.fchk"
            _write_fchk(p, 2)
            dest = Path(tmp)/"job.wfx"
            fchk_wfx.fchk_to_wfx(str(p), str(dest))
            wf = Wfx(dest)
            wf.occupations = [.4, .6]
            wf.coefficients = [1., 0., 0., 1.]
            amps = {"value": [1., 1.], "dx": [3., -2.], "dy": [0., 0.],
                    "dz": [0., 0.], "dxx": [0., 0.], "dyy": [0., 0.], "dzz": [0., 0.]}
            self.assertAlmostEqual(density_value(wf, "density", amps), .4)
            self.assertAlmostEqual(density_value(wf, "density", amps, method="CI"), 1)
            self.assertAlmostEqual(density_value(wf, "gradient-norm", amps), 2.4)
            self.assertAlmostEqual(density_value(wf, "laplacian", amps), 7.2)
            wf.alpha_electrons = 2
            # ReadG09wfx.cpp sums squared per-orbital gradients before sqrt.
            self.assertAlmostEqual(density_value(wf, "gradient-norm", amps), math.sqrt(2*2.4**2))
            self.assertAlmostEqual(density_value(wf, "laplacian", amps), 12)

    def test_primitive_derivatives_against_finite_differences(self):
        from gpview import angular
        point = np.array([.3, -.2, .4])
        h = 1.e-4
        for shell in range(1, 21):
            def value(x):
                return angular.anglp0(shell, *x) * math.exp(-.7*np.dot(x, x))
            for axis, name in enumerate(("x", "y", "z")):
                delta = np.eye(3)[axis]*h
                first = (value(point+delta)-value(point-delta))/(2*h)
                second = (value(point+delta)-2*value(point)+value(point-delta))/h**2
                gaussian = math.exp(-.7*np.dot(point, point))
                self.assertAlmostEqual(getattr(angular,"anglpd"+name)(shell,*point,-.7)*gaussian, first, places=6)
                self.assertAlmostEqual(getattr(angular,"anglpd"+name+"d"+name)(shell,*point,-.7)*gaussian, second, places=6)

    def test_analysis_cli_and_overlap_weighted_charge_transfer(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fchk = root/"h2.fchk"
            _write_fchk(fchk, 2, scf=(1.,1.,1.))
            text = fchk.read_text().replace("Number of atoms I 1","Number of atoms I 2")
            text = text.replace("Atomic numbers I N= 1\n1","Atomic numbers I N= 2\n1 1")
            text = text.replace("Shell to atom map I N= 2\n1 1","Shell to atom map I N= 2\n1 2")
            fchk.write_text(text)
            overlap = root/"s.txt"
            overlap.write_text("1\n0 1\n")
            result = bond_orders(fchk, overlap)
            self.assertAlmostEqual(result[0,1],1)
            overlap.write_text("1 .2\n.2 1\n")
            tdm = root/"tdm.txt"
            tdm.write_text("0 1\n0 0\n")
            expected = np.array([[0.,.2],[0.,0.]])  # explicitly compute reference products below
            a = np.array([[0.,1.],[0.,0.]])
            s = np.array([[1.,.2],[.2,1.]])
            expected = (a@s)*(s@a)
            np.testing.assert_allclose(transition_matrix(fchk,tdm,overlap),expected)
            main(["transition",str(fchk),"--matrix",str(tdm),"--overlap",str(overlap),"-o",str(root/"ct.txt")])
            np.testing.assert_allclose(np.loadtxt(root/"ct.txt"),expected)

    def test_nto_cpp_signed_cleanup(self):
        rows = fchk_wfx._phase_rows([[.8, -.6], [-.6, -.8]])
        np.testing.assert_allclose(rows, [[.8, 0.], [.6, .8]])
        np.testing.assert_allclose(fchk_wfx._phase_rows([[1., 1.e-7, -1.e-7]]), [[1., 0., 0.]])

    def test_end_to_end_wavefunction_and_density_cube(self):
        from gpview.cubes import read_cube
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root/"he.fchk"
            _write_fchk(source, 1, scf=(2.,))
            main(["fchk-to-wfx", str(source), "-o", str(root/"he.wfx")])
            main(["grid", str(root/"he.wfx"), "--job", "density", "-o", str(root/"he.cub")])
            cube = read_cube(root/"he.cub")
            # Integral over a normalized doubly occupied s primitive.
            integral = cube.values.sum() * .3**3
            self.assertAlmostEqual(integral, 2, places=5)
            self.assertEqual(cube.values.shape, (40, 40, 40))
