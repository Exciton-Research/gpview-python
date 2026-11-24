"""Spectral input and broadening shared by the CLI and terminal agent."""
from pathlib import Path
import re
import numpy as np


def _number(token):
    value = float(token.replace("D", "E").replace("d", "e"))
    if not np.isfinite(value):
        raise ValueError(f"non-finite number {token}")
    return value


def _rows_of(path):
    with open(path) as stream:
        return [fields for line in stream if (fields := line.partition("#")[0].split())]


def spectral_peaks(path, spectrum):
    path = Path(path)
    if path.suffix.lower() in (".log", ".out"):
        pattern = r"Excited State\s+\d+:.*?([-+\d.EeDd]+)\s+eV\b.*?\bf=\s*([-+\d.EeDd]+)"
        rows = re.findall(pattern, path.read_text(errors="replace"))
        if not rows:
            raise ValueError("no Gaussian excited-state energies and oscillator strengths")
        data = [(_number(e), _number(f) if spectrum else 1) for e, f in rows]
    else:
        rows = _rows_of(path)
        if not rows:
            raise ValueError("empty energy list")
        if spectrum:
            if any(len(row) != 2 for row in rows):
                raise ValueError("a spectrum needs energy and oscillator strength per row")
            data = [(_number(row[0]), _number(row[1])) for row in rows]
        else:
            data = [(_number(value), 1) for row in rows for value in row]
    return np.array(data).T


def broaden(energies, weights, sigma=0.01, kind="gaussian", normalize=False):
    """Legacy 1,000-point grid, peak-height Gaussian/Lorentzian kernels."""
    energies, weights = np.asarray(energies, dtype=float), np.asarray(weights, dtype=float)
    if (energies.ndim != 1 or not energies.size or weights.shape != energies.shape
            or not np.isfinite(energies).all() or not np.isfinite(weights).all()):
        raise ValueError("expected matching nonempty finite energies and weights")
    if not np.isfinite(sigma) or sigma <= 0:
        raise ValueError("sigma must be positive and finite")
    if kind not in ("gaussian", "lorentzian"):
        raise ValueError("unknown broadening kernel")
    margin = np.ptp(energies)*sigma + 0.1
    x = np.linspace(min(energies)-margin, max(energies)+margin, 1000, endpoint=False)
    y = np.zeros_like(x)
    for e, weight in zip(energies, weights, strict=True):
        d2 = ((x-e)/sigma)**2
        y += weight * (np.exp(-0.5*d2) if kind == "gaussian" else 1/(1+d2))
    if normalize and y.max() > 0:
        y /= y.max()
    return x, y
