# Real-molecule reference data

`gpview/reference_data` contains frozen Hartree–Fock/STO-3G calculations at fixed geometries:

| Case | Method | Electrons (alpha/beta) | Coverage |
| --- | --- | --- | --- |
| H2, 0.74 angstrom H–H | RHF | 2 (1/1) | Contracted s functions and a bonding orbital |
| Water, geometry in `reference.json` | RHF | 10 (5/5) | Mixed s/p functions and three atom blocks |
| OH doublet, 0.97 angstrom O–H | UHF | 9 (5/4) | Distinct alpha/beta orbitals and spin density |

`generate_references.py` runs converged PySCF calculations without importing GPView. Its limited s/p exporter writes FCHK files in Gaussian s/px/py/pz AO order, with MO-major coefficients and total/spin SCF densities. These are PySCF-exported fixtures, not Gaussian-generated checkpoints. Overlap, spin densities, occupations, orbital energies, point densities, squared HOMO samples, Mayer values and grid quadratures come from the independent calculation. Total energies are metadata; GPView does not recompute SCF energies.

Each case has an FCHK file, overlap and alpha/beta matrices, and `reference.json`. The manifest records software versions, the generator SHA-256 and every data file's SHA-256. Fixtures ship in the core wheel. Normal tests need no PySCF, Gaussian, network or model credentials.

Tests check MO orthonormality, occupations and energies, spin-resolved point densities, squared orbital amplitudes, bond orders and `trace(P S)`. A separate analytic integration of the exported WFX s/p primitives verifies all-space electron counts. PySCF level-5 molecular quadrature provides another electron-count check. Fixed tolerances account for WFX text precision and legacy normalization precision.

Cube sums are compared with PySCF on the same 40×40×40 grid with 0.3 bohr spacing. This is a sampled-grid regression, not a converged all-space integral. OH's cube integral is about 12.65 although its analytically and independently quadrature-integrated density contains 9 electrons: the coarse grid undersamples oxygen's core. Reports label this quantity explicitly. Orbital and density values still agree with the independent AO evaluation.

These ground-state examples do not establish excited-state NTO accuracy, spherical-shell support, correlated-density behavior or agreement with the manual's reference molecules. Synthetic C++ parity tests continue to cover legacy conventions separately.

To regenerate in Python 3.14 using the recorded dependency versions:

```sh
python -m pip install -r tools/reference-requirements.txt
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python tools/generate_references.py
```

The generator uses one thread and requires SCF convergence. Review numerical changes before committing: another solver version may choose equivalent but differently oriented degenerate orbitals. CI never regenerates expected values.

References: [PySCF RHF/UHF](https://pyscf.org/quickstart), [basis and coordinate APIs](https://pyscf.org/user/gto.html), [AO evaluation](https://pyscf.org/_modules/pyscf/gto/eval_gto.html).

## Local C++ accuracy and timing benchmark

The application and numerical implementation are Python. The separate C++ reference executable is used only for offline comparison. Build it against the sibling C++ numerical sources and their Armadillo/BLAS/LAPACK dependencies:

```sh
CXXFLAGS=-O3 python tests/build_cpp_reference.py /tmp/gpview-reference/reference
python tools/benchmark_wavefunctions.py \
  --cpp-reference /tmp/gpview-reference/reference \
  --output benchmarks/local --repeats 3 --scalar-baseline
```

The builder records the compiler, flags, source hashes and executable hash in `reference.build-info.json`. Additional include and library paths can be supplied through `CXXFLAGS` and `LDFLAGS`. No original C++ calculation is replaced by the harness.

The benchmark writes `results.json`, `timings.csv`, and `cpp-parity.log`. It compares complete orbital, density, gradient and Laplacian cubes for H2, water and unrestricted OH; all three bond-order methods; and synthetic NO/NDO/NTO paths. Both programs receive identical WFX inputs for grid evaluation and identical packed overlap matrices for bond orders. MO conversion is compared separately. NO/NDO eigenvector row signs are aligned; the C++ output precision and explicit NTO phase convention are retained.

The [recorded 2026-11-28 run](../benchmarks/2026-11-28/README.md) includes the full report and timing figures. To plot a successful report without rerunning the benchmark, install Matplotlib and run `python tools/plot_benchmarks.py benchmarks/2026-11-28/results.json`. This writes PNG and SVG figures beside the JSON; `--output PATH` changes their filename stem.

Every timed job runs as a separate process, with startup, input parsing, calculation, and output writing included. The harness sets BLAS/OpenMP thread controls to one, warms each workload once, alternates the engine order, and records every trial plus median/minimum/maximum. A Python/C++ time ratio above one means Python took longer. Python scalar-versus-NumPy compute-only timings are a separate experiment with the WFX already loaded and no output I/O; they are not compared directly with C++ process times.

Independent checks use the frozen PySCF point densities, squared HOMO samples, Mayer values, primitive-overlap orbital norms and all-space electron counts. The fixture hashes are checked before running. The full C++ parity suite also checks Cartesian s–f derivatives, legacy spin behavior, transition reductions and RWF records. The legacy gradient and NTO conventions are compatibility targets, not independent physical validation. These small-system and synthetic cases do not establish large-system scaling, spherical-shell/ROHF support, or accuracy for arbitrary excited states. SCF energies are input metadata, not newly computed energies.
