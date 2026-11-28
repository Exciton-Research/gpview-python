"""Qt-independent checks for the Python desktop's analysis execution plans."""
from pathlib import Path
import tempfile
import unittest

import gpview
from gpview.analysis import parser
from gpview.workbench import analysis_plan

DATA = Path(gpview.__file__).with_name('reference_data')


class WorkbenchTests(unittest.TestCase):
    def test_fchk_grid_uses_two_python_analysis_stages(self):
        with tempfile.TemporaryDirectory(prefix='GPView plan ') as temporary:
            output = Path(temporary)/'density cube.cub'
            for case, unrestricted in (('water', False), ('oh', True)):
                with self.subTest(case=case):
                    plan = analysis_plan('grid', DATA/case/'wavefunction.fchk', output,
                                         {'job': 'density-total' if unrestricted else 'density', 'quality': 0})
                    self.assertEqual(len(plan), 2)
                    first, second = (parser().parse_args(stage) for stage in plan)
                    self.assertEqual(first.command, 'fchk-to-wfx')
                    self.assertEqual(first.unrestricted, unrestricted)
                    self.assertEqual(second.command, 'grid')
                    self.assertEqual(second.path, first.output)
                    self.assertEqual(second.output, str(output))
                    self.assertFalse(output.exists())

    def test_input_and_auxiliary_files_cannot_be_overwritten(self):
        source = DATA/'water/wavefunction.fchk'
        overlap = DATA/'water/overlap.txt'
        for output in (source, overlap):
            with self.subTest(output=output), self.assertRaises(ValueError):
                analysis_plan('bond-order', source, output, {'overlap': overlap})

    def test_missing_inputs_and_required_matrices_are_rejected(self):
        source = DATA/'water/wavefunction.fchk'
        cases = [('grid', '/does-not-exist.fchk', 'out.cub', {}),
                 ('bond-order', source, 'bonds.txt', {}),
                 ('no', source, 'results', {}),
                 ('nto', source, 'results', {'source': 'cis'}),
                 ('transition', source, 'tdm.txt', {}),
                 ('no', source, '', {}),
                 ('grid', source, 'out.txt', {})]
        for command, source, output, options in cases:
            with self.subTest(command=command), self.assertRaises(ValueError):
                analysis_plan(command, source, output, options)
