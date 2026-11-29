from pathlib import Path
import tempfile
import unittest
import sys
from unittest.mock import patch
from gpview.runtime import task_command
from gpview.tasks import prepare_task


class ExportPlanTests(unittest.TestCase):
    def test_exports_reject_input_overwrite_and_invalid_movie_settings(self):
        with tempfile.TemporaryDirectory() as temporary:
            source=Path(temporary)/'input.xyz';source.write_text('input')
            for request in [{'kind':'xyz','path':str(source),'output':str(source)},
                            {'kind':'images-movie','paths':[str(source)],'output':str(source.with_suffix('.mp4')),'fps':0},
                            {'kind':'images-movie','paths':[],'output':'out.mp4'},
                            {'kind':'trajectory-movie','path':str(source),'output':'out.txt'}]:
                with self.assertRaises(ValueError):
                    prepare_task(request)
            plan=prepare_task({'kind':'xyz','path':str(source),'output':str(source.with_name('copy.xyz'))})
            self.assertEqual(plan['paths'],[str(source.resolve())])
            self.assertFalse(Path(plan['output']).exists())
            self.assertEqual(task_command('request.json'),[sys.executable,'-m','gpview.tasks','request.json'])
            with patch.object(sys,'executable',str(Path(temporary)/'pythonw.exe')):
                self.assertEqual(Path(task_command('request.json')[0]).name,'python.exe')
            with patch.object(sys,'frozen',True,create=True):
                self.assertEqual(task_command('request.json'),[sys.executable,'--task-worker','request.json'])
