"""Compare Python outputs and process timings with the separate GPView C++ reference."""
from __future__ import annotations

import os
for _name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[_name] = '1'

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))
import numpy as np
import scipy
from gpview import fchk_wfx as f
from gpview import wfx_eval as w
from gpview.cubeio import read_cube, same_grid
from gpview.density import bond_orders


def metric(actual, expected, rtol=6e-6, atol=1e-10):
    a, b = np.asarray(actual, dtype=float), np.asarray(expected, dtype=float)
    if a.shape != b.shape or not a.size or not np.isfinite(a).all() or not np.isfinite(b).all():
        raise ValueError('Comparison requires matching finite arrays')
    difference = np.abs(a - b)
    return dict(max_abs_error=float(difference.max(initial=0)),
                rms_error=float(np.sqrt(np.mean(difference**2))),
                normalized_error=float(np.max(difference / (atol + rtol*np.abs(b)), initial=0)),
                rtol=rtol, atol=atol, passed=bool(np.allclose(a, b, rtol=rtol, atol=atol)))


def run_once(command):
    start = time.perf_counter()
    result = subprocess.run(list(map(str, command)), capture_output=True, text=True, timeout=180)
    elapsed = time.perf_counter() - start
    if result.returncode:
        raise RuntimeError(f'{command}:\n{result.stdout}\n{result.stderr}')
    return elapsed


def timing_summary(samples):
    return dict(seconds=samples, median_seconds=statistics.median(samples),
                minimum_seconds=min(samples), maximum_seconds=max(samples))


def comparison(report, case, job, python_command, cpp_command, repeats, check):
    samples = {'python': [], 'cpp': []}
    commands = {'python': python_command, 'cpp': cpp_command}
    for trial in range(repeats + 1):
        for engine in (('python', 'cpp') if trial % 2 else ('cpp', 'python')):
            elapsed = run_once(commands[engine])
            if trial:
                samples[engine].append(elapsed)
    python, cpp = (timing_summary(samples[name]) for name in ('python', 'cpp'))
    accuracy = check()
    row = dict(case=case, job=job, python=python, cpp=cpp, accuracy=accuracy,
               python_over_cpp=python['median_seconds']/cpp['median_seconds'])
    report['comparisons'].append(row)
    print(f'{case:10} {job:20} Python {python["median_seconds"]:.4f}s  '
          f'C++ {cpp["median_seconds"]:.4f}s  error {accuracy["max_abs_error"]:.3g}', flush=True)


def cli(*args):
    return [sys.executable, '-m', 'gpview', 'analyze', *map(str, args)]


def cube_check(left, right):
    a, b = read_cube(left), read_cube(right)
    if not same_grid(a, b):
        raise ValueError('Python and C++ generated different cube geometries')
    return metric(a.values, b.values)


def bond_matrix(path, size):
    matrix = np.zeros((size, size))
    for line in path.read_text().splitlines():
        left, right, value = line.split()
        i, j = (int(re.search(r'\d+$', token)[0])-1 for token in (left, right))
        matrix[i, j] = matrix[j, i] = float(value)
    return matrix


