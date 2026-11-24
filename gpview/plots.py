"""GPView matrix, DOS, oscillator-strength and optimization-energy figures."""
from math import isqrt
from pathlib import Path
import re

import numpy as np
from matplotlib import pyplot as plt
from matplotlib.cm import ScalarMappable
from matplotlib.colors import Normalize

from .structures import number
from .spectra import broaden, spectral_peaks


def rows_of(path):
    with open(path) as stream:
        return [fields for line in stream if (fields := line.partition("#")[0].split())]


def read_matrix(path, flat=False):
    rows = rows_of(path)
    if not rows:
        raise ValueError("empty matrix")
    rows = [[number(v) for v in row] for row in rows]
    if flat or len({len(r) for r in rows}) > 1:
        values = np.concatenate(rows)
        n = isqrt(values.size)
        if n*n != values.size:
            raise ValueError("a flattened matrix needs a square number of values")
        return values.reshape(n, n)
    return np.array(rows)


def matrix_plot(path, *, mode="contour", levels=10, flat=False, colorbar=True,
                axes=True, outline=False, xlabel="Electron", ylabel="Hole",
                swap_labels=False, fontsize=12, ticksize=10, barsize=10, background="white"):
    values = read_matrix(path, flat)
    if levels < 1:
        raise ValueError("contour count must be positive")
    fig, ax = plt.subplots(layout="constrained", facecolor=background)
    ax.set_facecolor(background)
    ny, nx = values.shape
    low, high = values.min(), values.max()
    cmap = "jet_r"  # the low end of VTK's default hue range is red
    norm = Normalize(low, high)
    if mode == "contour" and min(nx, ny) > 1:
        if high > low:
            pad = (high-low)/(10*levels)
            ax.contour(np.arange(1, nx+1), np.arange(1, ny+1), values,
                       levels=np.linspace(low+pad, high-pad, levels), cmap=cmap, norm=norm)
        ax.set(xlim=(1, nx), ylim=(1, ny))
    else:
        ax.imshow(values, origin="lower", extent=(0.5, nx+.5, .5, ny+.5),
                  cmap=cmap, norm=norm, interpolation="nearest")
    ax.set_aspect("equal")
    if swap_labels:
        xlabel, ylabel = ylabel, xlabel
    ax.set_xlabel(xlabel, fontsize=fontsize)
    ax.set_ylabel(ylabel, fontsize=fontsize)
    ax.tick_params(labelsize=ticksize)
    ax.xaxis.set_visible(axes)
    ax.yaxis.set_visible(axes)
    for spine in ax.spines.values():
        spine.set_visible(outline)
    if colorbar:
        fig.colorbar(ScalarMappable(norm=norm, cmap=cmap), ax=ax).ax.tick_params(labelsize=barsize)
    return fig


def spectrum_plot(path, *, spectrum=True, sigma=0.01, kind="gaussian", normalize=False, legend=True):
    energies, weights = spectral_peaks(path, spectrum)
    x, y = broaden(energies, weights, sigma, kind, normalize)
    fig, ax = plt.subplots(layout="constrained")
    label = "Spectrum" if spectrum else "Density of states"
    ax.plot(x, y, label=label)
    ax.set_xlabel("Energy (eV)" if Path(path).suffix.lower() in (".log", ".out") else "Energy")
    ax.set_ylabel("Normalized intensity" if normalize else ("Oscillator strength" if spectrum else label))
    if legend:
        ax.legend()
    return fig


def optimization_plot(path):
    matches = re.findall(r"SCF Done:\s+.*?=\s*([-+\d.EeDd]+)", Path(path).read_text(errors="replace"))
    if not matches:
        raise ValueError("no SCF Done energies in Gaussian output")
    energies = [number(v) for v in matches]
    fig, ax = plt.subplots(layout="constrained")
    ax.plot(np.arange(1, len(energies)+1), energies, marker=".")
    ax.set(xlabel="Step", ylabel="SCF energy (hartree)")
    return fig
