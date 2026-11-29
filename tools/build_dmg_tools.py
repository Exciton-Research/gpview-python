"""Build checksum-pinned HFS+/UDIF utilities for local Linux DMG packaging."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tarfile

from package_desktop import PACKAGING, ROOT, download


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work', type=Path, default=ROOT/'build/dmg-tools')
    parser.add_argument('--archive', type=Path, help='Reuse an already downloaded, checksum-verified source archive')
    parser.add_argument('--include-dir', type=Path, action='append', default=[])
    parser.add_argument('--zlib-library', default='libz.so.1')
    args = parser.parse_args()
    work = args.work.resolve(); work.mkdir(parents=True, exist_ok=True)
    lock = json.loads((PACKAGING/'dmg-tools-lock.json').read_text())
    archive = work/'source.tar.gz'
    if args.archive:
        shutil.copy2(args.archive, archive)
    download(lock['url'], archive, lock['sha256'])
    extracted = work/'source'
    if extracted.exists():
        shutil.rmtree(extracted)
    with tarfile.open(archive) as source:
        source.extractall(extracted, filter='data')
    source = next(extracted.iterdir())
    subprocess.run(['patch', '-p1', '-d', str(source), '-i',
                    str(PACKAGING/'libdmg-hfsplus.patch')], check=True)
    common = [source/'common/abstractfile.c']
    hfs = [source/'hfs'/name for name in
           'btree.c catalog.c extents.c fastunicodecompare.c flatfile.c hfslib.c rawfile.c utility.c volume.c'.split()]
    flags = ['gcc', '-std=gnu99', '-O2', '-I'+str(source/'includes')]
    flags += ['-I'+str(p.resolve()) for p in args.include_dir]
    with (work/'build.log').open('w') as log:
        subprocess.run([*flags, *map(str, common+hfs+[source/'hfs/hfs.c']),
                        '-o', str(work/'hfsplus')], check=True, stdout=log, stderr=subprocess.STDOUT)
        dmg = [source/'dmg'/name for name in
               'adc.c base64.c checksum.c dmgfile.c dmglib.c filevault.c io.c partition.c resources.c udif.c dmg.c'.split()]
        subprocess.run([*flags, *map(str, common+hfs+dmg), '-l:'+args.zlib_library,
                        '-o', str(work/'dmg')], check=True, stdout=log, stderr=subprocess.STDOUT)
    print(f'Built {work / "hfsplus"} and {work / "dmg"}')


if __name__ == '__main__':
    main()
