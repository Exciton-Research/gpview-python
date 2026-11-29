"""Prepare the application runtime and a file-specific Windows uninstall list."""
import argparse
import json
import os
from pathlib import Path
import shutil


def prepare(source, destination, uninstall_script):
    source, destination = source.resolve(), destination.resolve()
    if source == destination or source.is_relative_to(destination) or destination.is_relative_to(source):
        raise ValueError('The release snapshot must not contain or replace its input payload')
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination, symlinks=True, copy_function=os.link,
                    ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    site = destination/'python/Lib/site-packages'
    omitted = ['PySide6/include', 'PySide6/typesystems', 'PySide6/glue', 'PySide6/lib/cmake',
               'PySide6/qml', 'PySide6/Qt/qml', 'PySide6/Qt/mkspecs', 'PySide6/plugins/sqldrivers',
               'shiboken6/include', 'shiboken6/lib/cmake', 'pip']
    for name in omitted:
        path = site/name
        if path.exists():
            shutil.rmtree(path)
    for parent in ('numpy', 'scipy', 'matplotlib', 'fontTools'):
        for path in sorted((site/parent).rglob('tests'), reverse=True):
            if path.is_dir():
                shutil.rmtree(path)
    for path in site.glob('pip-*.dist-info'):
        shutil.rmtree(path)
    (destination/'GPView-Python.install-marker').write_text('GPView Python application directory\n')
    manifest_path = destination/'build-info.json'
    manifest = json.loads(manifest_path.read_text())
    manifest['omitted_development_assets'] = omitted + ['dependency test directories', '__pycache__', '*.pyc']
    manifest_path.unlink()  # Do not overwrite the hard-linked staging manifest.
    manifest_path.write_text(json.dumps(manifest, indent=2)+'\n')
    write_uninstall(destination, uninstall_script)
    return destination


def escape(path):
    return str(path).replace('/', '\\').replace('$', '$$').replace('"', '$\\"')


def write_uninstall(payload, destination):
    files = [p.relative_to(payload) for p in payload.rglob('*') if p.is_file() or p.is_symlink()]
    folders = {p.relative_to(payload) for p in payload.rglob('*') if p.is_dir() and not p.is_symlink()}
    caches = {p.parent/'__pycache__' for p in files if p.suffix == '.py'}
    lines = ['; Generated from the installed payload; preserve user-added files.']
    for path in sorted(files):
        lines += [f'SetFileAttributes "$INSTDIR\\{escape(path)}" NORMAL',
                  f'Delete "$INSTDIR\\{escape(path)}"']
    for path in sorted(caches):
        lines.append(f'Delete "$INSTDIR\\{escape(path)}\\*.pyc"')
    for path in sorted(folders | caches, key=lambda p: (len(p.parts), str(p)), reverse=True):
        lines.append(f'RMDir "$INSTDIR\\{escape(path)}"')
    lines += ['Delete "$INSTDIR\\Uninstall.exe"', 'RMDir "$INSTDIR"']
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text('\n'.join(lines)+'\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--destination', type=Path, required=True)
    parser.add_argument('--uninstall-script', type=Path, required=True)
    args = parser.parse_args()
    prepare(args.source, args.destination, args.uninstall_script)
    files = sum(p.is_file() for p in args.destination.rglob('*'))
    print(f'Prepared Windows runtime: {files} files, {args.destination}')


if __name__ == '__main__':
    main()
