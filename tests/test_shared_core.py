"""Shared data APIs work without the optional visualization packages."""
from pathlib import Path
import tempfile
import unittest

import numpy as np

from gpview.constants import BOHR_TO_ANGSTROM
from gpview.cubeio import convert_units, read_cube, write_cube
from gpview.density import bond_orders_from_matrices, read_matrix, transition_from_matrix


class SharedDataTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def cube(self, body="10 20 30 40", axes=(2, 1, 1)):
        path = self.root / "orbital.cub"
        path.write_text("title\nfield\n-1 1 2 3\n"
                        f"{axes[0]} 1 .2 0\n{axes[1]} 0 1 .1\n{axes[2]} 0 0 1\n"
                        "6 6 2 3 4\n2 7\n9\n" + body + "\n")
        return path

    def test_cube_fields_and_unit_roundtrip(self):
        path = self.cube()
        cube = read_cube(path, field=2)
        self.assertEqual(cube.values, [20., 40.])
        self.assertEqual(read_cube(path).values, [10., 30.])
        converted = convert_units(cube, "angstrom")
        self.assertEqual(converted.units, "angstrom")
        np.testing.assert_allclose(converted.origin, np.array(cube.origin) * BOHR_TO_ANGSTROM)
        self.assertEqual(converted.values, cube.values)
        output = self.root / "angstrom.cub"
        write_cube(output, converted)
        reread = read_cube(output)
        self.assertTrue(all(count < 0 for count, _ in reread.axes))
        np.testing.assert_allclose(reread.origin, converted.origin, atol=1e-8)
        twice = convert_units(reread, "angstrom")
        np.testing.assert_allclose(twice.origin, reread.origin)
        back = convert_units(reread, "bohr")
        np.testing.assert_allclose(back.origin, cube.origin, atol=2e-8)
        self.assertEqual(back.values, cube.values)

    def test_cube_rejects_bad_fields_units_and_nonfinite_unselected_values(self):
        for field in (0, 3, 1.5):
            with self.subTest(field=field), self.assertRaises(ValueError):
                read_cube(self.cube(), field)
        for body in ("1 NaN 2 3", "1 2 3", "1 2 3 4 5"):
            with self.subTest(body=body), self.assertRaises(ValueError):
                read_cube(self.cube(body), field=1)
        with self.assertRaisesRegex(ValueError, "unit signs"):
            read_cube(self.cube(axes=(-2, 1, 1)))

    def test_packed_matrix_inputs_and_validation(self):
        path = self.root / "packed.txt"
        path.write_text("1D0 .2D0 1D0\n")
        np.testing.assert_allclose(read_matrix(path), [[1., .2], [.2, 1.]])
        for text in ("", "1 2 3 4 5", "1 NaN\nNaN 1"):
            path.write_text(text)
            with self.assertRaises(ValueError):
                read_matrix(path)
        for beta in (np.ones((3, 3)), [[1., float("nan")], [0., 1.]]):
            with self.assertRaises(ValueError):
                bond_orders_from_matrices(np.eye(2), np.eye(2), [1, 1], beta=beta)

    def test_diagonal_contraction_and_heavy_atom_selection(self):
        a = np.array([[1., 2., 3.], [-2., -4., 1.], [2., 3., .5]])
        expected = [[5., np.sqrt(10.)], [np.sqrt(13.), .5]]
        np.testing.assert_allclose(transition_from_matrix(a, [2, 1], mode="diagonal"), expected)
        full = transition_from_matrix(a, [2, 1], np.eye(3))
        heavy = transition_from_matrix(a, [2, 1], np.eye(3), mode="sctnm", atomic_numbers=[6, 1])
        np.testing.assert_allclose(heavy, np.sqrt(np.abs(full[:1, :1])))
        with self.assertRaisesRegex(ValueError, "atomic number"):
            transition_from_matrix(a, [2, 1], np.eye(3), mode="sctnm")


if __name__ == "__main__":
    unittest.main()
