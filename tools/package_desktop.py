"""Build local desktop packages using checksum-pinned portable CPython and wheels.

No CI, GitHub workflows, system Python installation, or C++ GPView is used.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import plistlib
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT/'packaging'
LOCK = json.loads((PACKAGING/'python-lock.json').read_text())


def run(*command, **kwargs):
    subprocess.run(list(map(str, command)), check=True, **kwargs)


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            digest.update(block)
    return digest.hexdigest()


def download(url, destination, expected):
    if destination.is_file() and sha256(destination) == expected:
        return
    temporary = destination.with_suffix(destination.suffix+'.part')
    with urllib.request.urlopen(url, timeout=120) as response, temporary.open('wb') as stream:
        shutil.copyfileobj(response, stream)
    if sha256(temporary) != expected:
        temporary.unlink()
        raise RuntimeError(f'Download checksum mismatch: {url}')
    temporary.replace(destination)


def install_wheel(wheel, site, prefix, windows):
    """Apply wheel .data layout without running target-platform Python."""
    with zipfile.ZipFile(wheel) as archive:
        for member in archive.infolist():
            parts = PurePosixPath(member.filename).parts
            if not parts or '..' in parts or PurePosixPath(member.filename).is_absolute():
                raise ValueError(f'Unsafe wheel member: {member.filename}')
            destination = site.joinpath(*parts)
            if parts[0].endswith('.data'):
                if len(parts) == 1 and member.is_dir():
                    continue
                bases = {'purelib': site, 'platlib': site, 'data': prefix,
                         'scripts': prefix/('Scripts' if windows else 'bin'), 'headers': prefix/'include'}
                destination = bases[parts[1]].joinpath(*parts[2:])
            if not destination.resolve().is_relative_to(prefix.resolve()):
                raise ValueError(f'Wheel member escapes Python prefix: {member.filename}')
            if member.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            mode = member.external_attr >> 16
            if stat.S_ISLNK(mode):
                target = archive.read(member).decode()
                if not (destination.parent/target).resolve().is_relative_to(prefix.resolve()):
                    raise ValueError(f'Unsafe wheel link: {member.filename}')
                destination.symlink_to(target)
            else:
                with archive.open(member) as source, destination.open('wb') as output:
                    shutil.copyfileobj(source, output)
                if mode & 0o111:
                    destination.chmod(0o755)


def stage(args, target):
    specification = LOCK['targets'][target]
    python_version = specification.get('python_version', LOCK['python_version'])
    python_minor = '.'.join(python_version.split('.')[:2])
    work = args.work/target
    work.mkdir(parents=True, exist_ok=True)
    wheels = work/'wheels'; wheels.mkdir(exist_ok=True)
    archive = args.work/Path(specification['url']).name
    print(f'{target}: downloading pinned runtime and wheels', flush=True)
    download(specification['url'], archive, specification['sha256'])
    pip = [sys.executable, str(args.pip)] if args.pip else [sys.executable, '-m', 'pip']
    platforms = [specification['wheel_platform']]
    if target.startswith('linux'):
        platforms += [f'manylinux_2_{minor}_x86_64' for minor in range(33, 16, -1)]
        platforms += ['manylinux2014_x86_64', 'manylinux2010_x86_64']
    requirements = PACKAGING/specification.get('requirements', 'desktop-requirements.txt')
    wheel_lock = PACKAGING/'wheel-lock.json'
    locked = wheel_lock.is_file() and not args.refresh_wheel_lock
    if locked:
        entries = json.loads(wheel_lock.read_text())[target]
        requirements = work/'locked-requirements.txt'
        lines = [f'{entry["requirement"]} --hash=sha256:{entry["sha256"]}' for entry in entries]
        lines.append(f'gpview[desktop] @ {args.wheel.as_uri()} --hash=sha256:{sha256(args.wheel)}')
        requirements.write_text('\n'.join(lines)+'\n')
    command = [*pip, 'download', '--only-binary=:all:', '--python-version', python_minor,
               '--implementation', 'cp', '--abi', 'cp'+python_minor.replace('.', ''), '--dest', wheels, '-r', requirements]
    command += ['--require-hashes'] if locked else [str(args.wheel)+'[desktop]']
    for platform in platforms:
        command += ['--platform', platform]
    temporary = work/'tmp'; temporary.mkdir(exist_ok=True)
    env = os.environ.copy()
    env.update(TMPDIR=str(temporary), PIP_CACHE_DIR=str(args.work/'pip-cache'))
    with (work/'download.log').open('w') as log:
        run(*command, stdout=log, stderr=subprocess.STDOUT, env=env)
    wheel_hashes = {p.name: sha256(p) for p in sorted(wheels.glob('*.whl'))}
    payload = work/'payload'
    marker = work/'installed-wheels.json'
    signature = {'runtime': specification['sha256'], 'wheels': wheel_hashes}
    if not marker.exists() or json.loads(marker.read_text()) != signature:
        if payload.exists():
            shutil.rmtree(payload)
        payload.mkdir()
        with tarfile.open(archive) as source:
            source.extractall(payload, filter='data')
        prefix = payload/'python'
        windows = target.startswith('windows')
        site = prefix/('Lib/site-packages' if windows else f'lib/python{python_minor}/site-packages')
        site.mkdir(parents=True, exist_ok=True)
        for wheel in sorted(wheels.glob('*.whl')):
            install_wheel(wheel, site, prefix, windows)
        marker.write_text(json.dumps(signature, indent=2)+'\n')
    shutil.copy2(PACKAGING/'launch.py', payload/'launch.py')
    if target.startswith('macos'):
        # GPView does not use Qt SQL. These optional vendor drivers expect
        # database client libraries outside the application bundle.
        drivers = payload/f'python/lib/python{python_minor}/site-packages/PySide6/Qt/plugins/sqldrivers'
        if drivers.exists():
            shutil.rmtree(drivers)
    for icon in (PACKAGING/'icons').iterdir():
        shutil.copy2(icon, payload/icon.name)
    (payload/'GPView').write_text('#!/bin/sh\nset -eu\n'
        'HERE="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"\n'
        'if [ -d "$HERE/native" ]; then\n'
        '  export LD_LIBRARY_PATH="$HERE/native${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"\n'
        '  export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-xcb}"\nfi\n'
        'exec "$HERE/python/bin/python3" -I "$HERE/launch.py" "$@"\n')
    (payload/'GPView').chmod(0o755)
    (payload/'GPView.cmd').write_text('@echo off\r\n"%~dp0python\\python.exe" -I "%~dp0launch.py" %*\r\n')
    with zipfile.ZipFile(args.wheel) as wheel:
        metadata = next(p for p in wheel.namelist() if p.endswith('.dist-info/METADATA'))
        version = re.search(r'^Version: (.+)$', wheel.read(metadata).decode(), re.M)[1]
    source = subprocess.check_output(['git', '-C', ROOT, 'rev-parse', 'HEAD'], text=True).strip()
    import email.parser
    versions = {}
    for path in wheels.glob('*.whl'):
        with zipfile.ZipFile(path) as distribution:
            name = next(p for p in distribution.namelist() if p.endswith('.dist-info/METADATA'))
            meta = email.parser.Parser().parsestr(distribution.read(name).decode())
            versions[meta['Name'].lower().replace('_', '-')] = meta['Version']
    manifest = {'application': 'GPView Python', 'version': version, 'target': target,
                'application_commit': source, 'python': python_version,
                'python_source': specification, 'wheels': wheel_hashes,
                'qt': versions['pyside6-essentials'], 'vtk': versions['vtk'], 'runtime_verification': 'not yet run',
                'signing': 'unsigned development build'}
    (payload/'build-info.json').write_text(json.dumps(manifest, indent=2)+'\n')
    (payload/'THIRD-PARTY.txt').write_text(
        'GPView Python ships a private CPython runtime and published Python wheels.\n'
        'Upstream Python: https://github.com/astral-sh/python-build-standalone\n'
        'Python license texts are retained in the runtime. Wheel license texts and\n'
        'copyright notices are retained in each *.dist-info directory and package.\n'
        'Qt/PySide: https://www.qt.io/qt-for-python and https://code.qt.io/\n'
        'VTK: https://vtk.org/ ; NumPy: https://numpy.org/ ; SciPy: https://scipy.org/\n'
        'Shared libraries remain separate files and can be replaced.\n'
        'See build-info.json for exact versions, source URLs and SHA-256 values.\n')
    print(f'{target}: staged {len(wheel_hashes)} wheels with CPython {python_version}', flush=True)
    return payload, version, manifest


def copy_tree(source, destination):
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination, symlinks=True, copy_function=os.link)


def linux_libraries(payload, directories):
    native = payload/'native'
    if native.exists():
        shutil.rmtree(native)
    native.mkdir()
    site = payload/'python/lib/python3.14/site-packages'
    env = os.environ.copy()
    paths = [site/'PySide6/Qt/lib', payload/'python/lib', *directories]
    env['LD_LIBRARY_PATH'] = ':'.join(map(str, paths))
    probes = [*site.glob('PySide6/Qt/plugins/platforms/libqxcb.so'),
              *site.glob('PySide6/Qt/plugins/platforms/libqwayland*.so'),
              *site.glob('PySide6/Qt/lib/libQt6Gui.so.6'),
              *site.glob('vtkmodules/libvtkRenderingOpenGL2*.so*')]
    excluded = re.compile(r'^(ld-linux|lib(c|m|pthread|dl|rt|util)\.so|lib(GL|GLX|OpenGL|EGL|GLdispatch|drm|gbm)[-.])')
    for probe in probes:
        result = subprocess.run(['ldd', str(probe)], capture_output=True, text=True, env=env, check=True)
        missing = [line.strip() for line in result.stdout.splitlines() if 'not found' in line]
        if missing:
            raise RuntimeError(f'Missing Linux build libraries for {probe}: {missing}')
        for name, source in re.findall(r'^\s*(\S+) => (/\S+)', result.stdout, re.M):
            path = Path(source)
            if not path.resolve().is_relative_to(payload.resolve()) and not excluded.match(name):
                shutil.copy2(path, native/name)
    notices = payload/'native-notices'
    notices.mkdir(exist_ok=True)
    roots = set()
    for directory in directories:
        for parent in directory.parents:
            if parent.name == 'usr':
                roots.add(parent/'share/doc')
                break
    # Retain the copyright notices supplied with the native build inputs.
    # This collection can also include unused build-tool notices; the JSON
    # inventory identifies the shared libraries actually redistributed.
    for index, docs in enumerate(sorted(roots)):
        for copyright in docs.glob('*/copyright'):
            destination = notices/f'build-input-{index}'/copyright.parent.name/'copyright'
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(copyright, destination)
    names = [p.name for p in native.iterdir()]
    owners = subprocess.run(['dpkg-query', '-S', *['*/'+name for name in names]],
                            capture_output=True, text=True)
    for line in owners.stdout.splitlines():
        package = line.split(': ', 1)[0].split(':', 1)[0]
        copyright = Path('/usr/share/doc')/package/'copyright'
        if copyright.is_file():
            destination = notices/'host-inputs'/package/'copyright'
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(copyright, destination)
    common = Path('/usr/share/common-licenses')
    if common.exists():
        shutil.copytree(common, notices/'common-licenses', dirs_exist_ok=True)
    (notices/'redistributed-libraries.json').write_text(json.dumps(
        {p.name: sha256(p) for p in sorted(native.iterdir())}, indent=2)+'\n')
    highest = (2, 17)
    for path in payload.rglob('*'):
        if path.is_file() and not path.is_symlink():
            with path.open('rb') as stream:
                if stream.read(4) != b'\x7fELF':
                    continue
                tail = b''
                for block in iter(lambda: stream.read(1024*1024), b''):
                    data = tail+block
                    for major, minor in re.findall(rb'GLIBC_(\d+)\.(\d+)', data):
                        highest = max(highest, (int(major), int(minor)))
                    tail = data[-40:]
    return '.'.join(map(str, highest))


def package_linux(args, payload, version, manifest):
    manifest['minimum_glibc'] = linux_libraries(payload, args.linux_library_dir)
    (payload/'build-info.json').write_text(json.dumps(manifest, indent=2)+'\n')
    stem = f'GPView-Python-{version}-linux-x86_64'
    archive = args.output/(stem+'.tar.gz')
    with tarfile.open(archive, 'w:gz', compresslevel=6) as output:
        output.add(payload, arcname=stem)
    package = args.work/'linux-x86_64/debian'
    copy_tree(payload, package/'opt/gpview-python')
    (package/'DEBIAN').mkdir(exist_ok=True)
    (package/'DEBIAN/control').write_text(
        f'Package: gpview-python\nVersion: {version}\nSection: science\nPriority: optional\n'
        f'Architecture: amd64\nMaintainer: GPView\nDepends: libc6 (>= {manifest["minimum_glibc"]}), libgl1, libegl1, libopengl0, fontconfig, fonts-dejavu-core\n'
        'Description: GPView Python Qt and VTK wavefunction desktop\n'
        ' Includes a private Python runtime, NumPy, SciPy, Qt and VTK.\n')
    desktop = package/'usr/share/applications/gpview-python.desktop'
    desktop.parent.mkdir(parents=True, exist_ok=True)
    desktop.write_text('[Desktop Entry]\nType=Application\nName=GPView Python\n'
        'Exec=/opt/gpview-python/GPView %f\nIcon=gpview-python\nTerminal=false\nCategories=Education;Science;Chemistry;\n')
    icon = package/'usr/share/icons/hicolor/256x256/apps/gpview-python.png'
    icon.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(PACKAGING/'icons/gpview.png', icon)
    run('dpkg-deb', '--root-owner-group', '--threads-max=2', '-Zzstd', '-z6', '--build', package, args.output/(stem+'.deb'))
    if args.appimage_tool:
        appdir = args.work/'linux-x86_64/GPView.AppDir'
        copy_tree(payload, appdir/'usr/lib/gpview-python')
        shutil.copy2(desktop, appdir/'gpview-python.desktop')
        text = (appdir/'gpview-python.desktop').read_text().replace('Exec=/opt/gpview-python/GPView %f', 'Exec=GPView %f')
        (appdir/'gpview-python.desktop').write_text(text)
        shutil.copy2(PACKAGING/'icons/gpview.png', appdir/'gpview-python.png')
        launcher = appdir/'AppRun'
        launcher.write_text('#!/bin/sh\nHERE="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"\nexec "$HERE/usr/lib/gpview-python/GPView" "$@"\n')
        launcher.chmod(0o755)
        env = os.environ.copy()
        env.update(ARCH='x86_64', APPIMAGE_EXTRACT_AND_RUN='1', LDAI_OUTPUT=str(args.output/(stem+'.AppImage')),
                   LDAI_COMP='zstd', LDAI_VERSION=version, TMPDIR=str(args.work/'linux-x86_64/tmp'))
        run(args.appimage_tool, '--appdir', appdir, env=env, cwd=args.work/'linux-x86_64')


def package_windows(args, payload, version, manifest):
    if not args.makensis:
        raise RuntimeError('Supply --makensis to build the Windows installer')
    stem = f'GPView-Python-{version}-windows-x86_64'
    from prepare_windows_payload import prepare
    work = args.work/'windows-x86_64'
    uninstall_script = work/'uninstall-files.nsh'
    payload = prepare(payload, work/'release-payload', uninstall_script)
    # Keep the input recipe unchanged while a long-running compiler reads it.
    recipe = work/'windows.nsi'
    shutil.copy2(PACKAGING/'windows.nsi', recipe)
    manifest.update(json.loads((payload/'build-info.json').read_text()))
    env = os.environ.copy()
    env.update(TEMP=str(args.work/'tmp'), TMP=str(args.work/'tmp'))
    if args.nsis_dir:
        env['NSISDIR'] = str(args.nsis_dir)
    compiler = [args.makensis, '-V2', f'-DVERSION={version}', f'-DPAYLOAD={payload}',
        f'-DUNINSTALL_FILES={uninstall_script}',
        f'-DOUTPUT={args.output/(stem+"-setup.exe")}', f'-DICON={PACKAGING/"icons/gpview.ico"}',
        recipe]
    if args.nsis_proot:
        env['PROOT_NO_SECCOMP'] = '1'
        compiler = [args.nsis_proot, '-b', str(args.work/'tmp')+':/tmp', *compiler]
    run(*compiler, env=env)


def package_macos(args, target, payload, version, manifest):
    work = args.work/target
    stage = work/'disk'
    app = stage/'GPView Python.app'
    copy_tree(payload, app/'Contents/Resources/gpview')
    executable = app/'Contents/MacOS/GPView'
    executable.parent.mkdir(parents=True, exist_ok=True)
    executable.write_text('#!/bin/sh\nHERE="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"\n'
        'if [ "$#" -eq 0 ]; then\n'
        '  if [ -d "$HOME/Documents" ] && [ -w "$HOME/Documents" ]; then cd "$HOME/Documents"; else cd "$HOME"; fi\nfi\n'
        'exec "$HERE/../Resources/gpview/GPView" "$@"\n')
    executable.chmod(0o755)
    shutil.copy2(PACKAGING/'icons/gpview.icns', app/'Contents/Resources/gpview.icns')
    info = {'CFBundleName': 'GPView Python', 'CFBundleDisplayName': 'GPView Python',
            'CFBundleIdentifier': 'org.gpview.python', 'CFBundleExecutable': 'GPView',
            'CFBundlePackageType': 'APPL', 'CFBundleShortVersionString': version,
            'CFBundleVersion': version, 'CFBundleIconFile': 'gpview.icns',
            'LSMinimumSystemVersion': '14.0', 'NSHighResolutionCapable': True,
            'NSPrincipalClass': 'NSApplication'}
    with (app/'Contents/Info.plist').open('wb') as output:
        plistlib.dump(info, output)
    applications = stage/'Applications'
    if not applications.exists() and not applications.is_symlink():
        applications.symlink_to('/Applications')
    (stage/'READ ME.txt').write_text('GPView Python — unsigned development build\n\n'
        'Drag GPView Python.app to Applications, then open it from Finder.\n'
        'Python, Qt, VTK, NumPy and SciPy are included. macOS 14 or newer.\n'
        'This build is not Developer ID signed or notarized.\n'
        'A Linux build host cannot establish successful macOS execution.\n'
        'See the accompanying verification report for the checks actually run.\n')
    image = args.output/f'GPView-Python-{version}-{target}-unsigned.dmg'
    if sys.platform == 'darwin':
        run('hdiutil', 'create', '-volname', 'GPView Python', '-srcfolder', stage,
            '-format', 'UDZO', '-ov', image)
        run('hdiutil', 'verify', image)
    else:
        if not all((args.mkfs_hfs, args.hfsplus, args.dmg_tool)):
            raise RuntimeError('On Linux, DMG creation needs --mkfs-hfs, --hfsplus and --dmg-tool')
        size = sum(p.stat().st_size for p in stage.rglob('*') if p.is_file() and not p.is_symlink())
        raw = work/'volume.hfs'
        with raw.open('wb') as output:
            output.truncate(int(size*1.25)+128*1024*1024)
        run(args.mkfs_hfs, '-v', 'GPView Python', raw)
        run(args.hfsplus, raw, 'addall', stage)
        run(args.dmg_tool, 'build', raw, image)
    manifest = {**manifest, 'minimum_macos': '14.0', 'runtime_verification': 'requires macOS host'}
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', action='append', choices=[*LOCK['targets'], 'all'], required=True)
    parser.add_argument('--wheel', type=Path, required=True)
    parser.add_argument('--work', type=Path, default=ROOT/'build/standalone')
    parser.add_argument('--output', type=Path, default=ROOT/'dist/desktop')
    parser.add_argument('--pip', type=Path, help='Optional pip.pyz for build environments without pip')
    parser.add_argument('--stage-only', action='store_true')
    parser.add_argument('--refresh-wheel-lock', action='store_true', help='Resolve pinned versions and explicitly refresh platform wheel hashes')
    parser.add_argument('--jobs', type=int, default=1)
    parser.add_argument('--linux-library-dir', type=Path, action='append', default=[])
    parser.add_argument('--appimage-tool', type=Path, help='linuxdeploy-plugin-appimage executable')
    parser.add_argument('--makensis', type=Path)
    parser.add_argument('--nsis-dir', type=Path)
    parser.add_argument('--nsis-proot', type=Path, help='Optional PRoot to redirect NSIS anonymous /tmp files on constrained Linux hosts')
    parser.add_argument('--mkfs-hfs', type=Path)
    parser.add_argument('--hfsplus', type=Path)
    parser.add_argument('--dmg-tool', type=Path)
    args = parser.parse_args()
    args.linux_library_dir = [p.resolve() for p in args.linux_library_dir]
    for name in ('wheel', 'work', 'output', 'pip', 'appimage_tool', 'makensis', 'nsis_dir', 'nsis_proot', 'mkfs_hfs', 'hfsplus', 'dmg_tool'):
        value = getattr(args, name)
        if value is not None:
            setattr(args, name, value.resolve())
    args.work.mkdir(parents=True, exist_ok=True)
    args.output.mkdir(parents=True, exist_ok=True)
    temporary = args.work/'tmp'; temporary.mkdir(exist_ok=True)
    os.environ['TMPDIR'] = str(temporary)
    targets = list(LOCK['targets']) if 'all' in args.target else list(dict.fromkeys(args.target))
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        staged = list(pool.map(lambda target: stage(args, target), targets))
    if args.refresh_wheel_lock:
        import email.parser
        path = PACKAGING/'wheel-lock.json'
        locks = json.loads(path.read_text()) if path.exists() else {}
        for target in targets:
            entries = []
            for wheel in sorted((args.work/target/'wheels').glob('*.whl')):
                with zipfile.ZipFile(wheel) as archive:
                    name = next(n for n in archive.namelist() if n.endswith('.dist-info/METADATA'))
                    meta = email.parser.Parser().parsestr(archive.read(name).decode())
                if meta['Name'].lower() != 'gpview':
                    entries.append({'requirement': f'{meta["Name"]}=={meta["Version"]}',
                                    'filename': wheel.name, 'sha256': sha256(wheel)})
            locks[target] = entries
        path.write_text(json.dumps(locks, indent=2)+'\n')
    for target, (payload, version, manifest) in zip(targets, staged):
        if args.stage_only:
            continue
        if target.startswith('linux'):
            package_linux(args, payload, version, manifest)
        elif target.startswith('windows'):
            package_windows(args, payload, version, manifest)
        else:
            manifest = package_macos(args, target, payload, version, manifest)
        (args.output/f'GPView-Python-{version}-{target}.build-info.json').write_text(json.dumps(manifest, indent=2)+'\n')
    sums = [f'{sha256(p)}  {p.name}' for p in sorted(args.output.iterdir()) if p.is_file() and p.name != 'SHA256SUMS']
    (args.output/'SHA256SUMS').write_text('\n'.join(sums)+'\n')


if __name__ == '__main__':
    main()
