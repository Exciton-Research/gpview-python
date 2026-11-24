"""Read Cartesian geometries for the file types opened by GPVDisplayMolecule."""
from dataclasses import dataclass
from itertools import islice
from pathlib import Path
import re

import numpy as np
from vtkmodules.vtkDomainsChemistry import vtkPeriodicTable

from .constants import BOHR_TO_ANGSTROM as BOHR
ELEMENTS = vtkPeriodicTable()


def number(token):
    value = float(token.replace("D", "E").replace("d", "e"))
    if not np.isfinite(value):
        raise ValueError(f"non-finite number {token}")
    return value


def atomic_number(token):
    if token.isdecimal():
        z = int(token)
    else:
        match = re.fullmatch(r"([a-zA-Z]{1,2})\d*", token)
        z = ELEMENTS.GetAtomicNumber(match[1].capitalize()) if match else 0
    if not 1 <= z <= 118:
        raise ValueError(f"unknown atom {token!r}")
    return z


@dataclass
class Frame:
    numbers: tuple
    xyz: np.ndarray
    charges: tuple | None = None


def frame(rows, scale=1.0):
    if not rows or any(len(row) != 4 for row in rows):
        raise ValueError("expected atom and three Cartesian coordinates")
    return Frame(tuple(atomic_number(r[0]) for r in rows),
                 np.array([[number(v) for v in r[1:]] for r in rows]) * scale)


def xyz_frames(lines):
    frames = []
    i = 0
    while i < len(lines):
        if not lines[i].strip():
            i += 1
            continue
        count = int(lines[i])
        if count <= 0 or i + 2 + count > len(lines):
            raise ValueError("incomplete XYZ frame or invalid atom count")
        frames.append(frame([line.split()[:4] for line in lines[i+2:i+2+count]]))
        i += count + 2
    if not frames:
        raise ValueError("empty XYZ file")
    return frames


def log_frames(lines):
    # Gaussian often prints both orientations for one step. Match GPView's preference.
    preferred = "Input" if any(l.strip() == "Input orientation:" for l in lines) else "Standard"
    frames = []
    for i, line in enumerate(lines):
        if line.strip() == preferred + " orientation:":
            rows = []
            for j in range(i+5, len(lines)):
                atom = lines[j]
                if atom.strip().startswith("-----"):
                    break
                fields = atom.split()
                if len(fields) != 6:
                    raise ValueError("invalid Gaussian orientation row")
                rows.append([fields[1], *fields[3:]])
            frames.append(frame(rows))
        elif frames and re.fullmatch(r"Mulliken (?:atomic )?charges(?: and spin densities)?:", line.strip(), re.I):
            charges = []
            for atom in lines[i+2:i+2+len(frames[-1].numbers)]:
                fields = atom.split()
                if len(fields) < 3 or not fields[0].isdigit():
                    break
                charges.append(number(fields[2]))
            if len(charges) == len(frames[-1].numbers):
                frames[-1].charges = tuple(charges)
    if not frames:
        raise ValueError("no Gaussian input or standard orientation found")
    return frames


def wavefunction_frame(text, suffix):
    def section(label):
        if suffix == ".wfx":
            match = re.search(rf"<{label}>\s*(.*?)\s*</{label}>", text, re.S | re.I)
            if match:
                return match[1].split()
        else:
            match = re.search(rf"^{label}\s+[IR]\s+N=\s*(\d+)[ \t]*\r?$", text, re.M)
            if match:
                count = int(match[1])
                tokens = re.compile(r"\S+").finditer(text, match.end())
                values = [m[0] for m in islice(tokens, count)]
                if len(values) == count:
                    return values
        raise ValueError(f"missing or incomplete {label} section")

    if suffix == ".wfx":
        numbers, coords = section("Atomic Numbers"), section("Nuclear Cartesian Coordinates")
    else:
        numbers, coords = section("Atomic numbers"), section("Current cartesian coordinates")
    if len(coords) != 3 * len(numbers):
        raise ValueError("coordinate and atomic number counts differ")
    return frame([[z, *coords[3*i:3*i+3]] for i, z in enumerate(numbers)], BOHR)


