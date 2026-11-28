"""Batched Python evaluation against the original scalar evaluator."""
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from gpview import wfx_eval as w


class BatchedGridTests(unittest.TestCase):
    def test_batches_preserve_all_cartesian_derivatives_and_spin_branches(self):
        rng = np.random.default_rng(81)
        wavefunction = SimpleNamespace(
            nprim=20, types=list(range(1, 21)), exponents=np.linspace(.4, 1.3, 20).tolist(),
            coefficients=rng.normal(size=80).tolist(), occupations=[.8, .2, .6, .1],
            energies=[.5, .2, .4, .1], occupied=2,
            alpha_electrons=1, beta_electrons=1, electrons=2,
        )
        geometry = dict(counts=[3, 2, 5], origin=[-.7, .1, -.4], step=.3,
                        x0=[.1]*20, y0=[-.2]*20, z0=[.3]*20,
                        exponent=[-v for v in wavefunction.exponents])
        jobs = ['orbital', 'density', 'gradient-norm', 'laplacian',
                'hole-particle', 'transition', 'hole-full', 'particle-full', 'transition-full']
        jobs += [f'{stem}-{spin}' for stem in ('density', 'gradient', 'laplacian',
                  'hole-full', 'particle-full', 'transition-full')
                 for spin in ('alpha', 'beta', 'total', 'spin')]
        with patch.object(w, 'grid_geometry', return_value=geometry):
            for job in jobs:
                for method in ('SCF', 'CI'):
                    expected = w.evaluate_grid(wavefunction, job, 2, Path('.'),
                                               method=method, engine='scalar')
                    for size in (1, 7, 1024):
                        with self.subTest(job=job, method=method, batch_size=size):
                            actual = w.evaluate_grid(wavefunction, job, 2, Path('.'),
                                                      method=method, batch_size=size)
                            self.assertEqual(len(actual), 30)
                            np.testing.assert_allclose(actual, expected, rtol=2e-13, atol=1e-13)
            wavefunction.energies = [-.4, .3, -.1, .2]
            for stem in ('attachment', 'detachment'):
                for job in [stem, *[f'{stem}-{spin}' for spin in ('alpha', 'beta', 'total', 'spin')]]:
                    expected = w.evaluate_grid(wavefunction, job, 2, Path('.'), engine='scalar')
                    actual = w.evaluate_grid(wavefunction, job, 2, Path('.'), batch_size=7)
                    np.testing.assert_allclose(actual, expected, rtol=2e-13, atol=1e-13)

    def test_invalid_engine_and_batch_size(self):
        for options in ({'engine': 'cpp'}, {'batch_size': 0}, {'batch_size': -1}, {'batch_size': 1.5}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                w.evaluate_grid(None, 'density', 2, Path('.'), **options)
