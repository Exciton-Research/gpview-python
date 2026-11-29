"""Check a cross-assembled DMG without claiming macOS runtime validation."""
import argparse
import hashlib
import json
from pathlib import Path
import os
import plistlib
import struct
import subprocess


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def inventory(root):
    result = {}
    for path in root.rglob('*'):
        name = path.relative_to(root).as_posix()
        if path.is_symlink():
            result[name] = ['symlink', os.readlink(path)]
        elif path.is_file():
            result[name] = ['file', digest(path), path.stat().st_mode & 0o777]
    return result


def macho(path, cpu):
    """Read the selected architecture's load commands, including minimum OS."""
    with path.open('rb') as stream:
        magic = stream.read(4)
        offset = 0
        if magic == b'\xca\xfe\xba\xbe':
            count = struct.unpack('>I', stream.read(4))[0]
            entries = [struct.unpack('>IIIII', stream.read(20)) for _ in range(count)]
            matches = [entry for entry in entries if entry[0] == cpu]
            if not matches:
                raise ValueError(f'Architecture missing from {path}')
            offset = matches[0][2]
            stream.seek(offset); magic = stream.read(4)
        if magic not in (b'\xcf\xfa\xed\xfe', b'\xce\xfa\xed\xfe'):
            return None
        actual, subtype, kind, commands, size, flags = struct.unpack('<6I', stream.read(24))
        if actual != cpu:
            raise ValueError(f'Wrong Mach-O architecture in {path}: {actual:#x}')
        if magic == b'\xcf\xfa\xed\xfe':
            stream.read(4)
        minimum = (0, 0, 0)
        for _ in range(commands):
            command, length = struct.unpack('<II', stream.read(8))
            body = stream.read(length-8)
            if command == 0x32:
                platform, version = struct.unpack('<II', body[:8])
                if platform == 1:
                    minimum = max(minimum, (version >> 16, version >> 8 & 255, version & 255))
            elif command == 0x24:
                version = struct.unpack('<I', body[:4])[0]
                minimum = max(minimum, (version >> 16, version >> 8 & 255, version & 255))
            if command & 0x7fffffff in (0xc, 0x18, 0x1f, 0x20, 0x23):
                start = struct.unpack('<I', body[:4])[0]-8
                dependency = body[start:].split(b'\0', 1)[0].decode()
                if dependency.startswith('/') and not dependency.startswith(('/usr/lib/', '/System/Library/')):
                    raise ValueError(f'Non-system absolute dependency in {path}: {dependency}')
        return minimum


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('--expected', type=Path, required=True, help='Original disk staging tree')
    parser.add_argument('--work', type=Path, required=True, help='New output directory')
    parser.add_argument('--arch', choices=('arm64', 'x86_64'), required=True)
    parser.add_argument('--dmg-tool', type=Path, required=True)
    parser.add_argument('--hfsplus', type=Path, required=True)
    parser.add_argument('--fsck', type=Path, required=True)
    args = parser.parse_args()
    args.work = args.work.resolve(); args.work.mkdir(parents=True, exist_ok=True)
    with args.image.open('rb') as stream:
        stream.seek(-512, 2)
        if stream.read(4) != b'koly':
            parser.error('Image does not have a UDIF trailer')
    raw = args.work/'volume.hfs'
    extracted = args.work/'extracted'; extracted.mkdir(exist_ok=True)
    with (args.work/'filesystem.log').open('w') as log:
        for command in ([args.dmg_tool, 'extract', args.image, raw],
                        [args.fsck, '-n', raw], [args.hfsplus, raw, 'extractall', '/', extracted]):
            subprocess.run(list(map(str, command)), stdout=log, stderr=subprocess.STDOUT, check=True)
    expected, actual = inventory(args.expected), inventory(extracted)
    if expected != actual:
        missing = sorted(set(expected)-set(actual))
        extra = sorted(set(actual)-set(expected))
        changed = [p for p in expected.keys() & actual.keys() if expected[p] != actual[p]]
        raise ValueError(f'DMG contents differ: missing={missing[:5]}, extra={extra[:5]}, changed={changed[:5]}')
    app = extracted/'GPView Python.app'
    info = plistlib.loads((app/'Contents/Info.plist').read_bytes())
    if not os.access(app/'Contents/MacOS'/info['CFBundleExecutable'], os.X_OK):
        raise ValueError('App launcher is not executable')
    cpu = 0x0100000c if args.arch == 'arm64' else 0x01000007
    minima = []
    for path in app.rglob('*'):
        if path.is_file() and not path.is_symlink():
            minimum = macho(path, cpu)
            if minimum is not None:
                minima.append(minimum)
    if not minima or max(minima) > (14, 0, 0):
        raise ValueError(f'Invalid architecture/minimum OS: {max(minima, default=None)}')
    report = {'status': 'structure-passed-runtime-unverified', 'architecture': args.arch,
              'image_sha256': digest(args.image), 'udif_trailer': True, 'filesystem_check': 'passed',
              'round_trip_files': len(actual), 'symlinks': sum(v[0] == 'symlink' for v in actual.values()),
              'mach_o_files': len(minima), 'maximum_binary_minimum_macos': '.'.join(map(str, max(minima))),
              'native_runtime_tested': False, 'developer_id_signed': False, 'notarized': False,
              'note': 'Image structure, bytes, modes, links and Mach-O headers checked on Linux; macOS launch/render tests remain required.'}
    (args.work/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
