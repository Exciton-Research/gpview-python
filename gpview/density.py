"""AO density and transition-density analysis from AnaDensityMatrix.cpp."""
from pathlib import Path
from operator import index
import numpy as np
from .fchk_wfx import read_fchk, _load_matrix, _triangle, _need
from .linalg import symmetric_sqrt


def basis_atoms(parsed):
    sizes = {0: 1, 1: 3, -1: 4, 2: 6, -2: 5, 3: 10, -3: 7}
    labels = []
    shells = _need(parsed, "shell types", True)
    atoms = _need(parsed, "shell to atom map", True)
    for shell, atom in zip(shells, atoms, strict=True):
        if shell not in sizes:
            raise ValueError(f"unsupported shell type {shell}")
        labels.extend([int(atom)-1] * sizes[shell])
    nbasis = int(_need(parsed, "number of basis functions"))
    natoms = int(_need(parsed, "number of atoms"))
    if len(labels) != nbasis or any(i < 0 or i >= natoms for i in labels):
        raise ValueError("invalid shell to atom mapping")
    # AnaDensityMatrix.cpp partitions contiguous AO blocks by per-atom counts.
    if labels != sorted(labels):
        raise ValueError("C++ atom reduction requires shells grouped by atom")
    return np.array(labels)


def load_matrix(path, n):
    a = np.array(_load_matrix(Path(path), n))
    if not np.isfinite(a).all():
        raise ValueError("non-finite matrix entries")
    return a


def reduce_atoms(values, labels, natoms):
    result = np.zeros((natoms, natoms))
    np.add.at(result, (labels[:, None], labels[None, :]), values)
    return result


def read_matrix(path):
    """Read a square array or a packed lower triangle without an FCHK file."""
    rows = [[float(v.replace("D", "E").replace("d", "e")) for v in line.split()]
            for line in Path(path).read_text().splitlines() if line.strip()]
    if not rows:
        raise ValueError("empty matrix")
    if all(len(row) == len(rows) for row in rows):
        return _square_matrix(rows)
    size = int((2 * sum(map(len, rows))) ** .5)
    return load_matrix(path, size)


def _square_matrix(values, size=None):
    a = np.asarray(values, dtype=float)
    if (a.ndim != 2 or not a.size or a.shape[0] != a.shape[1]
            or (size is not None and a.shape != (size, size))):
        raise ValueError("expected matching nonempty square matrices")
    if not np.isfinite(a).all():
        raise ValueError("non-finite matrix entries")
    return a


def _block_labels(blocks, size):
    try:
        counts = [index(n) for n in blocks]
    except TypeError as exc:
        raise ValueError("basis-function blocks must be integers") from exc
    if not counts or any(n < 0 for n in counts) or sum(counts) != size:
        raise ValueError("basis-function blocks must be nonnegative and cover the matrix")
    return np.repeat(np.arange(len(counts)), counts), len(counts)


def bond_orders_from_matrices(alpha, overlap, blocks, kind="mayer", beta=None):
    """Bond orders from spin densities and per-atom AO counts.

    Omitted beta means an all-zero beta matrix, as in the agent's matrix API.
    FCHK callers derive both spin densities before calling this function.
    """
    pa = _square_matrix(alpha)
    pb = np.zeros_like(pa) if beta is None else _square_matrix(beta, len(pa))
    s = _square_matrix(overlap, len(pa))
    labels, natoms = _block_labels(blocks, len(pa))
    # Preserve the Gaussian density convention used by AnaDensityMatrix.cpp.
    if abs(pa[0, 0] - 2.0*pb[0, 0]) < 0.0001:
        pa = 0.5*pa
    if kind == "mayer":
        a, b = pa @ s, pb @ s
        entries = 2 * (a*a.T + b*b.T)
    elif kind == "wiberg":
        root = np.array(symmetric_sqrt(s))
        a, b = root @ pa @ root, root @ pb @ root
        entries = 2 * (a*a.T + b*b.T)
    elif kind == "mulliken":
        entries = 2 * (pa+pb)*s
    else:
        raise ValueError("bond order must be mayer, wiberg or mulliken")
    result = reduce_atoms(entries, labels, natoms)
    result = np.triu(np.where(result >= 1.e-8, result, 0), 1)
    return result + result.T


def bond_orders(fchk, overlap=None, kind="mayer", alpha=None, beta=None):
    parsed = read_fchk(fchk)
    labels = basis_atoms(parsed)
    n = len(labels)
    natoms = int(_need(parsed, "number of atoms"))
    s = (np.array(_triangle(_need(parsed, "overlap matrix", True), n))
         if overlap is None else load_matrix(overlap, n))
    if (alpha is None) != (beta is None):
        raise ValueError("supply both alpha and beta spin density matrices")
    if alpha is None:
        total = np.array(_triangle(_need(parsed, "total scf density", True), n))
        spin = np.array(_triangle(parsed["arrays"].get("spin scf density", [0.] * (n*(n+1)//2)), n))
        pa, pb = (total+spin)/2, (total-spin)/2
    else:
        pa, pb = load_matrix(alpha, n), load_matrix(beta, n)
    return bond_orders_from_matrices(pa, s, np.bincount(labels, minlength=natoms), kind, pb)


def transition_matrix(fchk, path, overlap=None, mode="charge-transfer", heavy=False):
    parsed = read_fchk(fchk)
    labels = basis_atoms(parsed)
    natoms = int(_need(parsed, "number of atoms"))
    a = load_matrix(path, len(labels))
    s = load_matrix(overlap, len(labels)) if overlap is not None else None
    return transition_from_matrix(a, np.bincount(labels, minlength=natoms), s, mode,
                                  _need(parsed, "atomic numbers", True) if heavy or mode == "sctnm" else None,
                                  heavy)


def transition_from_matrix(values, blocks, overlap=None, mode="charge-transfer",
                           atomic_numbers=None, heavy=False):
    """Reduce AO transition densities with the same conventions for every caller."""
    a = _square_matrix(values)
    labels, natoms = _block_labels(blocks, len(a))
    if mode in ("charge-transfer", "sctnm"):
        if overlap is None:
            raise ValueError("charge transfer requires an AO overlap matrix")
        s = _square_matrix(overlap, len(a))
        entries = (a @ s) * (s @ a)
    elif mode in ("square", "rms", "diagonal"):
        entries = a*a
    elif mode == "absolute":
        entries = np.abs(a)
    else:
        raise ValueError("unknown transition-density reduction")
    result = reduce_atoms(entries, labels, natoms)
    if mode == "sctnm":
        result = np.sqrt(np.abs(result))
        heavy = True
    if mode in ("rms", "diagonal"):
        result = np.sqrt(result)
    if mode == "diagonal":
        # anatrdn choice 1: absolute AO diagonal on the same atom, RMS elsewhere.
        result[np.diag_indices(natoms)] = np.bincount(labels, weights=np.abs(a.diagonal()),
                                                      minlength=natoms)
    if heavy:
        if atomic_numbers is None or len(atomic_numbers) != natoms:
            raise ValueError("heavy-atom reduction requires one atomic number per atom")
        keep = np.asarray(atomic_numbers) != 1
        result = result[np.ix_(keep, keep)]
    return result
