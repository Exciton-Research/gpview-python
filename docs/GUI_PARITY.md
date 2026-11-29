# C++ and Python desktop workflow audit

This audit maps the actions registered in `gpview-cpp/src/gui/MainGUI.cpp` to the Python Qt desktop. The goal is access to the scientific workflows through Qt, while retaining the integrated viewport, workspace and atom inspector. Matching menu access does not establish identical numerical results or pixels; those need separate checks.

| C++ menu action | Python 0.2.4 desktop | Work required |
| --- | --- | --- |
| File / Open a File | File / Open | Shared menu wording and documentation |
| File / Save Single Screenshot | File / Save screenshot | Keep viewport export |
| File / Exit | File / Quit | Already available |
| Graphics / Visualize a Single Cube | Open cube in View | Add direct menu action |
| Graphics / Visualize a Pair of Cubes | View / Compare with | Add direct two-file workflow |
| Graphics / Plot DOS and Spectrum | Plots menu | Expose through Graphics too |
| Graphics / Matrix Contours and Color Maps | Plots / Matrix contours | Add matrix mode and plot controls |
| Graphics / View NonAdiabaticESMD | CLI only | Add synchronized Qt dynamics controls and charts |
| Graphics / Images to Movie | CLI only | Add ordered image selection and background export |
| Analysis / Extract G09 rwf dumped files | Analysis / RWF dump extraction | Add menu shortcut |
| Analysis / Density Matrix Analysis / 1TDM Analysis | Analysis / Transition-density analysis | Add menu shortcut |
| Analysis / Density Matrix Analysis / DM Analysis | Analysis / Bond orders | Add menu shortcut |
| Analysis / Interface G09 fchk file | Analysis / conversion, NO, NDO and NTO | Add menu shortcuts |
| Analysis / Interface G09 wfx file | Analysis / Wavefunction grid | Add menu shortcut |
| Analysis / Cube Analysis / Single Cube | Backend only | Add square, scale and unit conversion |
| Analysis / Cube Analysis / Two Cubes | Backend only | Add sum and difference |

Additional controls to audit are cube scalar ranges, bond scales, cut planes, legacy `.par` loading/saving, molecule VDW overlay, trajectory screenshot/movie export, and Gaussian geometry export. Matrix and spectrum plot options must reach their existing Python implementations.

The existing screenshots use different inputs. A controlled rendering comparison must use the same XYZ/cube files, isovalues, scalar ranges, opacity, bond scales, background and camera. Report any remaining geometry, coloring or camera differences explicitly; do not describe different examples as a visual parity test.
