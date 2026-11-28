"""Launch the optional Qt/VTK Python desktop."""
import argparse
from pathlib import Path
import sys


def main(argv=None):
    parser = argparse.ArgumentParser(prog='gpview-gui', description=__doc__)
    parser.add_argument('path', nargs='?', type=Path, help='molecule, wavefunction, cube, or matrix')
    parser.add_argument('--smoke-test', type=Path, metavar='PNG', help='capture the desktop and exit')
    args = parser.parse_args(argv)
    try:
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
        from .qt_window import MainWindow
    except ImportError as exc:
        parser.error(f'Install gpview[desktop] for the Qt/VTK desktop: {exc}')
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName('GPView Python')
    app.setOrganizationName('GPView')
    app.setStyle('Fusion')
    window = MainWindow()
    window.show()
    result = [0]

    def start():
        try:
            path = args.path or Path(__file__).with_name('reference_data')/'water/wavefunction.fchk'
            window.load_path(path)
            if args.smoke_test:
                QTimer.singleShot(500, capture)
        except Exception as exc:
            if args.smoke_test:
                print(str(exc), file=sys.stderr)
                result[0] = 1
                window.close()
            else:
                window.show_error(str(exc))

    def capture():
        try:
            args.smoke_test.parent.mkdir(parents=True, exist_ok=True)
            window.scene.image().save(args.smoke_test.with_name(args.smoke_test.stem + '-viewport.png'))
            if not app.primaryScreen().grabWindow(window.winId()).save(str(args.smoke_test)):
                raise RuntimeError('Could not save the desktop screenshot')
            print(f'Qt/VTK desktop render passed: {args.smoke_test}', flush=True)
        except Exception as exc:
            print(str(exc), file=sys.stderr)
            result[0] = 1
        finally:
            window.close()

    QTimer.singleShot(0, start)
    app.exec()
    return result[0]


if __name__ == '__main__':
    raise SystemExit(main())
