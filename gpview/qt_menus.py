"""C++ workflow menu entry points into the integrated Qt desktop."""
from pathlib import Path
from PySide6 import QtWidgets as Q


class WorkflowMenus:
    def select_analysis(self, command, operation=None):
        if self.running:
            self.statusBar().showMessage('Wait for the current calculation or cancel it first')
            return
        if self.current_path:
            self.source.setText(str(self.current_path))
        self.analysis.setCurrentIndex(self.analysis.findData(command))
        if operation:
            self.fields['operation'].setCurrentIndex(self.fields['operation'].findData(operation))
        self.controls.setCurrentIndex(1)
        self._validate_analysis()

    def choose_cubes(self, paired=False):
        paths = []
        for index in range(2 if paired else 1):
            path, _ = Q.QFileDialog.getOpenFileName(self, 'Open cube '+('A' if index==0 else 'B'), '', 'Gaussian cubes (*.cub *.cube)')
            if not path:
                return
            paths.append(path)
        previous = self.other_cube.text()
        self.other_cube.setText(paths[1] if paired else '')
        try:
            self.load_path(Path(paths[0]))
            self.controls.setCurrentIndex(0)
        except (OSError, ValueError) as exc:
            self.other_cube.setText(previous)
            self.show_error(str(exc))

    def workflow_menus(self, file_menu, open_action, save_action, quit_action):
        self.workflow_actions = {'File/Open a File': open_action, 'File/Save Single Screenshot': save_action,
                                 'File/Exit': quit_action}
        def add(menu, cpp, label, callback):
            action = menu.addAction(label)
            action.triggered.connect(lambda checked=False: callback())
            self.workflow_actions[cpp] = action
            return action
        file_menu.addSeparator()
        for label, kind in [('Export geometry to XYZ…','xyz'), ('Export FCHK Mulliken charges…','mulliken'),
                            ('Export trajectory movie…','trajectory-movie'), ('Export all trajectory frames…','trajectory-frames')]:
            action=file_menu.addAction(label)
            action.triggered.connect(lambda checked=False,kind=kind:self.choose_export(kind))
        graphics=self.menuBar().addMenu('Graphics')
        add(graphics,'Graphics/Visualize a Single Cube','Visualize a single cube…', self.choose_cubes)
        add(graphics,'Graphics/Visualize a Pair of Cubes','Visualize a pair of cubes…',lambda:self.choose_cubes(True))
        spectra=graphics.addMenu('Plot DOS and spectrum')
        self.workflow_actions['Graphics/Plot DOS and Spectrum']=spectra.menuAction()
        for kind in ('dos','spectrum'):
            spectra.addAction(self.plot_actions[kind])
        add(graphics,'Graphics/Matrix Contours and Color Maps','Matrix contours and color maps…',lambda:self.choose_plot('matrix'))
        add(graphics,'Graphics/View NonAdiabaticESMD','View NonAdiabaticESMD…',self.choose_dynamics)
        add(graphics,'Graphics/Images to Movie','Images to movie…',lambda:self.choose_export('images-movie'))
        analysis=self.menuBar().addMenu('Analysis')
        add(analysis,'Analysis/Extract G09 rwf dumped files','Extract G09 RWF dump…',lambda:self.select_analysis('rwf'))
        density=analysis.addMenu('Density matrix analysis')
        add(density,'Analysis/Density Matrix Analysis/1TDM Analysis','Transition-density analysis',lambda:self.select_analysis('transition'))
        add(density,'Analysis/Density Matrix Analysis/DM Analysis','Bond orders',lambda:self.select_analysis('bond-order'))
        fchk=analysis.addMenu('Formatted checkpoint (FCHK)')
        self.workflow_actions['Analysis/Interface G09 fchk file']=fchk.menuAction()
        for label,command in [('Convert FCHK to WFX','fchk-to-wfx'), ('Natural orbitals (NO)','no'),
                              ('Natural difference orbitals (NDO)','ndo'), ('Natural transition orbitals (NTO)','nto')]:
            action=fchk.addAction(label); action.triggered.connect(lambda checked=False,c=command:self.select_analysis(c))
        add(analysis,'Analysis/Interface G09 wfx file','Wavefunction grid (WFX / FCHK)',lambda:self.select_analysis('grid'))
        cubes=analysis.addMenu('Cube analysis')
        add(cubes,'Analysis/Cube Analysis/Single Cube','Single cube: square, scale and units',lambda:self.select_analysis('cube','square'))
        add(cubes,'Analysis/Cube Analysis/Two Cubes','Two cubes: sum and difference',lambda:self.select_analysis('cube','subtract'))
        cubes.addAction('Reduced density gradient', lambda:self.select_analysis('cube','rdg'))
