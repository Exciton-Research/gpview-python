"""The GUI worker must remain usable after Python is bundled."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
from unittest.mock import patch

from gpview.runtime import analysis_command


class RuntimeTests(unittest.TestCase):
    def test_source_and_frozen_workers(self):
        stage = ['grid', 'input with spaces.wfx', '-o', 'density.cub']
        with patch.object(sys, 'frozen', False, create=True):
            self.assertEqual(analysis_command(stage), [sys.executable, '-m', 'gpview', 'analyze', *stage])
        executable = str(Path.cwd()/'GPView')
        with patch.object(sys, 'frozen', True, create=True), patch.object(sys, 'executable', executable):
            self.assertEqual(analysis_command(stage), [executable, '--analysis-worker', *stage])

    def test_windows_console_worker(self):
        with TemporaryDirectory() as directory:
            executable = Path(directory)/'pythonw.exe'
            with patch.object(sys, 'executable', str(executable)), patch.object(sys, 'frozen', False, create=True):
                self.assertEqual(analysis_command(['no'])[0], str(executable.with_name('python.exe')))
            worker = Path(directory)/'GPView-worker.exe'; worker.touch()
            with patch.object(sys, 'executable', str(Path(directory)/'GPView.exe')), \
                 patch.object(sys, 'frozen', True, create=True), patch.object(sys, 'platform', 'win32'):
                self.assertEqual(analysis_command(['no']), [str(worker), '--analysis-worker', 'no'])
