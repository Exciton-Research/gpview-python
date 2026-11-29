# Using the GPView Python desktop

The desktop uses native Qt Widgets and an embedded VTK viewport. Its calculations use the same Python analysis routines as the command-line application.

The screenshots below show GPView Python **0.2.5** running on Linux with the bundled water RHF reference. They are application captures, including the Qt controls and VTK view. Click an image for its full resolution; widget appearance may differ on macOS and Windows. See [screenshot inputs and reproduction](ui/README.md). The water reference input is [`gpview/reference_data/water/wavefunction.fchk`](../gpview/reference_data/water/wavefunction.fchk).

## View and analysis controls

Open a file from the toolbar, drop it onto the window, or load a bundled reference molecule. The **View** sidebar shows molecule appearance controls for molecular structures, cube surface controls for cubes, and trajectory playback only when there is more than one frame. Sections can be collapsed. The window and sidebar size are remembered.

**Apply appearance** keeps the current camera and trajectory frame. The camera toolbar offers Fit, Front, Top, Right and Isometric views, plus an orthographic projection toggle. Open and screenshot actions have the platform's standard keyboard shortcuts; Fit also uses Ctrl+R.

The **Analysis** sidebar explains the selected calculation and checks required paths before enabling Run. Options that do not apply to the selected grid field or NTO source are hidden. Advanced orbital-space counts are collapsed by default. Grid spacing is in bohr; cube isovalues retain their file's scalar units.

![Contextual analysis controls beside the molecule](ui/analysis.png)

The **Wavefunction grid** job is configured for density. FCHK inputs are converted automatically; the source and output controls are on the left and the molecule remains visible on the right.

## Calculation feedback and results

A calculation opens the **Calculations** panel beneath the viewport. It shows the current stage, stage count, elapsed time and Cancel. Progress is indeterminate while a calculation is running; no artificial percentage is displayed. **Show log** expands diagnostic output. The molecule remains visible during the calculation, and a successful result is previewed when the job finishes.

The **Workspace** sidebar keeps recent inputs and previous calculations, including their result paths, status and a bounded log. Search filters files and jobs. Double-click a result to open it, or a calculation to inspect its details. Opening a generated result preserves the original analysis input.

History survives application restarts and is stored locally in Qt's application settings. **Clear history** forgets entries without deleting files; an active job remains recorded. Files moved or deleted outside GPView may need to be opened again from their new location. Reusing an output filename replaces that file after confirmation; history entries reference files rather than preserving copies of their contents.

![Persistent calculation and output history](ui/workspace.png)

The completed water grid and bond-order jobs appear together in Workspace, with the generated `mayer.txt` result expanded.

## Atom inspection and measurements

Click atoms in the viewport, or select rows in **Atoms**, to build an ordered selection of up to four atoms. Clicking an already selected atom removes it. The inspector shows the selection order explicitly:

- Two atoms: distance in angstrom.
- Three atoms: angle at the second atom, in degrees.
- Four atoms: signed dihedral in degrees, in addition to the distance and angle.

Selections retain their order and measurements update when stepping through a trajectory. Undefined angles or dihedrals from degenerate geometry are labeled explicitly. Protein ribbon and point/line representations can be measured through the atom table. In paired cube views, choosing an atom in the other pane starts a selection for that pane; centering the displayed structures does not change their physical distances.

![Ordered atom selection and a water bond angle](ui/atoms.png)

The selection H2 → O1 → H3 measures an O–H distance of 0.9576 Å and an H–O–H angle of 104.50°. The highlighted atoms correspond to the selected table rows.

## Cubes and plots

Cube controls include a comparison file, field index, isovalues, opacity, contour count, wireframe and bounding box. The color legend is read from the actual VTK lookup table. The optional comparison cube uses its first field; cameras are linked across the two panes.

![Water density cube in the embedded VTK viewport with isovalue, opacity, bounds and legend controls](ui/cube.png)

This density cube was generated from the water reference with the **Wavefunction grid** job at Fine quality (0.3 bohr spacing). Density is nonnegative, so only the positive isosurface is visible. The bounding box shows the full sampled grid; isovalues are in the cube's scalar units.

Plots are available from the **Plots** menu. The plot toolbar provides pan, zoom, reset and figure export. Broadening controls are shown for DOS and absorption spectra; they are hidden for matrix and optimization plots.

The desktop changes do not alter wavefunction calculations. Numerical checks and offline C++ comparisons are included in the packaged-runtime validation.

## C++ workflows, exports and dynamics

The **Graphics** menu opens one or two cubes, DOS/spectrum plots, matrix contours/maps, dynamics runs and an ordered image-to-movie dialog. The **Analysis** menu selects the existing sidebar analyses, including cube arithmetic. See the [complete menu mapping and controlled rendering comparison](GUI_PARITY.md).

In **Analysis → Cube analysis**, choose square, scale, sum, difference or unit conversion. Pair operations require the same grid, origin, axes, atom count and units. RDG expects a gradient-magnitude cube followed by a density cube and rejects zero-density voxels. The selected input fields are one-based. Run creates a separate output; input files cannot be replaced.

![Cube arithmetic in the Qt Analysis sidebar](ui/cube-analysis.png)

**View → Advanced cube settings** exposes scalar color ranges, bond/hydrogen scales and cut-plane origin/normal in angstrom. Load and save legacy `.par` files here. Paired parameter files require integer bond scales and cannot store a cut plane. **Use C++ cube display defaults** restores the legacy display settings; the camera is retained when applying appearance.

**File** offers geometry-to-XYZ, FCHK Mulliken-charge, trajectory movie and all-frame image exports. Trajectory export uses all frames, current molecule appearance and camera. **Graphics → Images to movie** lets you add, remove and reorder image files explicitly; every image must have the same dimensions. AVI, MP4 and OGV outputs support encoding quality and frame rate. Exported images and movies in Workspace open through the operating system's associated viewer. XYZ/movie outputs are replaced only after successful writing; cancellation of a frame series may leave the already completed PNGs.

![Ordered movie frame selection and encoding controls](ui/movie-export.png)

**Dynamics** accepts a GPV-ESMD run directory, time step, NACT/probability channels and one-based bond atom indices. Geometry defaults to `gpv_geom_ang.xyz`; available energy/population/NACT/probability/average tables are detected, with optional path overrides. The VTK molecule, frame control and chart cursors follow the same frame. **Show synchronized charts** reopens the charts dock. Opening an unrelated geometry clears the dynamics association.

![Qt dynamics controls with synchronized VTK geometry and population charts](ui/dynamics.png)