def real_case(report, case, root, reference, repeats, scalar_baseline):
    folder = ROOT / 'gpview/reference_data' / case
    ref = json.loads((folder / 'reference.json').read_text())
    source = folder / 'wavefunction.fchk'
    python, cpp = root / case / 'python', root / case / 'cpp'
    python.mkdir(parents=True); cpp.mkdir(parents=True)
    wavefunction = python / 'converted.wfx'
    unrestricted = ref['method'] == 'UHF'

    def conversion_check():
        a, b = w.Wfx(wavefunction), w.Wfx(next(cpp.glob('*.wfx')))
        if a.types != b.types or a.centers != b.centers or a.spins != b.spins:
            raise ValueError('Primitive or spin ordering differs')
        return metric(a.coefficients + a.occupations + a.energies + a.exponents,
                      b.coefficients + b.occupations + b.energies + b.exponents, 2e-7, 2e-8)

    comparison(report, case, 'fchk-to-wfx',
               cli('fchk-to-wfx', source, '-o', wavefunction, *(['--unrestricted'] if unrestricted else [])),
               [reference, 'mo-u' if unrestricted else 'mo', source, cpp, 'SCF'], repeats, conversion_check)
    # Use the identical Python-produced WFX in both grid evaluators to isolate
    # evaluation accuracy from the separately measured conversion precision.
    jobs = [('orbital', 'orbital', str(ref['orbital']), [])]
    if unrestricted:
        jobs += [(f'density-{channel}', 'density-u', str(i), ['SCF'])
                 for i, channel in enumerate(('alpha', 'beta', 'total', 'spin'))]
        jobs += [('gradient-total', 'gradient-u', '2', []), ('laplacian-total', 'laplacian-u', '2', [])]
    else:
        jobs += [('density', 'density', 'SCF', []), ('gradient-norm', 'gradient', 'SCF', []),
                 ('laplacian', 'laplacian', 'SCF', [])]
    for pyjob, cppjob, argument, extra in jobs:
        destination = python / (pyjob + '.cub')
        cpp_output = cpp / pyjob; cpp_output.mkdir()
        comparison(report, case, pyjob,
                   cli('grid', wavefunction, '--job', pyjob, '--orbital', ref['orbital'], '-o', destination),
                   [reference, cppjob, wavefunction, cpp_output, argument, *extra], repeats,
                   lambda: cube_check(destination, next(cpp_output.glob('*.cub'))))

    # C++ consumes a packed lower triangle. Give both processes the same bytes;
    # feeding its reader a full square matrix silently changes the overlap.
    overlap = np.loadtxt(folder / 'overlap.txt')
    np.savetxt(cpp/'overlap.txt', overlap[np.tril_indices(len(overlap))], fmt='%.16e')
    for kind, filename in (('mayer', 'MayerBondOrder.txt'), ('wiberg', 'WibergBondOrder.txt'),
                           ('mulliken', 'MullikenBondOrder.txt')):
        output = python / (kind + '.txt')
        comparison(report, case, kind + '-bond-order',
                   cli('bond-order', source, '--overlap', cpp/'overlap.txt', '--kind', kind, '-o', output),
                   [reference, 'bonds-' + kind, source, cpp, 'SCF'], repeats,
                   lambda filename=filename: metric(np.loadtxt(output), bond_matrix(cpp/filename, len(ref['atomic_numbers'])),
                                                   2e-7, 6e-9))

    wf = w.Wfx(wavefunction)
    geometry = w.grid_geometry(wf, 2, python)
    channel_errors = {}
    for channel in (('alpha', 'beta', 'total', 'spin') if unrestricted else ('total',)):
        alpha, beta = np.array(ref['density_alpha']), np.array(ref['density_beta'])
        expected = dict(alpha=alpha, beta=beta, total=alpha+beta, spin=alpha-beta)[channel]
        actual = [w.density_value(wf, 'density-' + channel if unrestricted else 'density',
                                  w._amplitudes(wf, geometry, *point)) for point in ref['points_bohr']]
        channel_errors[channel] = metric(actual, expected, 2e-6, 2e-8)
    channel_errors['mayer'] = metric(bond_orders(source, folder/'overlap.txt'), ref['mayer'], 2e-6, 2e-8)
    from test_reference_molecules import primitive_overlap
    coefficients = np.array(wf.coefficients).reshape(-1, wf.nprim)
    norms = np.diag(coefficients @ primitive_overlap(wf) @ coefficients.T)
    channel_errors['orbital_norms'] = metric(norms, np.ones_like(norms), 0, 1e-6)
    channel_errors['all_space_electrons'] = metric([norms @ np.array(wf.occupations)], [ref['electrons']], 0, 1e-5)
    orbital = coefficients[ref['orbital']-1]
    squared = [(orbital @ w._amplitudes(wf, geometry, *point)['value'])**2 for point in ref['points_bohr']]
    channel_errors['homo_squared'] = metric(squared, ref['orbital_squared'], 2e-6, 2e-8)
    report['independent_references'][case] = dict(method=ref['method'], basis=ref['basis'],
        electrons=ref['electrons'], checks=channel_errors,
        all_space_quadrature_electrons=ref['quadrature_electron_count'],
        coarse_grid_integral=ref['grid']['density_integral'],
        warning='The coarse cube sum is not a converged all-space electron integral.')

    if scalar_baseline:
        job = 'density-total' if unrestricted else 'density'
        times, arrays = {}, {}
        for engine in ('numpy', 'scalar'):
            samples = []
            for trial in range(repeats + 1):
                start = time.perf_counter()
                arrays[engine] = w.evaluate_grid(wf, job, 2, python, engine=engine)
                if trial:
                    samples.append(time.perf_counter() - start)
            times[engine] = statistics.median(samples)
        report['python_compute_only'][case] = dict(median_seconds=times,
            scalar_over_numpy=times['scalar']/times['numpy'],
            accuracy=metric(arrays['numpy'], arrays['scalar'], 2e-13, 1e-13))


