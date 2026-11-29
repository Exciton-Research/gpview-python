# Python desktop screenshots

These images show **GPView Python 0.2.5** running on Linux with Qt Widgets and the embedded VTK viewport. They are full application captures using the bundled water RHF reference and the documented synthetic dynamics/movie inputs, rather than mockups or standalone renderer exports. Selected atoms have the application's orange selection overlay.

| Screenshot | What it shows |
| --- | --- |
| [atoms.png](atoms.png) | Ordered H2 → O1 → H3 selection, 0.9576 Å O–H distance and 104.50° H–O–H angle |
| [analysis.png](analysis.png) | Density-grid configuration, source/output paths and calculation feedback |
| [workspace.png](workspace.png) | Completed grid and bond-order jobs with their output files |
| [cube.png](cube.png) | Calculated water density isosurface, bounds, opacity and isovalue controls |

The input is [`gpview/reference_data/water/wavefunction.fchk`](../../gpview/reference_data/water/wavefunction.fchk). The grid was calculated by the shared Python backend at Fine quality (0.3 bohr spacing); it is a calculated density, distinct from the C++ gallery's synthetic signed-cube example.

To reproduce the views, open the water reference from the desktop's bundled examples. Select H2, O1 and H3 in that order in **Atoms**. In **Analysis**, choose **Wavefunction grid**, density and Fine quality, select an output path and run. Open the resulting cube in **View** to inspect its isosurface. To populate the second Workspace job, run a Mayer bond-order calculation with the adjacent [`overlap.txt`](../../gpview/reference_data/water/overlap.txt) reference file.

Use the operating system's screenshot tool to capture the full window. The application's screenshot action exports the VTK viewport. The [desktop guide](../DESKTOP.md) explains the controls beside each image; these Linux captures do not verify native macOS or Windows behavior.

The additional `cube-analysis.png`, `movie-export.png` and `dynamics.png` images show the new Qt workflows. Dynamics uses a synthetic two-frame H2 trajectory and two-state population table; movie export shows that workflow's explicit input ordering. The [controlled C++ comparison](../GUI_PARITY.md) uses the same separate C++ example inputs on both renderers.
