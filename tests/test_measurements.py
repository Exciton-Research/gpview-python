"""Known Cartesian geometries and degenerate selections for the atom inspector."""
import unittest
from gpview.measurements import measure


class MeasurementTests(unittest.TestCase):
    def test_distance_angle_and_signed_dihedral(self):
        points = [(0,1,0), (0,0,0), (1,0,0), (1,0,1)]
        result = measure(points)
        self.assertAlmostEqual(result['distance'], 1)
        self.assertAlmostEqual(result['angle'], 90)
        self.assertAlmostEqual(result['dihedral'], 90)
        self.assertAlmostEqual(measure([*points[:3], (1,0,-1)])['dihedral'], -90)

    def test_degenerate_geometry_is_reported_without_nan(self):
        self.assertIsNone(measure([(0,0,0), (0,0,0), (1,0,0)])['angle'])
        result = measure([(0,0,0), (1,0,0), (2,0,0), (3,0,0)])
        self.assertEqual(result['angle'], 180)
        self.assertIsNone(result['dihedral'])
        self.assertEqual(measure([(0,0,0)]), {})

    def test_invalid_or_nonfinite_selections_are_rejected(self):
        for points in ([], [(0,0,float('nan'))], [(0,0)], [(0,0,0)]*5):
            with self.subTest(points=points), self.assertRaises(ValueError):
                measure(points)
