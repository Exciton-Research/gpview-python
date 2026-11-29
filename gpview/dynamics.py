"""GPV-ESMD tables, synchronized trajectory and chart playback."""
from dataclasses import dataclass
from math import ceil, isqrt
from pathlib import Path

from matplotlib import pyplot as plt
from matplotlib.widgets import Slider
import numpy as np
from PIL import Image

from .plots import rows_of
from .scene import bonds
from .structures import ELEMENTS, number, read_frames

FILES = {"pes": "gpv_en.txt", "population": "gpv_popu.txt", "nact": "gpv_nact_plot.txt",
         "probability": "gpv_prob.txt", "average": "gpv_popu_avg.txt"}
Y_LABEL = {"pes": "Energy (hartree)", "population": "Population", "nact": "NACT (a.u.)",
           "probability": "Hopping probability", "average": "Mean population", "bond": "Bond length (Å)"}


@dataclass
class Series:
    steps: np.ndarray
    values: np.ndarray
    labels: list
    active: np.ndarray | None = None


def read_series(path, kind, channel=0):
    rows = rows_of(path)
    if not rows or len({len(row) for row in rows}) != 1:
        raise ValueError(f"empty or ragged {kind} table in {path}")
    steps = np.array([int(r[0].lower().removeprefix("step")) for r in rows])
    data = np.array([[number(v) for v in row[1:]] for row in rows])
    if np.any(np.diff(steps) <= 0) or steps.min() < 0:
        raise ValueError(f"expected increasing nonnegative steps in {path}")
    active = None
    if kind == "pes":
        if data.shape[1] < 4:
            raise ValueError("PES needs state energies, active energy, kinetic and total energy")
        active, data = data[:, -3], data[:, :-3]
    elif kind == "average":
        data = data[:, :-1]  # last column counts the surviving trajectories
    elif kind == "probability":
        data = data[:, :-2]  # random draw and selected state
    width = data.shape[1]
    if width < 1:
        raise ValueError(f"no {kind} values in {path}")
    labels = [f"S{i}" for i in range(width)]
    if kind in ("probability", "nact"):
        if not 0 <= channel < width:
            raise ValueError(f"{kind} channel must be in 0..{width-1}")
        if kind == "nact":
            n = isqrt(width)
            if n*n != width:
                raise ValueError("NACT needs a square number of state-pair entries")
            labels = [f"S{channel//n} → S{channel%n}"]
        else:
            labels = [f"S{channel}"]
        data = data[:, [channel]]
    return Series(steps, data, labels, active)


def bond_series(frames, pair):
    i, j = (k-1 for k in pair)
    if min(i, j) < 0 or i == j or any(max(i, j) >= len(f.numbers) for f in frames):
        raise ValueError("bond requires two distinct, one-based atom indices present in every frame")
    values = [np.linalg.norm(f.xyz[i]-f.xyz[j]) for f in frames]
    return Series(np.arange(len(frames)), np.array(values)[:, None], [f"{i+1}–{j+1}"])


def plot_series(ax, series, kind, dt, legend=True, playback=False):
    if dt <= 0 or not np.isfinite(dt):
        raise ValueError("time step must be positive and finite")
    for values, label in zip(series.values.T, series.labels):
        ax.plot(series.steps*dt, values, label=label, linewidth=1.35)
    if series.active is not None:
        active_x = [] if playback else series.steps*dt
        active_y = [] if playback else series.active
        ax.plot(active_x, active_y, "+", markersize=4, color="black", label="active")
    ax.set(xlabel="Time (fs)", ylabel=Y_LABEL[kind])
    if legend:
        ax.legend(fontsize="small")
    return ax


def series_plot(path, kind, *, dt=1, channel=0, pair=(1, 2), legend=True):
    s = bond_series(read_frames(path), pair) if kind == "bond" else read_series(path, kind, channel)
    fig, ax = plt.subplots(layout="constrained")
    plot_series(ax, s, kind, dt, legend)
    return fig