def synthetic_orbitals(report, reference, repeats):
    from test_cpp_parity import CppParity
    fixture = CppParity('test_natural_orbitals_and_differences')
    fixture.setUp()
    try:
        jobs = [('no', 'no'), ('ndo', 'ndo'), ('no-rho', 'no'), ('ndo-rho', 'ndo'),
                ('no-u', 'no'), ('ndo-u', 'ndo'), ('nto', 'nto'), ('nto-tdm', 'nto'), ('nto-u', 'nto')]
        for cppjob, command in jobs:
            output = fixture.py
            for directory in (fixture.py, fixture.cpp):
                for path in directory.glob(f'*-{command.upper()}-*'):
                    path.unlink()
            options = ['--overlap', output/'overlap.txt']
            if command in ('no', 'ndo'):
                options += ['--mode', 'unrestricted' if cppjob.endswith('-u') else 'rho' if cppjob.endswith('-rho') else 'ci']
            elif cppjob == 'nto':
                options = ['--source', 'cis', '--x-plus-y', output/'pxpy-rt1-a.txt',
                           '--x-minus-y', output/'pxny-rt1-a.txt']
            else:
                options += ['--source', 'unrestricted' if cppjob.endswith('-u') else 'tdm']
            def check():
                fixture.compare_orbitals(command.upper())
                a = w.Wfx(next(fixture.cpp.glob(f'*-{command.upper()}-fchk2wfx.wfx')))
                b = w.Wfx(next(output.glob(f'*-{command.upper()}-fchk2wfx.wfx')))
                ac = np.array(a.coefficients).reshape(-1, a.nprim)
                bc = np.array(b.coefficients).reshape(-1, b.nprim)
                if command != 'nto':
                    bc *= np.where(np.sum(ac*bc, axis=1) < 0, -1, 1)[:, None]
                result = metric(ac, bc, 2e-7, 2e-8)
                result['occupation_max_abs_error'] = metric(a.occupations, b.occupations, 2e-7, 2e-8)['max_abs_error']
                result['eigenvector_rotation_check'] = 'passed (C++ text precision; NO/NDO row signs aligned)'
                return result
            comparison(report, 'synthetic', cppjob, cli(command, fixture.source, '-o', output, *options),
                       [reference, cppjob, fixture.source, fixture.cpp, fixture.log], repeats, check)
    finally:
        fixture.doCleanups()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cpp-reference', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--cases', nargs='+', choices=('h2', 'water', 'oh'), default=['h2', 'water', 'oh'])
    parser.add_argument('--scalar-baseline', action='store_true')
    args = parser.parse_args()
    if args.repeats < 1 or not args.cpp_reference.is_file():
        parser.error('A built C++ reference and positive repeat count are required.')
    reference = args.cpp_reference.resolve()
    os.environ['GPVIEW_CPP_REFERENCE'] = str(reference)
    os.environ['PYTHONPATH'] = str(ROOT) + os.pathsep + os.environ.get('PYTHONPATH', '')
    args.output.mkdir(parents=True, exist_ok=True)
    manifest_path = reference.with_suffix('.build-info.json')
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    executable_hash = hashlib.sha256(reference.read_bytes()).hexdigest()
    if manifest and manifest['executable_sha256'] != executable_hash:
        raise ValueError('C++ executable does not match its build manifest')
    data_manifest_path = ROOT/'gpview/reference_data/manifest.json'
    data_manifest = json.loads(data_manifest_path.read_text())
    for name, expected in data_manifest['files'].items():
        if hashlib.sha256((data_manifest_path.parent/name).read_bytes()).hexdigest() != expected:
            raise ValueError(f'Independent reference fixture hash mismatch: {name}')
    cpu = platform.processor()
    if Path('/proc/cpuinfo').exists():
        cpu = next((line.split(':',1)[1].strip() for line in Path('/proc/cpuinfo').read_text().splitlines()
                    if line.startswith('model name')), cpu)
    report = dict(schema_version=1, timestamp_utc=datetime.now(timezone.utc).isoformat(),
        python_source_commit=subprocess.check_output(['git', '-C', ROOT, 'rev-parse', 'HEAD'], text=True).strip(),
        environment=dict(python=sys.version, platform=platform.platform(), cpu=cpu, logical_cpus=os.cpu_count(),
                         numpy=np.__version__, scipy=scipy.__version__,
                         threads={name: os.environ[name] for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')}),
        timing_scope='Warm-cache end-to-end subprocess wall time, including startup, parsing, calculation and output I/O; one warm-up then alternating engine order over repeated trials. Python compute-only timings are reported separately.',
        cpp_reference=dict(executable_sha256=executable_hash, build=manifest),
        independent_fixture_manifest=data_manifest,
        limitations=['Small STO-3G ground-state molecules and synthetic excited-state matrices.',
                     'Legacy-compatible gradient norms and spin/NTO conventions are not independent physical validation.',
                     'SCF energies are input metadata; GPView does not solve SCF.',
                     'No spherical-shell, ROHF, large-system, or degenerate-subspace validation is implied.'],
        comparisons=[], independent_references={}, python_compute_only={})
    build = ROOT/'build'; build.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='benchmark-', dir=build) as temporary:
        for case in args.cases:
            real_case(report, case, Path(temporary), reference, args.repeats, args.scalar_baseline)
        synthetic_orbitals(report, reference, args.repeats)
    from test_cpp_parity import CppParity
    with (args.output/'cpp-parity.log').open('w') as log:
        result = unittest.TextTestRunner(stream=log, verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(CppParity))
    report['cpp_parity'] = dict(tests=result.testsRun, failures=len(result.failures), errors=len(result.errors),
                                skipped=len(result.skipped), passed=result.wasSuccessful() and not result.skipped)
    report['status'] = 'passed' if (report['cpp_parity']['passed']
        and all(r['accuracy']['passed'] for r in report['comparisons'])
        and all(m['passed'] for case in report['independent_references'].values() for m in case['checks'].values())
        and all(r['accuracy']['passed'] for r in report['python_compute_only'].values())) else 'failed'
    (args.output/'results.json').write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')
    with (args.output/'timings.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['case','job','python_median_s','cpp_median_s','python_over_cpp','max_abs_error','normalized_error','passed'])
        for r in report['comparisons']:
            writer.writerow([r['case'],r['job'],r['python']['median_seconds'],r['cpp']['median_seconds'],
                             r['python_over_cpp'],r['accuracy']['max_abs_error'],r['accuracy']['normalized_error'],r['accuracy']['passed']])
    print(f'Result: {report["status"]}; reports: {args.output}', flush=True)
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
