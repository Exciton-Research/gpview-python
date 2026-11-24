"""Run both installed-wheel suites, with optional desktop visualization checks."""
import argparse
from pathlib import Path
import unittest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--core-tests", type=Path, required=True)
    p.add_argument("--agent-tests", type=Path, required=True)
    p.add_argument("--visualization", action="store_true")
    args = p.parse_args()
    suite = unittest.TestSuite()
    for directory in (args.core_tests, args.agent_tests):
        for path in sorted(directory.glob("test_*.py")):
            if path.name == "test_visualization.py" and not args.visualization:
                continue
            suite.addTests(unittest.TestLoader().discover(str(directory), pattern=path.name))
    if suite.countTestCases() == 0:
        p.error("no tests found")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)


if __name__ == "__main__":
    main()
