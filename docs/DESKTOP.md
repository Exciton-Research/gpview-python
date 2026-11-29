# Using the GPView Python desktop

The desktop uses native Qt Widgets and an embedded VTK viewport. Its calculations use the same Python analysis routines as the command-line application.

## View and analysis controls

Open a file from the toolbar, drop it onto the window, or load a bundled reference molecule. The **View** sidebar shows molecule appearance controls for molecular structures, cube surface controls for cubes, and trajectory playback only when there is more than one frame. Sections can be collapsed. The window and sidebar size are remembered.

**Apply appearance** keeps the current camera and trajectory frame. The camera toolbar offers Fit, Front, Top, Right and Isometric views, plus an orthographic projection toggle. Open and screenshot actions have the platform's standard keyboard shortcuts; Fit also uses Ctrl+R.

The **Analysis** sidebar explains the selected calculation and checks required paths before enabling Run. Options that do not apply to the selected grid field or NTO source are hidden. Advanced orbital-space counts are collapsed by default. Grid spacing is in bohr; cube isovalues retain their file's scalar units.

![Contextual analysis controls beside the molecule](ui/analysis.png)

## Calculation feedback and results

A calculation opens the **Calculations** panel beneath the viewport. It shows the current stage, stage count, elapsed time and Cancel. Progress is indeterminate while a calculation is running; no artificial percentage is displayed. **Show log** expands diagnostic output. The molecule remains visible during the calculation, and a successful result is previewed when the job finishes.

The **Workspace** sidebar keeps recent inputs and previous calculations, including their result paths, status and a bounded log. Search filters files and jobs. Double-click a result to open it, or a calculation to inspect its details. Opening a generated result preserves the original analysis input.

History survives application restarts and is stored locally in Qt's application settings. **Clear history** forgets entries without deleting files; an active job remains recorded. Files moved or deleted outside GPView may need to be opened again from their new location. Reusing an output filename replaces that file after confirmation; history entries reference files rather than preserving copies of their contents.

![Persistent calculation and output history](ui/workspace.png)

## Atom inspection and measurements

Click atoms in the viewport, or select rows in **Atoms**, to build an ordered selection of up to four atoms. Clicking an already selected atom removes it. The inspector shows the selection order explicitly:

- Two atoms: distance in angstrom.
- Three atoms: angle at the second atom, in degrees.
- Four atoms: signed dihedral in degrees, in addition to the distance and angle.

Selections retain their order and measurements update when stepping through a trajectory. Undefined angles or dihedrals from degenerate geometry are labeled explicitly. Protein ribbon and point/line representations can be measured through the atom table. In paired cube views, choosing an atom in the other pane starts a selection for that pane; centering the displayed structures does not change their physical distances.

![Ordered atom selection and a water bond angle](ui/atoms.png)

## Cubes and plots

Cube controls include a comparison file, field index, isovalues, opacity, contour count, wireframe and bounding box. The color legend is read from the actual VTK lookup table. The optional comparison cube uses its first field; cameras are linked across the two panes.

Plots are available from the **Plots** menu. The plot toolbar provides pan, zoom, reset and figure export. Broadening controls are shown for DOS and absorption spectra; they are hidden for matrix and optimization plots.

The desktop changes do not alter wavefunction calculations. Numerical checks and offline C++ comparisons are included in the packaged-runtime validation.
