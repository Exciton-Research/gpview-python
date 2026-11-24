"""Regression cases for the scientific data conventions used by the visualizers."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
import numpy as np
import vtk
from vtk.util.numpy_support import vtk_to_numpy

from gpview.bonds import bond_order
from gpview.cubes import CubeSettings, cube_bonds, draw_cube, read_cube
from gpview.dynamics import Dynamics, bond_series, read_series
from gpview.plots import broaden, matrix_plot, read_matrix, spectral_peaks
from gpview.structures import BOHR, read_frames, write_xyz


class VisualizationTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.addCleanup(plt.close, "all")
        self.dir = Path(directory.name)

    def file(self, name, text):
        path = self.dir / name
        path.write_text(text)
        return path

    def test_cartesian_input_readers(self):
        inputs = {
            "input.gjf": "# test\n\ntitle\n\n0 1\nO 0 1 2\nH 1 1 2\n\n",
            "input.inp": " $DATA\nWater dimer fragment\nC1\nO 8.0 0 1 2\nH 1.0 1 1 2\n $END\n",
            "input.gukin": "geometry angstrom\n0 1 2 8 O\n1 1 2 1 H\nend\n",
            "input.mop": "PM7 XYZ\ntitle\ncomment\nO 0 1 1 1 2 1\nH 1 1 1 1 2 1\n",
            "input.mp": "geometry={\n2\ncartesian coords\nO,0,1,2\nH,1,1,2\n}\n",
            "input.nw": "geometry units angstrom\n O 0 1 2\n H 1 1 2\nend\n",
            "input.qcin": "$molecule\n0 1\n8,0,1,2\n1,1,1,2\n$end\n",
        }
        for name, text in inputs.items():
            with self.subTest(name=name):
                f, = read_frames(self.file(name, text))
                self.assertEqual(f.numbers, (8, 1))
                np.testing.assert_equal(f.xyz, [[0, 1, 2], [1, 1, 2]])

    def test_bohr_and_fortran_exponents(self):
        fchk = "Atomic numbers       I   N=   2\n 8 1\nCurrent cartesian coordinates   R   N= 6\n 0 0 0 1D+00 0 0\nDipole Moment    R   N= 3\n 0 0 0\n"
        wfx = "<Atomic Numbers>8 1</Atomic Numbers>\n<Nuclear Cartesian Coordinates>0 0 0 1D+0 0 0</Nuclear Cartesian Coordinates>"
        for name, text in (("job.fchk", fchk), ("job.wfx", wfx)):
            with self.subTest(name=name):
                f, = read_frames(self.file(name, text))
                self.assertEqual(f.numbers, (8, 1))
                self.assertAlmostEqual(f.xyz[1, 0], BOHR)

    def test_gaussian_frame_preference_charges_and_xyz(self):
        header = " orientation:\n -----\n Center Atomic Atomic Coordinates (Angstroms)\n Number Number Type X Y Z\n -----\n"
        atoms = " 1 8 0 0 0 0\n 2 1 0 1 0 0\n -----\n"
        path = self.file("calc.log", "Input"+header+atoms+"Standard"+header+atoms+
                         " Mulliken charges and spin densities:\n 1 2\n 1 O -.2 0\n 2 H .2 0\n"+
                         "Input"+header+atoms.replace("1 0 0\n", "2 0 0\n"))
        frames = read_frames(path)
        self.assertEqual(len(frames), 2)
        self.assertEqual(frames[0].charges, (-.2, .2))
        self.assertIsNone(frames[1].charges)
        xyz = self.dir / "export.xyz"
        write_xyz(xyz, frames)
        np.testing.assert_equal(bond_series(read_frames(xyz), (1, 2)).values[:, 0], [1, 2])

    def test_multifield_and_affine_contour(self):
        # Voxel field is z-index. Its 0.5 level must be precisely half a z-step
        # above the skew xy face, irrespective of scalar flattening order.
        cube = read_cube(self.file("skew.cub", "title\nfield\n-1 2 3 4\n-2 1 0 0\n-2 .5 1 0\n-2 0 .4 2\n"
                                   "8 0 2 3 4\n2 11\n24\n" + "9 0 9 1  "*4), field=2)
        np.testing.assert_equal(cube.values[0], [[0, 1], [0, 1]])
        renderer = vtk.vtkRenderer()
        actor, _ = draw_cube(renderer, cube, CubeSettings(count=1, iso=(.5, .5)))
        mapper = actor.GetMapper()
        mapper.Update()
        points = vtk_to_numpy(mapper.GetInput().GetPoints().GetData())
        np.testing.assert_allclose(sorted(map(tuple, points)),
                                   [(2, 3.2, 5), (2.5, 4.2, 5), (3, 3.2, 5), (3.5, 4.2, 5)])

    def test_cube_units_and_invalid_orbital_data(self):
        header = "one\ntwo\n-1 1 0 0\n2 1 0 0\n2 0 1 0\n2 0 0 1\n6 0 1 0 0\n2 1 2\n"
        p = self.file("x.cub", header+"0 1 "*8)
        c = read_cube(p)
        self.assertAlmostEqual(c.atoms.xyz[0, 0], BOHR)
        self.assertAlmostEqual(c.axes[1, 1], BOHR)
        for values in ("0 1 "*7+"0", "0 1 "*8+"9"):
            p.write_text(header+values)
            with self.assertRaises(ValueError):
                read_cube(p)
        with self.assertRaises(ValueError):
            read_cube(p, field=3)

    def test_legacy_cube_bond_scale(self):
        p = self.file("atoms.cub", "a\nb\n3 0 0 0\n2 1 0 0\n2 0 1 0\n2 0 0 1\n"
                      "6 0 0 0 0\n1 0 2 0 0\n1 0 2 1 0\n"+"0 "*8)
        cube = read_cube(p)
        settings = CubeSettings()
        self.assertEqual(list(cube_bonds(cube, settings)), [(0, 1, 1), (0, 2, 1)])
        settings.hydrogen_scale = .1
        self.assertEqual(list(cube_bonds(cube, settings)), [])

    def test_bond_multiplicity(self):
        for pair, length, expected in [((7, 6), 1.16, 3), ((6, 8), 1.23, 2),
                                       ((1, 6), 1.09, 1), ((6, 6), 3.2, 0)]:
            self.assertEqual(bond_order(*pair, length), expected)

    def test_cube_settings_roundtrip(self):
        opts = CubeSettings(4, .7, (-1.5, 2), (-2, 3), False, True, None, 13, 18)
        p = self.dir / "options.par"
        for paired in (True, False):
            if not paired:
                opts.plane = (1, 2, 3, 0, 0, 1)
            opts.save(p, paired=paired)
            self.assertEqual(CubeSettings.load(p), opts)

    def test_matrix_axes_and_flattening(self):
        p = self.file("matrix", "0 1 2\n3 4 5\n")
        fig = matrix_plot(p, mode="map", swap_labels=True)
        ax = fig.axes[0]
        self.assertEqual(ax.get_xlabel(), "Hole")
        np.testing.assert_equal(ax.images[0].get_array(), [[0, 1, 2], [3, 4, 5]])
        p.write_text("1 2 3 4")
        np.testing.assert_equal(read_matrix(p, flat=True), [[1, 2], [3, 4]])

    def test_broadening_and_excited_state_weights(self):
        p = self.file("job.log", " Excited State   1: Singlet-A  4.500 eV  275.5 nm  f=0.1250  <S**2>=0\n")
        e, oscillator = spectral_peaks(p, spectrum=True)
        for kernel in ("gaussian", "lorentzian"):
            x, y = broaden(e, oscillator, kind=kernel)
            self.assertEqual(len(x), 1000)
            self.assertAlmostEqual(x[500], 4.5)
            self.assertAlmostEqual(y[500], .125)
            self.assertAlmostEqual(broaden(e, oscillator, kind=kernel, normalize=True)[1].max(), 1)
        _, unit = spectral_peaks(p, spectrum=False)
        self.assertEqual(unit[0], 1.0)

    def test_esmd_columns_offsets_and_live_traces(self):
        self.file("gpv_geom_ang.xyz", "2\n0\nC 0 0 0\nH 1 0 0\n2\n1\nC 0 0 0\nH 2 0 0\n")
        self.file("gpv_en.txt", "step0 -2 -1 -2 9 7\nstep1 -2 -1 -1 9 8\n")
        self.file("gpv_popu.txt", "1 .7 .3\n")
        self.file("gpv_nact_plot.txt", "1 0 .2 -.2 0\n")
        self.file("gpv_prob.txt", "1 .02 .07 .2 1\n")
        avg = self.file("gpv_popu_avg.txt", "1 .7 .3 99\n")
        np.testing.assert_equal(read_series(avg, "average").values, [[.7, .3]])
        self.assertAlmostEqual(read_series(self.dir/"gpv_prob.txt", "probability", 1).values[0, 0], .07)
        view = Dynamics(self.dir, dt=.5, nact=2, state=1)
        self.assertEqual(view.count, 2)
        self.assertEqual(len(view.traces[1][0].get_ydata()), 0)
        view.select(1)
        for marker in view.markers:
            np.testing.assert_equal(marker.get_xdata(), [.5, .5])
        np.testing.assert_equal(view.traces[0][0].get_ydata(), [-2, -1])
        self.assertIn(-.2, [trace.get_ydata()[-1] for trace, _, _ in view.traces])
        with self.assertRaises(ValueError):
            view.select(2)


if __name__ == "__main__":
    unittest.main()