class Dynamics:
    def __init__(self, directory, *, geometry=None, paths=None, dt=1, pair=(1, 2),
                 nact=0, state=0, legend=True, size=(1200, 760), molecule=True):
        directory = Path(directory)
        self.frames = read_frames(geometry or directory / "gpv_geom_ang.xyz")
        self.count = len(self.frames)
        self.dt = dt
        self.index = 0
        series = {}
        for kind, name in FILES.items():
            source = (paths or {}).get(kind)
            path = Path(source) if source else directory / name
            if kind == "probability" and not source and not path.exists():
                path = directory / "gpv_calprob.txt"
            if source or path.exists():
                channel = nact if kind == "nact" else state
                series[kind] = read_series(path, kind, channel)
        if min(len(f.numbers) for f in self.frames) >= 2:
            series["bond"] = bond_series(self.frames, pair)
        if not np.isfinite(dt) or dt <= 0:
            raise ValueError("time step must be positive and finite")
        panels = len(series)+int(molecule)
        if not panels:
            raise ValueError('No dynamics tables or bond trace are available')
        cols = min(3, panels)
        rows = ceil(panels/cols)
        self.fig = plt.figure(figsize=(size[0]/100, size[1]/100), dpi=100, layout="constrained")
        self.ax = None
        if molecule:
            self.ax = self.fig.add_subplot(rows, cols, 1, projection="3d")
            self.ax.set_axis_off()
            coords = np.vstack([f.xyz for f in self.frames])
            low, high = coords.min(axis=0), coords.max(axis=0)
            mid, radius = (low+high)/2, max(0.5, np.max(high-low)*0.6)
            self.ax.set(xlim=(mid[0]-radius, mid[0]+radius), ylim=(mid[1]-radius, mid[1]+radius),
                        zlim=(mid[2]-radius, mid[2]+radius))
            self.ax.set_box_aspect((1, 1, 1))
        self.markers = []
        self.artists = []
        self.traces = []
        for index, (kind, data) in enumerate(series.items(), 1+int(molecule)):
            ax = self.fig.add_subplot(rows, cols, index)
            plot_series(ax, data, kind, dt, legend, playback=True)
            if data.active is not None:
                self.traces.append((ax.lines[-1], data.steps, data.active))
            elif kind != "average":
                for line, values in zip(list(ax.lines), data.values.T):
                    trace, = ax.plot([], [], "+", color=line.get_color(), markersize=3)
                    self.traces.append((trace, data.steps, values))
            self.markers.append(ax.axvline(0, color="0.4", linestyle=":", linewidth=1))
        self.select(0)

    def select(self, index):
        if not 0 <= index < self.count:
            raise ValueError(f"frame must be between 1 and {self.count}")
        self.index = index
        item = self.frames[index]
        for artist in self.artists:
            artist.remove()
        self.artists.clear()
        if self.ax is not None:
            for i, j, _ in bonds(item):
                self.artists.extend(self.ax.plot(*item.xyz[[i, j]].T, color="0.5", linewidth=2))
            colors = [tuple(ELEMENTS.GetDefaultRGBTuple(z)) for z in item.numbers]
            sizes = [75*ELEMENTS.GetVDWRadius(z)**2 for z in item.numbers]
            self.artists.append(self.ax.scatter(*item.xyz.T, c=colors, s=sizes, edgecolors="0.5"))
        time = index*self.dt
        if self.ax is not None:
            self.ax.set_title(f"Frame {index+1}   ·   {time:g} fs")
        for trace, steps, values in self.traces:
            stop = steps.searchsorted(index, side="right")
            trace.set_data(steps[:stop]*self.dt, values[:stop])
        for line in self.markers:
            line.set_xdata([time, time])

    def image(self):
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        canvas = FigureCanvasAgg(self.fig)
        canvas.draw()
        return Image.fromarray(np.asarray(canvas.buffer_rgba())).convert("RGB")

    def images(self):
        for index in range(self.count):
            self.select(index)
            yield self.image()

    def show(self, fps=20):
        if self.count > 1:
            self.fig.get_layout_engine().set(rect=(0, .09, 1, .91))
            slider = Slider(self.fig.add_axes((.2, .025, .6, .022)), "Frame", 1, self.count,
                            valinit=self.index+1, valstep=1)
            timer = self.fig.canvas.new_timer(interval=max(1, round(1000/fps)))
            playing = False

            def select(value):
                self.select(int(value)-1)
                self.fig.canvas.draw_idle()

            def advance(step):
                slider.set_val((self.index + step) % self.count + 1)

            def key(event):
                nonlocal playing
                if event.key in ("left", "right"):
                    advance(1 if event.key == "right" else -1)
                elif event.key == " ":
                    playing = not playing
                    if playing:
                        timer.start()
                    else:
                        timer.stop()

            slider.on_changed(select)
            timer.add_callback(advance, 1)
            self.fig.canvas.mpl_connect("key_press_event", key)
        plt.show()
