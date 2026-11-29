"""Real Qt/VTK integration checks; run with GPVIEW_QT_TESTS=1 on a display."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
import gpview

DATA = Path(gpview.__file__).with_name('reference_data')


@unittest.skipUnless(os.environ.get('GPVIEW_QT_TESTS') == '1', 'Requires Qt/VTK and GPVIEW_QT_TESTS=1 on a display')
class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        from PySide6.QtTest import QTest
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        cls.QTest = QTest

    def setUp(self):
        from gpview.qt_window import MainWindow
        from PySide6.QtCore import QSettings
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name)
        self.settings = QSettings(str(self.directory/'settings.ini'), QSettings.Format.IniFormat)
        self.window = MainWindow(settings=self.settings)
        self.window.show_error = lambda text: self.fail(text)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        self.temporary.cleanup()

    def wait_analysis(self):
        import time
        deadline = time.monotonic()+float(os.environ.get('GPVIEW_QT_JOB_TIMEOUT', '30'))
        while self.window.running and time.monotonic() < deadline:
            self.QTest.qWait(10)
        self.assertFalse(self.window.running, self.window.log.toPlainText())
        return self.window.last_analysis_ok

    def test_embedded_molecule_trajectory_and_failure_preserve_view(self):
        source = self.directory/'trajectory.xyz'
        source.write_text('2\n\nH 0 0 0\nH 1 0 0\n2\n\nH 0 0 0\nH 2 0 0\n')
        self.window.load_path(source)
        self.assertIs(self.window.scene.window, self.window.vtk_widget.GetRenderWindow())
        self.assertEqual(self.window.scene.count, 2)
        self.window.frame.setValue(2)
        self.assertEqual(self.window.scene.index, 1)
        image = np.asarray(self.window.scene.image())
        self.assertGreater(float(np.std(image)), 5)
        previous = self.window.scene
        broken = self.directory/'broken.xyz'; broken.write_text('2\ncomment\nH 0 0 0\n')
        with self.assertRaises(ValueError):
            self.window.load_path(broken)
        self.assertIs(self.window.scene, previous)

    def test_fchk_grid_pipeline_is_async_and_preserves_analysis_source(self):
        from PySide6.QtCore import QTimer
        from gpview.cubeio import read_cube
        source = DATA/'water/wavefunction.fchk'
        self.window.load_path(source)
        output = self.directory/'density.cub'
        self.window.output.setText(str(output))
        ticks = []
        heartbeat = QTimer(self.window); heartbeat.setInterval(5)
        heartbeat.timeout.connect(lambda: ticks.append(1)); heartbeat.start()
        self.window.run_analysis()
        self.assertTrue(self.window.running)
        self.assertIs(self.window.views.currentWidget(), self.window.vtk_widget)
        self.assertTrue(self.window.job_dock.isVisible())
        self.assertTrue(self.wait_analysis(), self.window.log.toPlainText())
        heartbeat.stop()
        self.assertGreater(len(ticks), 2)
        self.assertEqual(self.window.process.program(), sys.executable)
        self.assertEqual(self.window.process.arguments()[:3], ['-m','gpview','analyze'])
        self.assertEqual(self.window.source.text(), str(source))
        cube = read_cube(output)
        ref = json.loads((DATA/'water/reference.json').read_text())
        self.assertEqual(cube.counts, (40,40,40))
        sampled_integral = sum(cube.values) * .3**3
        self.assertAlmostEqual(sampled_integral, ref['grid']['density_integral'], delta=5e-5)
        self.assertTrue(output.with_name('density.source.wfx').exists())

    def test_bond_order_uses_python_and_populates_matrix_view(self):
        self.window.analysis.setCurrentIndex(self.window.analysis.findData('bond-order'))
        self.window.source.setText(str(DATA/'water/wavefunction.fchk'))
        self.window.fields['overlap'].setText(str(DATA/'water/overlap.txt'))
        self.window.output.setText(str(self.directory/'mayer.txt'))
        self.window.run_analysis()
        self.assertTrue(self.wait_analysis(), self.window.log.toPlainText())
        expected = json.loads((DATA/'water/reference.json').read_text())['mayer']
        np.testing.assert_allclose(self.window.table.model().values, expected, atol=2e-8)
        self.assertEqual(self.window.views.currentWidget(), self.window.table)

    def test_cancel_stops_the_python_pipeline(self):
        self.window.source.setText(str(DATA/'water/wavefunction.fchk'))
        self.window.output.setText(str(self.directory/'cancelled.cub'))
        self.window.run_analysis()
        self.QTest.qWait(20)
        self.window.cancel_analysis()
        self.assertFalse(self.wait_analysis())
        self.assertTrue(self.window.cancelled)
        self.assertFalse(self.window.queue)
        self.assertTrue(self.window.run_button.isEnabled())

    def test_cube_arithmetic_runs_in_worker_and_preserves_inputs(self):
        from gpview.cubeio import Cube, read_cube, write_cube
        source = self.directory/'source.cub'
        cube = Cube(['test','signed'], 1, [0,0,0], [(2,[1,0,0]),(2,[0,1,0]),(2,[0,0,1])],
                    [['1','1','0','0','0']], [-1.,1.,2.,3.,4.,5.,6.,7.])
        write_cube(source, cube)
        self.window.analysis.setCurrentIndex(self.window.analysis.findData('cube'))
        self.window.source.setText(str(source))
        self.window.output.setText(str(self.directory/'square.cub'))
        self.window.run_analysis()
        self.assertTrue(self.wait_analysis(), self.window.log.toPlainText())
        np.testing.assert_allclose(read_cube(self.directory/'square.cub').values, np.square(cube.values))
        self.assertEqual(read_cube(source).values, cube.values)
        self.window.fields['operation'].setCurrentIndex(self.window.fields['operation'].findData('add'))
        self.assertFalse(self.window._validate_analysis())

    def test_advanced_cube_settings_roundtrip_and_real_render(self):
        from gpview.cubes import CubeSettings
        parameters = self.directory/'view.par'
        expected = CubeSettings(count=3, opacity=.45, iso=(-.04,.06), scalar=(-.1,.2),
                                plane=(0,0,0,0,0,1), bond_scale=22, hydrogen_scale=23)
        expected.save(parameters)
        controls = self.window.cube_advanced
        controls.load(parameters)
        self.assertEqual(controls.values(), expected)
        self.window.other_cube.setText('comparison.cub')
        with self.assertRaises(ValueError):
            controls.save(self.directory/'paired.par')
        self.window.other_cube.clear()
        controls.save(self.directory/'saved.par')
        self.assertEqual(CubeSettings.load(self.directory/'saved.par'), expected)
        controls.cpp_defaults()
        self.assertEqual(controls.values(),CubeSettings())
        self.assertEqual(self.window.background_rgb(),(.9,.95,1))

    def test_context_controls_and_apply_preserve_camera_and_frame(self):
        source = self.directory/'trajectory.xyz'
        source.write_text('2\nfirst\nH 0 0 0\nH 1 0 0\n2\nsecond\nH 0 0 0\nH 2 0 0\n')
        self.window.load_path(source)
        self.assertFalse(self.window.cube_section.isVisible())
        self.assertTrue(self.window.trajectory_section.isVisible())
        self.window.frame.setValue(2)
        camera = self.window.scene.renderers[0].GetActiveCamera()
        camera.Azimuth(35)
        camera.Elevation(15)
        camera.Zoom(1.2)
        before = (camera.GetPosition(), camera.GetFocalPoint(), camera.GetViewUp(), camera.GetParallelScale())
        self.window.apply_view_settings()
        after = self.window.scene.renderers[0].GetActiveCamera()
        self.assertEqual(before, (after.GetPosition(), after.GetFocalPoint(), after.GetViewUp(), after.GetParallelScale()))
        self.assertEqual(self.window.scene.index, 1)
        self.assertEqual(self.window.frame.value(), 2)

    def test_inline_validation_and_camera_presets(self):
        self.window._validate_analysis()
        self.assertFalse(self.window.run_button.isEnabled())
        self.assertIn('input', self.window.analysis_feedback.text().lower())
        self.window.load_path(DATA/'water/wavefunction.fchk')
        self.window._validate_analysis()
        self.assertTrue(self.window.run_button.isEnabled())
        self.window.analysis.setCurrentIndex(self.window.analysis.findData('bond-order'))
        self.assertFalse(self.window.run_button.isEnabled())
        self.assertIn('overlap', self.window.analysis_feedback.text())
        self.window.fields['overlap'].setText(str(DATA/'water/overlap.txt'))
        self.window._validate_analysis()
        self.assertTrue(self.window.run_button.isEnabled())
        self.window.camera_preset((0,0,1), (0,1,0))
        camera = self.window.scene.renderers[0].GetActiveCamera()
        np.testing.assert_allclose(camera.GetDirectionOfProjection(), (0,0,-1), atol=1e-12)
        self.window.parallel.setChecked(True)
        self.assertTrue(camera.GetParallelProjection())
        self.window.analysis.setCurrentIndex(self.window.analysis.findData('nto'))
        self.window.fields['overlap'].setText('/missing/unused-overlap.txt')
        self.window.fields['source'].setCurrentIndex(self.window.fields['source'].findData('energies'))
        self.assertTrue(self.window._validate_analysis())
        self.assertNotIn('overlap', self.window._analysis_options())
        self.assertFalse(self.window.advanced.isVisible())

    def test_workspace_keeps_jobs_outputs_and_history_after_reopen(self):
        from gpview.qt_window import MainWindow
        self.window.load_path(DATA/'water/wavefunction.fchk')
        self.window.analysis.setCurrentIndex(self.window.analysis.findData('bond-order'))
        self.window.fields['overlap'].setText(str(DATA/'water/overlap.txt'))
        for name in ('first.txt', 'second.txt'):
            self.window.output.setText(str(self.directory/name))
            self.window.run_analysis()
            self.assertTrue(self.wait_analysis(), self.window.log.toPlainText())
        jobs = self.window.workspace.jobs
        self.assertEqual(len(jobs), 2)
        self.assertTrue(all(j['status'] == 'Completed' for j in jobs))
        self.assertEqual(Path(jobs[1]['outputs'][0]).name, 'first.txt')
        original_source = self.window.source.text()
        tree = self.window.workspace.tree
        older_output = tree.topLevelItem(1).child(1).child(0)
        self.window.workspace.activate(older_output)
        self.assertEqual(self.window.source.text(), original_source)
        self.assertIs(self.window.views.currentWidget(), self.window.table)
        self.window.workspace.search.setText('first.txt')
        self.assertFalse(tree.topLevelItem(1).child(1).isHidden())
        self.assertTrue(tree.topLevelItem(1).child(0).isHidden())
        self.window.close()
        reopened = MainWindow(settings=self.settings)
        try:
            self.assertEqual(len(reopened.workspace.jobs), 2)
            self.assertEqual(reopened.workspace.inputs, [str(DATA/'water/wavefunction.fchk')])
            self.assertIn('Running bond-order', reopened.workspace.jobs[1]['log'])
        finally:
            reopened.close()

    def test_atom_selection_measurement_and_trajectory_updates(self):
        source = self.directory/'measure.xyz'
        source.write_text('3\nfirst\nH 0 0 0\nO 1 0 0\nH 1 1 0\n3\nsecond\nH 0 0 0\nO 2 0 0\nH 2 2 0\n')
        self.window.load_path(source)
        self.window.atoms.select([2,1,0])
        self.assertEqual(self.window.atoms.selected, [2,1,0])
        self.assertIn('H3 → O2 → H1', self.window.atoms.summary.text())
        self.assertIn('Distance: 1.0000 Å', self.window.atoms.summary.text())
        self.assertIn('Angle: 90.00°', self.window.atoms.summary.text())
        self.window.frame.setValue(2)
        self.assertIn('Distance: 2.0000 Å', self.window.atoms.summary.text())
        self.assertEqual(self.window.atoms.selected, [2,1,0])
        self.window.atoms.select([])
        self.assertFalse(self.window.selection_actors)

    def test_viewport_atom_picking_uses_visible_molecule_geometry(self):
        from PySide6.QtCore import Qt, QPoint
        source = self.directory/'pick.xyz'
        source.write_text('2\npicking\nH 0 0 0\nH 2 0 0\n')
        self.window.load_path(source)
        self.window.camera_preset((0,0,1), (0,1,0))
        self.app.processEvents()
        renderer = self.window.scene.renderers[0]
        for point in ((0,0,0), (2,0,0)):
            renderer.SetWorldPoint(*point, 1)
            renderer.WorldToDisplay()
            x, y, _ = renderer.GetDisplayPoint()
            ratio = self.window.vtk_widget.devicePixelRatioF()
            height = self.window.scene.window.GetSize()[1]
            self.QTest.mouseClick(self.window.vtk_widget, Qt.MouseButton.LeftButton,
                                 Qt.KeyboardModifier.NoModifier,
                                 QPoint(round(x/ratio), round((height-1-y)/ratio)))
        self.assertEqual(self.window.atoms.selected, [0,1])
        self.assertIn('Distance: 2.0000 Å', self.window.atoms.summary.text())

    def test_paired_cubes_show_context_legend_and_physical_atom_coordinates(self):
        source = self.directory/'atoms.cub'
        source.write_text('title\nfield\n2 -1 -1 -1\n-2 2 0 0\n-2 0 2 0\n-2 0 0 2\n'
                          '1 0 0 0 0\n1 0 2 0 0\n'+'0 '*8+'\n')
        self.window.other_cube.setText(str(source))
        self.window.load_path(source)
        self.assertTrue(self.window.cube_section.isVisible())
        self.assertFalse(self.window.molecule_section.isVisible())
        self.assertEqual(len(self.window.scene.renderers), 2)
        self.assertIn('Field 1', self.window.legend.text())
        self.assertIn('cube-file scalar units', self.window.legend.text())
        np.testing.assert_allclose(self.window.scene.atom_offsets[1], (-1,0,0))
        self.window.selection_panel = 1
        self.window.atoms.set_frame(self.window.scene.atom_frame(1), [0,1])
        self.assertIn('Distance: 2.0000 Å', self.window.atoms.summary.text())

    def test_spectral_plot_uses_the_shared_python_kernel(self):
        source = self.directory/'energies.txt'
        source.write_text('1.0\n2.0\n')
        self.window.plot_request = 'dos', source
        self.window.redraw_plot()
        from gpview.spectra import broaden
        expected_x, expected_y = broaden(np.array([1.,2.]), np.array([1.,1.]), .01, 'gaussian')
        curve = self.window.plot_canvas.figure.axes[0].lines[0]
        np.testing.assert_allclose(curve.get_xdata(), expected_x)
        np.testing.assert_allclose(curve.get_ydata(), expected_y)

    def test_cpp_menu_entry_points_select_real_workflows(self):
        paths = ['File/Open a File', 'File/Save Single Screenshot', 'File/Exit',
                 'Graphics/Visualize a Single Cube', 'Graphics/Visualize a Pair of Cubes',
                 'Graphics/Plot DOS and Spectrum', 'Graphics/Matrix Contours and Color Maps',
                 'Graphics/View NonAdiabaticESMD', 'Graphics/Images to Movie',
                 'Analysis/Extract G09 rwf dumped files', 'Analysis/Density Matrix Analysis/1TDM Analysis',
                 'Analysis/Density Matrix Analysis/DM Analysis', 'Analysis/Interface G09 fchk file',
                 'Analysis/Interface G09 wfx file', 'Analysis/Cube Analysis/Single Cube', 'Analysis/Cube Analysis/Two Cubes']
        self.assertEqual(set(self.window.workflow_actions), set(paths))
        self.window.workflow_actions['Analysis/Cube Analysis/Two Cubes'].trigger()
        self.assertEqual(self.window.analysis.currentData(), 'cube')
        self.assertEqual(self.window.fields['operation'].currentData(), 'subtract')
        self.assertTrue(self.window.rows['other'].isVisible())
        self.window.workflow_actions['Analysis/Density Matrix Analysis/DM Analysis'].trigger()
        self.assertEqual(self.window.analysis.currentData(), 'bond-order')

    def test_geometry_export_and_ordered_images_movie_use_background_workers(self):
        from PIL import Image
        from imageio_ffmpeg import read_frames
        from gpview.qt_exports import ExportDialog
        source = self.directory/'trajectory.xyz'
        source.write_text('2\none\nH 0 0 0\nH 1 0 0\n2\ntwo\nH 0 0 0\nH 2 0 0\n')
        output = self.directory/'geometry.xyz'
        self.window.start_export({'kind':'xyz','path':str(source),'output':str(output)})
        self.assertTrue(self.wait_analysis(),self.window.log.toPlainText())
        from gpview.structures import read_frames as geometry_frames
        self.assertEqual(len(geometry_frames(output)),2)
        inputs = []
        for index, color in enumerate(('red','blue')):
            path=self.directory/f'frame-{index}.png'; Image.new('RGB',(64,48),color).save(path); inputs.append(str(path))
        dialog=ExportDialog(self.window,'images-movie')
        dialog.inputs.addItems(inputs)
        dialog.inputs.setCurrentRow(1); dialog.move_image(-1)
        output=self.directory/'ordered.mp4'; dialog.output.setText(str(output)); dialog.fps.setValue(10)
        request=dialog.request()
        self.assertEqual(request['paths'], list(reversed(inputs)))
        self.window.start_export(request)
        self.assertTrue(self.wait_analysis(),self.window.log.toPlainText())
        reader=read_frames(str(output))
        try:
            metadata=next(reader); pixels=np.frombuffer(next(reader),dtype=np.uint8).reshape(48,64,3).mean(axis=(0,1))
            self.assertAlmostEqual(metadata['fps'],10)
            self.assertGreater(pixels[2],pixels[0]+150)
        finally:
            reader.close(); dialog.close()
        self.assertEqual(self.window.workspace.jobs[0]['status'],'Completed')

    def test_trajectory_frame_export_and_cancel_leave_view_responsive(self):
        from PySide6.QtCore import QTimer
        source=self.directory/'frames.xyz'
        source.write_text('2\none\nH 0 0 0\nH 1 0 0\n2\ntwo\nH 0 0 0\nH 2 0 0\n')
        self.window.load_path(source)
        output=self.directory/'frames'
        request={'kind':'trajectory-frames','path':str(source),'output':str(output),**self.window.export_view()}
        request['view']['size']=[120,100]
        self.window.start_export(request)
        self.assertTrue(self.wait_analysis(),self.window.log.toPlainText())
        self.assertEqual(len(list(output.glob('frame-*.png'))),2)
        self.assertEqual(self.window.scene.count,2)
        movie=self.directory/'cancelled.mp4'
        self.window.start_export({'kind':'trajectory-movie','path':str(source),'output':str(movie),**self.window.export_view()})
        QTimer.singleShot(10,self.window.cancel_analysis)
        self.assertFalse(self.wait_analysis())
        self.assertTrue(self.window.cancelled)
        self.assertFalse(movie.exists())

    def test_dynamics_geometry_charts_and_controls_follow_the_same_frame(self):
        (self.directory/'gpv_geom_ang.xyz').write_text('2\none\nH 0 0 0\nH 1 0 0\n2\ntwo\nH 0 0 0\nH 2 0 0\n')
        (self.directory/'gpv_popu.txt').write_text('0 1 0\n1 0.8 0.2\n')
        self.window.load_dynamics(self.directory,dt=.5,pair=(1,2))
        self.assertEqual(self.window.scene.count,2)
        self.window.dynamics_controls.frame.setValue(2)
        self.assertEqual(self.window.scene.index,1)
        self.assertEqual(self.window.dynamics_data.index,1)
        self.assertIn('0.5 fs',self.window.dynamics_controls.time.text())
        for marker in self.window.dynamics_data.markers:
            np.testing.assert_allclose(marker.get_xdata(),[.5,.5])
        previous=self.window.dynamics_data
        with self.assertRaises(ValueError):
            self.window.load_dynamics(self.directory/'missing')
        self.assertIs(self.window.dynamics_data,previous)
        self.window.load_path(DATA/'water/wavefunction.fchk')
        self.assertIsNone(self.window.dynamics_data)

    def test_matrix_plot_controls_reach_map_and_axis_labels(self):
        source=self.directory/'matrix.txt';np.savetxt(source,[[1,2,3],[4,5,6]])
        self.window.plot_request='matrix',source
        fields=self.window.plot_controls.fields
        fields['mode'].setCurrentIndex(fields['mode'].findData('map'))
        fields['xlabel'].setText('Acceptor'); fields['ylabel'].setText('Donor')
        self.window.redraw_plot()
        axes=self.window.plot_canvas.figure.axes[0]
        self.assertEqual(len(axes.images),1)
        self.assertEqual(axes.get_xlabel(),'Acceptor')
        self.assertEqual(axes.get_ylabel(),'Donor')
