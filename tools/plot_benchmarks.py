"""Plot recorded benchmark timings without rerunning the calculations."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="results.json from benchmark_wavefunctions.py")
    parser.add_argument("--output", type=Path, help="output stem; writes PNG and SVG")
    args = parser.parse_args()
    report = json.loads(args.report.read_text())
    if report["status"] != "passed":
        parser.error("only passed benchmark reports can be plotted")
    lookup = {(row["case"], row["job"]): row for row in report["comparisons"]}
    rows, labels = [], []
    for case, name in (("h2", "H₂"), ("water", "H₂O"), ("oh", "OH (UHF)")):
        for field in ("density", "gradient", "laplacian"):
            job = (field + "-total" if case == "oh" else
                   "gradient-norm" if field == "gradient" else field)
            rows.append(lookup[case, job])
            labels.append(f"{name} · {field}")
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False,
                         "axes.spines.right": False, "svg.fonttype": "none"})
    fig, (process, compute) = plt.subplots(1, 2, figsize=(12, 7),
                                         gridspec_kw={"width_ratios": (1.45, 1)})
    fig.subplots_adjust(left=.16, right=.97, bottom=.30, top=.73, wspace=.45)
    positions = np.arange(len(rows))
    for engine, offset, color, label in (("python", -.19, "#2471a3", "Python / NumPy"),
                                          ("cpp", .19, "#cb660b", "gpview-cpp routines")):
        medians = np.array([row[engine]["median_seconds"] for row in rows]) * 1000
        errors = np.array([[row[engine]["median_seconds"] - row[engine]["minimum_seconds"],
                            row[engine]["maximum_seconds"] - row[engine]["median_seconds"]]
                           for row in rows]).T * 1000
        process.barh(positions + offset, medians, height=.34, xerr=errors,
                     color=color, label=label, error_kw={"elinewidth": .8, "capsize": 2})
    process.set_yticks(positions, labels)
    process.invert_yaxis()
    process.set_xlabel("End-to-end subprocess time (ms); lower is faster")
    process.set_title("End-to-end subprocess time", loc="left", fontsize=11, pad=35)
    process.legend(loc="lower left", bbox_to_anchor=(-.02, 1), ncols=2, fontsize=9, frameon=False)
    process.set_axisbelow(True)
    process.xaxis.grid(alpha=.2)

    baselines = report["python_compute_only"]
    for pos, (case, name) in enumerate((("h2", "H₂"), ("water", "H₂O"), ("oh", "OH (UHF)"))):
        result = baselines[case]
        times = result["median_seconds"]
        compute.plot([times["numpy"], times["scalar"]], [pos, pos], color="#b0b0b0", zorder=1)
        compute.scatter(times["numpy"], pos, color="#20834d", s=65,
                        label="NumPy batches" if pos == 0 else None, zorder=2)
        compute.scatter(times["scalar"], pos, color="#616161", s=45,
                        label="Scalar Python" if pos == 0 else None, zorder=2)
        compute.annotate(f'{result["scalar_over_numpy"]:.1f}×',
                         (np.sqrt(times["numpy"] * times["scalar"]), pos),
                         xytext=(0, 10), textcoords="offset points", ha="center")
    compute.set_yticks(range(3), ["H₂", "H₂O", "OH (UHF)"])
    compute.set_ylim(2.6, -.6)
    compute.set_xscale("log")
    compute.set_xlabel("Density calculation only (seconds; log scale)")
    compute.set_title("Python calculation; WFX already loaded", loc="left", fontsize=11, pad=35)
    compute.legend(loc="lower left", bbox_to_anchor=(-.02, 1), ncols=2, fontsize=9, frameon=False)
    compute.xaxis.grid(alpha=.2)
    fig.suptitle("GPView Python wavefunction benchmark", x=.16, ha="left", fontsize=18)
    fig.text(.16, .88, "H₂ / H₂O / OH · STO-3G · 40 × 40 × 40 voxels · Linux x86_64", fontsize=11)
    samples = len(rows[0]["python"]["seconds"])
    fig.text(.16, .065, f"Left: median of {samples} trials after one warm-up; whiskers show min–max. Engine order alternates.\n"
             "Right: compute-only medians; labels show scalar / NumPy speedup. No C++ timing is shown in this panel.\n"
             "One BLAS/OpenMP thread. Small-system results include timing variability; they do not establish scaling.",
             fontsize=9, linespacing=1.6)
    stem = args.output or args.report.with_name("comparison")
    stem.parent.mkdir(parents=True, exist_ok=True)
    for suffix in (".png", ".svg"):
        destination = stem.with_suffix(suffix)
        fig.savefig(destination, dpi=180, facecolor="white")
        print(destination)
    plt.close(fig)


if __name__ == "__main__":
    main()
