#!/usr/bin/env python3
"""
plot_results.py - turn results/summary.csv into two figures.

  results/speedup.png      speed-up vs number of workers, threads vs processes
  results/cores_used.png   average CPU cores kept busy (CPU time / wall time)

Requires matplotlib:  pip install matplotlib
"""
import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator

HERE = os.path.dirname(os.path.abspath(__file__))
rows = list(csv.DictReader(open(os.path.join(HERE, "results", "summary.csv"))))

BLUE, ORANGE = "#257de0", "#f47230"          # threads, processes
INK, INK2, GRID, REF = "#191919", "#666666", "#e6e6e6", "#9c9c9c"
plt.rcParams.update({"font.family": "Helvetica", "font.size": 9, "axes.edgecolor": INK2,
                     "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2})

TITLES = {
    "cpu_python": "CPU-bound, pure Python (primes)",
    "io_wait": "Wait-bound (64 x 50 ms waits)",
    "cpu_native": "CPU-bound in C (SHA-256, hashlib)",
    "tiny_tasks": "10,000 tiny jobs (overhead)",
}


def series(workload, approach, key):
    rs = [r for r in rows if r["workload"] == workload and r["approach"] == approach]
    rs.sort(key=lambda r: int(r["workers"]))
    if key == "speedup_vs_sequential":      # recompute from exact medians (CSV value is rounded to 2 dp)
        seq = next(float(r["median_wall_s"]) for r in rows
                   if r["workload"] == workload and r["approach"] == "sequential")
        return [int(r["workers"]) for r in rs], [seq / float(r["median_wall_s"]) for r in rs]
    return [int(r["workers"]) for r in rs], [float(r[key]) for r in rs]


def style(ax):
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_xscale("log", base=2)
    ax.xaxis.set_major_locator(FixedLocator([1, 2, 4, 8, 16]))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{int(v)}"))
    ax.xaxis.set_minor_locator(NullLocator())


def label_end(ax, xs, ys, text, color_dy=0):
    ax.annotate(text, (xs[-1], ys[-1]), xytext=(5, color_dy), textcoords="offset points",
                fontsize=8, color=INK, va="center")


# ------------------------------------------------------------ figure 1: speed-up
fig, axes = plt.subplots(2, 2, figsize=(8.4, 6.6))
for ax, w in zip(axes.flat, TITLES):
    tx, ty = series(w, "threads", "speedup_vs_sequential")
    px, py = series(w, "processes", "speedup_vs_sequential")
    ax.plot([1, 16], [1, 16], ls=(0, (4, 3)), color=REF, lw=1.2)              # ideal: N workers = Nx
    ax.axhline(1, color=REF, lw=1)                                             # sequential baseline
    ax.plot(tx, ty, color=BLUE, lw=2, marker="o", ms=5, mec="white", mew=1.5, label="Threads")
    ax.plot(px, py, color=ORANGE, lw=2, marker="s", ms=5, mec="white", mew=1.5, label="Processes")
    label_end(ax, tx, ty, f"Threads {ty[-1]:.2g}x", 7 if ty[-1] >= py[-1] else -7)
    label_end(ax, px, py, f"Processes {py[-1]:.2g}x", -7 if ty[-1] >= py[-1] else 7)
    ax.set_yscale("log", base=2)
    lo = min(ty + py + [1])
    ticks = [v for v in [1/128, 1/32, 1/8, 1/2, 1, 2, 4, 8, 16] if v >= lo / 2]
    if lo >= 0.5:
        ticks = [1, 2, 4, 8, 16]
    ax.yaxis.set_major_locator(FixedLocator(ticks))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}x" if v >= 1 else f"1/{1/v:g}x"))
    ax.yaxis.set_minor_locator(NullLocator())
    ax.set_ylim(min(ticks) / 1.3, 22)
    style(ax)
    ax.set_xlim(0.85, 30)
    ax.set_title(TITLES[w], loc="left", fontsize=9.5, color=INK)
    ax.set_xlabel("Number of workers (threads or processes)")
    ax.set_ylabel("Speed-up vs sequential")
axes[0, 0].text(13, 13 * 1.25, "ideal", color=INK2, fontsize=7.5, ha="right")
handles, labels = axes[0, 0].get_legend_handles_labels()
fig.legend(handles, labels, loc="upper right", ncol=2, frameon=False, fontsize=8.5)
fig.suptitle("Does adding workers make the program faster?  (median of repeated runs, Apple M2, Python 3.9)",
             x=0.01, ha="left", fontsize=10, color=INK)
fig.tight_layout(rect=(0, 0, 1, 0.96))
fig.savefig(os.path.join(HERE, "results", "speedup.png"), dpi=200)

# ------------------------------------------------------- figure 2: cores used
fig, axes = plt.subplots(1, 3, figsize=(8.4, 3.0), sharey=True)
for ax, w in zip(axes, ["cpu_python", "cpu_native", "io_wait"]):
    tx, ty = series(w, "threads", "median_cores")
    px, py = series(w, "processes", "median_cores")
    ax.plot(tx, ty, color=BLUE, lw=2, marker="o", ms=5, mec="white", mew=1.5, label="Threads")
    ax.plot(px, py, color=ORANGE, lw=2, marker="s", ms=5, mec="white", mew=1.5, label="Processes")
    ax.axhline(8, color=REF, lw=1, ls=(0, (4, 3)))
    style(ax)
    ax.set_xlim(0.85, 20)
    ax.set_ylim(0, 9)
    ax.set_title(TITLES[w], loc="left", fontsize=8.5, color=INK)
    ax.set_xlabel("Workers")
axes[0].set_ylabel("CPU cores busy\n(CPU time / wall time)")
axes[0].text(1, 8.2, "8 cores in the M2", fontsize=7.5, color=INK2)
handles, labels = axes[0].get_legend_handles_labels()
fig.legend(handles, labels, loc="upper right", ncol=2, frameon=False, fontsize=8.5)
fig.suptitle("How many CPU cores did each approach actually use?", x=0.01, ha="left",
             fontsize=10, color=INK)
fig.tight_layout(rect=(0, 0, 1, 0.92))
fig.savefig(os.path.join(HERE, "results", "cores_used.png"), dpi=200)
print("saved results/speedup.png and results/cores_used.png")
