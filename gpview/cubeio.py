"""Gaussian cube data in file units, independent of visualization libraries."""

from __future__ import annotations

from pathlib import Path
from itertools import chain
import math
from operator import index
import numpy as np

from .constants import BOHR_TO_ANGSTROM


def number(token: str) -> float:
    value = float(token.replace("D", "E").replace("d", "e"))
    if not math.isfinite(value):
        raise ValueError(f"non-finite number {token}")
    return value


class Cube:
    def __init__(
        self,
        comments: list[str],
        natoms: int,
        origin: list[float],
        axes: list[tuple[int, list[float]]],
        atoms: list[list[str]],
        values: list[float],
    ):
        self.comments = comments
        self.natoms = natoms
        self.origin = origin
        self.axes = axes
        self.atoms = atoms
        self.values = values

    @property
    def counts(self) -> tuple[int, int, int]:
        return tuple(abs(axis[0]) for axis in self.axes)  # type: ignore[return-value]

    @property
    def units(self) -> str:
        return "bohr" if self.axes[0][0] > 0 else "angstrom"

    def geometry_key(self) -> tuple:
        return (
            self.natoms,
            tuple(self.origin),
            tuple((count, tuple(vector)) for count, vector in self.axes),
        )


def read_cube(path: str | Path, field: int = 1) -> Cube:
    """Select a one-based field, consuming interleaved data without retaining it all."""
    try:
        field = index(field)
    except TypeError as exc:
        raise ValueError("field index must be an integer") from exc
    with open(path) as stream:
        comments = [stream.readline().rstrip("\r\n") for _ in range(2)]
        header = stream.readline().split()
        if len(header) not in (4, 5):
            raise ValueError("expected atom count and grid origin")
        natoms_signed = int(header[0])
        nval = int(header[4]) if len(header) == 5 else 1
        natoms = abs(natoms_signed)
        origin = [number(token) for token in header[1:4]]
        axes = []
        for _ in range(3):
            tokens = stream.readline().split()
            if len(tokens) != 4 or int(tokens[0]) == 0:
                raise ValueError("invalid grid axis")
            axes.append((int(tokens[0]), [number(token) for token in tokens[1:]]))
        if min(count for count, _ in axes) < 0 < max(count for count, _ in axes):
            raise ValueError("cube axes have inconsistent unit signs")
        if np.linalg.matrix_rank([vector for _, vector in axes]) < 3:
            raise ValueError("cube axes must be linearly independent")
        atoms = []
        for _ in range(natoms):
            tokens = stream.readline().split()
            if len(tokens) != 5 or not 0 <= int(tokens[0]) <= 118:
                raise ValueError("invalid atom record")
            for token in tokens[1:]:
                number(token)
            atoms.append(tokens)
        data = chain.from_iterable(line.split() for line in stream)
        if natoms_signed < 0:
            nval = int(next(data, "0"))
            for _ in range(nval):
                int(next(data, "missing orbital ID"))
        if not 1 <= field <= nval:
            raise ValueError(f"field index must be between 1 and {nval}")
        values = []
        expected = math.prod(abs(count) for count, _ in axes)
        for _ in range(expected):
            for component in range(1, nval + 1):
                token = next(data, None)
                if token is None:
                    raise ValueError("truncated cube scalar field")
                value = number(token)
                if field == component:
                    values.append(value)
        if next(data, None) is not None:
            raise ValueError("extra cube scalar data")
    return Cube(comments, natoms, origin, axes, atoms, values)


def write_cube(path: str | Path, cube: Cube) -> None:
    width = abs(cube.axes[2][0])
    chunks = [cube.comments[0], cube.comments[1]]
    chunks.append(
        f"{cube.natoms:5d}{cube.origin[0]:16.8f}{cube.origin[1]:16.8f}{cube.origin[2]:16.8f}"
    )
    for count, vector in cube.axes:
        chunks.append(f"{count:5d}{vector[0]:16.8f}{vector[1]:16.8f}{vector[2]:16.8f}")
    for atom in cube.atoms:
        atomic_number = int(atom[0])
        charge = number(atom[1])
        coords = [number(token) for token in atom[2:]]
        chunks.append(
            f"{atomic_number:5d}{charge:16.8f}{coords[0]:16.8f}{coords[1]:16.8f}{coords[2]:16.8f}"
        )
    row: list[str] = []
    body: list[str] = []
    for index, value in enumerate(cube.values):
        row.append(f"{value:16.8e}")
        if len(row) == 6 or (index + 1) % width == 0:
            body.append("".join(row))
            row = []
    if row:
        body.append("".join(row))
    Path(path).write_text("\n".join(chunks + body) + "\n")


def scale_geometry(cube: Cube, factor: float) -> Cube:
    origin = [value * factor for value in cube.origin]
    axes = [(count, [component * factor for component in vector]) for count, vector in cube.axes]
    atoms = []
    for atom in cube.atoms:
        coords = [number(token) * factor for token in atom[2:]]
        atoms.append([atom[0], atom[1], f"{coords[0]:.8f}", f"{coords[1]:.8f}", f"{coords[2]:.8f}"])
    return Cube(list(cube.comments), cube.natoms, origin, axes, atoms, list(cube.values))


def convert_units(cube: Cube, units: str) -> Cube:
    """Convert coordinates and set grid-count signs to describe the output units."""
    if units not in ("bohr", "angstrom"):
        raise ValueError("cube units must be bohr or angstrom")
    factor = 1.0 if cube.units == units else BOHR_TO_ANGSTROM if units == "angstrom" else 1 / BOHR_TO_ANGSTROM
    result = scale_geometry(cube, factor)
    sign = 1 if units == "bohr" else -1
    result.axes = [(sign * abs(count), vector) for count, vector in result.axes]
    return result


def same_grid(left: Cube, right: Cube) -> bool:
    return left.geometry_key() == right.geometry_key()


def stats(values: list[float]) -> dict[str, float | int]:
    return {
        "voxels": len(values),
        "minimum": min(values) if values else 0.0,
        "maximum": max(values) if values else 0.0,
    }
