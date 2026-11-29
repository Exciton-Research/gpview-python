from pathlib import Path
import tempfile
import unittest
import numpy as np
from gpview.cubeio import Cube, read_cube, write_cube
from gpview.cubeops import transform
from gpview.workbench import analysis_plan


class CubeOperationTests(unittest.TestCase):
    def test_scalar_operations_units_and_rejected_outputs(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            first, second, output = [folder/name for name in ('a.cub','b.cub','result.cub')]
            values = [-2., -1., .5, 1., 2., 3., 4., 5.]
            cube = Cube(['test', 'offset grid'], 1, [1.,2.,3.], [(2,[.2,0,0]),(2,[0,.3,0]),(2,[0,0,.4])],
                        [['1','1','0','0','0']], values)
            write_cube(first, cube); write_cube(second, cube)
            original = first.read_bytes()
            for operation, expected in [('square', np.square(values)), ('scale', np.array(values)*-.5),
                                        ('add', np.array(values)*2), ('subtract', np.zeros(8))]:
                transform(first, output, operation, second, -.5)
                np.testing.assert_allclose(read_cube(output).values, expected)
            transform(first, output, 'bohr-to-angstrom')
            self.assertEqual(read_cube(output).units, 'angstrom')
            converted = folder/'converted.cub'
            transform(output, converted, 'angstrom-to-bohr')
            np.testing.assert_allclose(read_cube(converted).origin, cube.origin, atol=2e-8)
            with self.assertRaises(ValueError):
                transform(first, second, 'add', second)
            write_cube(second, Cube(cube.comments, 1, [2,2,3], cube.axes, cube.atoms, values))
            existing = output.read_bytes()
            with self.assertRaises(ValueError):
                transform(first, output, 'add', second)
            self.assertEqual(output.read_bytes(), existing)
            self.assertEqual(first.read_bytes(), original)
            with self.assertRaises(ValueError):
                analysis_plan('cube', first, output, {'operation':'add'})

    def test_reduced_density_gradient_and_invalid_density(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            gradient, density, output = [folder/name for name in ('g.cub', 'rho.cub', 'rdg.cub')]
            cube = Cube(['test','rdg'], 0, [0,0,0], [(1,[1,0,0]),(1,[0,1,0]),(2,[0,0,1])], [], [1.,2.])
            write_cube(gradient, cube); write_cube(density, cube)
            transform(gradient, output, 'rdg', density)
            np.testing.assert_allclose(read_cube(output).values, [.16162045967399552, .16162045967399552*2/2**(4/3)])
            cube.values[0] = 0; write_cube(density, cube)
            previous = output.read_bytes()
            with self.assertRaises(ValueError):
                transform(gradient, output, 'rdg', density)
            self.assertEqual(output.read_bytes(), previous)
