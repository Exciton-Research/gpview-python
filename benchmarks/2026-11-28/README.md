# Python / gpview-cpp validation, 2026-11-28

**All 36 numerical comparisons passed**, together with eight C++ parity tests with no skips. The application and analysis code run in Python; the separately compiled reference links the original `gpview-cpp/src` numerical routines for this offline comparison. Python source revision: `1fda4786a5a53afdc49a2fecbfc26165bce41193`.

The report compares H2 and water RHF/STO-3G and OH UHF/STO-3G wavefunctions, plus synthetic excited-state matrices. It records complete 40×40×40 orbital/density/gradient/Laplacian grids, FCHK conversion, Mayer/Wiberg/Mulliken bond orders, and nine NO/NDO/NTO paths. Additional parity tests cover Cartesian s–f derivatives, transition-density contractions, RWF extraction and legacy spin conventions.

## Numerical results

| Comparison | Largest absolute difference |
| --- | ---: |
| Serialized C++ / Python grids, all tested voxels | 1.74e-17 |
| C++ / Python bond orders | 4.75e-9 |
| C++ / Python FCHK conversion arrays | 0 |
| Synthetic NO/NDO/NTO output arrays, with NO/NDO eigenvector signs aligned | 0 |
| Point densities versus independent frozen PySCF results | 2.66e-8 |
| Analytic WFX orbital normalization versus 1 | 2.80e-8 |
| Analytic WFX all-space electron count versus integer occupation sum | 2.43e-7 |

Zero differences refer to values parsed from the programs' serialized outputs at their respective text precisions. They do not imply bitwise equivalence of unrounded internal arithmetic. Python's in-memory batched/scalar density comparison differs by at most 5.69e-14. Individual tolerances, RMS errors and normalized errors are in [results.json](results.json).

Independent tests use frozen PySCF 2.15.1 fixtures, with manifest hashes checked before running. They cover spin-resolved densities, squared HOMO samples, Mayer bond orders, primitive-overlap norms and electron counts. Independently integrated electron counts are 2, 10 and 9 within 1.1e-8. The coarse OH cube sum is **12.652674955**, because this fixed grid undersamples oxygen's core; it is a sampled-grid regression rather than a converged electron count.

## Timing results

Each CLI workload includes process startup, input parsing, calculation and output writing. The reference uses g++ 15.2 and `-O3`; the full effective command flags, source/header SHA-256 values and executable hash are recorded. Runs used Python 3.14.4, NumPy 2.5.5, SciPy 1.18.1, Linux x86_64 and an Intel i9-12900K. BLAS/OpenMP thread controls were set to one. Each job has one warm-up and three measured trials, with engine order alternating.

| Density workload | Python median (s) | C++ median (s) | Python / C++ |
| --- | ---: | ---: | ---: |
| H2 | 0.3617 | 0.1062 | 3.40 |
| Water | 0.5041 | 0.0963 | 5.24 |
| OH, total | 0.4425 | 0.1192 | 3.71 |

**C++ is faster for these end-to-end small-system workloads.** A separate Python-only experiment starts with the WFX already loaded and excludes output I/O. NumPy batches speed up density computation over scalar Python by 97.4× (H2), 50.2× (water), and 95.8× (OH). These speedups do not compare Python with C++.

![Recorded end-to-end and separate Python compute-only timings](comparison.png)

The figure shows medians and min–max whiskers for subprocess timings. Three samples on a shared machine show substantial variability; the raw samples are retained in [results.json](results.json), with a compact [timings.csv](timings.csv). An editable vector figure is available as [comparison.svg](comparison.svg). The parity test output is in [cpp-parity.log](cpp-parity.log).

## Reproduction and limits

See [the benchmark instructions](../../tools/README.md#local-c-accuracy-and-timing-benchmark). Run `python tools/plot_benchmarks.py benchmarks/2026-11-28/results.json` to regenerate the figures without rerunning calculations.

These small STO-3G ground-state cases and synthetic excited-state matrices do not validate large-system scaling, arbitrary excited states or degenerate eigenspaces. Spherical-shell and ROHF conversion remain unsupported. Legacy gradient, negative hole/detachment, and unrestricted NTO conventions are compatibility targets, not independent physical validation. SCF energies are metadata; GPView does not solve SCF. Qt/VTK desktop checks were performed on Linux; this run does not establish macOS packaging or rendering behavior.
