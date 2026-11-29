"""Run scientific and optional Qt checks using a packaged private interpreter."""
import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import sys
import unittest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tests', type=Path, required=True, help='tests directory from the matching source checkout')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--desktop', action='store_true', help='Requires a display; run real Qt/VTK integration tests')
    parser.add_argument('--cpp-reference', type=Path, help='Optional offline C++ reference executable')
    args = parser.parse_args()
    import gpview
    if not Path(gpview.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()):
        parser.error('GPView must be imported from this private Python runtime')
    patterns = ['test_analysis.py', 'test_batched_grid.py', 'test_reference_molecules.py',
                'test_workbench.py', 'test_runtime.py', 'test_visualization.py', 'test_measurements.py', 'test_cubeops.py', 'test_tasks.py']
    if args.desktop:
        os.environ['GPVIEW_QT_TESTS'] = '1'
        patterns.append('test_desktop.py')
    if args.cpp_reference:
        os.environ['GPVIEW_CPP_REFERENCE'] = str(args.cpp_reference.resolve())
        patterns.append('test_cpp_parity.py')
    suite = unittest.TestSuite()
    for pattern in patterns:
        suite.addTests(unittest.TestLoader().discover(str(args.tests.resolve()), pattern=pattern))
    if not suite.countTestCases():
        parser.error('No matching tests found')
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    report = {'status': 'passed' if result.wasSuccessful() and not result.skipped else 'failed',
              'tests': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
              'skipped': len(result.skipped), 'platform': sys.platform, 'python': sys.version,
              'prefix': sys.prefix, 'gpview_import': gpview.__file__, 'desktop_tested': args.desktop,
              'cpp_reference_tested': bool(args.cpp_reference),
              'versions': {name: importlib.metadata.version(name) for name in
                           ('gpview', 'numpy', 'scipy', 'PySide6-Essentials', 'vtk', 'matplotlib')},
              'error_details': [{'test': str(test), 'traceback': trace}
                                for test, trace in result.failures+result.errors]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2)+'\n')
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