def input_frame(text, suffix):
    lines = text.splitlines()
    scale = 1.0
    if suffix in (".gjf", ".com"):
        blocks = re.split(r"\n\s*\n", text.strip())
        if len(blocks) < 3 or not re.match(r"^\s*[+-]?\d+\s+\d+", blocks[2]):
            raise ValueError("missing Gaussian Cartesian geometry after title and charge")
        lines = blocks[2].splitlines()[1:]
        if re.search(r"\bunits\s*=\s*(?:au|bohr)\b", blocks[0], re.I):
            scale = BOHR
    elif suffix in (".gamin", ".inp", ".gukin", ".nw", ".qcin", ".mp"):
        blocks = {".gamin": (r"\$data", r"\$end"), ".inp": (r"\$data", r"\$end"),
                  ".qcin": (r"\$molecule", r"\$end"), ".mp": (r"geometry\s*=\s*\{", "}"),
                  ".nw": ("geometry", "end"), ".gukin": ("geometry", "end")}
        start, end = blocks[suffix]
        if suffix == ".mp":
            match = re.search(r"geometry\s*=\s*\{(.*?)\}", text, re.I | re.S)
        else:
            match = re.search(rf"^\s*{start}\b([^\n]*)\n(.*?)^\s*{end}\s*$",
                              text, re.I | re.M | re.S)
        if not match:
            raise ValueError("missing Cartesian geometry block")
        body = match[1] if suffix == ".mp" else match[2]
        lines = body.strip("\n").splitlines()
        if suffix in (".gamin", ".inp"):
            lines = lines[2:]
            if re.search(r"\bunits\s*=\s*bohr\b", text, re.I):
                scale = BOHR
        elif suffix == ".qcin":
            lines = lines[1:]
        elif suffix == ".mp" and lines and lines[0].strip().isdigit():
            lines = lines[2:]  # embedded XYZ count and comment
        elif suffix in (".nw", ".gukin") and re.search(r"\b(?:au|bohr|a\.u\.)", match[1], re.I):
            scale = BOHR
    elif suffix in (".mop", ".mopcrt", ".mpc"):
        lines = lines[3:]  # keywords, title, comment
    else:
        raise ValueError(f"unsupported molecular format {suffix}")
    rows = []
    for line in lines:
        fields = line.replace(",", " ").split("#")[0].split()
        if not fields:
            continue
        if suffix in (".gamin", ".inp") and len(fields) == 5:
            rows.append([str(int(number(fields[1]))), *fields[2:]])
        elif suffix == ".gukin" and len(fields) == 5:
            rows.append([str(int(number(fields[3]))), *fields[:3]])
        elif suffix in (".mop", ".mopcrt", ".mpc") and len(fields) == 7:
            rows.append([fields[0], *fields[1::2]])
        elif suffix in (".gjf", ".com") and len(fields) == 5 and fields[1] in ("0", "-1"):
            rows.append([fields[0], *fields[2:]])
        elif len(fields) == 4:
            rows.append(fields)
        elif suffix == ".nw" and fields[0].lower() in ("symmetry", "units"):
            continue
        else:
            raise ValueError(f"unexpected Cartesian coordinate row {line!r}")
    return frame(rows, scale)


def read_frames(path):
    path = Path(path)
    text = path.read_text(errors="replace")
    suffix = path.suffix.lower()
    if suffix == ".xyz":
        return xyz_frames(text.splitlines())
    if suffix in (".log", ".out"):
        return log_frames(text.splitlines())
    if suffix in (".fch", ".fchk", ".wfx"):
        return [wavefunction_frame(text, suffix)]
    return [input_frame(text, suffix)]


def write_xyz(path, frames):
    with open(path, "w") as out:
        for i, item in enumerate(frames):
            print(len(item.numbers), f"Frame {i+1} (angstrom)", sep="\n", file=out)
            for z, (x, y, zpos) in zip(item.numbers, item.xyz):
                print(f"{ELEMENTS.GetSymbol(z):<3} {x:.10f} {y:.10f} {zpos:.10f}", file=out)
