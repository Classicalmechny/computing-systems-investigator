#!/usr/bin/env python3
"""
Analyse a Mission 2 recording: per-stage summary table + time-series figure.

Usage:  python analyse_mission2.py run1        (needs matplotlib)
Reads   data/samples_<tag>.csv
Writes  data/stage_summary_<tag>.csv  and  data/mission2_timeline_<tag>.png
"""
import csv
import os
import statistics
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

tag = sys.argv[1] if len(sys.argv) > 1 else "run1"
HERE = os.path.dirname(os.path.abspath(__file__))
rows = list(csv.DictReader(open(os.path.join(HERE, "data", f"samples_{tag}.csv"))))
for r in rows:
    for k, v in r.items():
        if k not in ("clock", "stage"):
            r[k] = float(v)

# per-sample rates from cumulative counters
for prev, cur in zip(rows, rows[1:]):
    dt = cur["t_s"] - prev["t_s"]
    cur["net_in_MBps"] = (cur["net_in_bytes"] - prev["net_in_bytes"]) / dt / 1e6
    cur["net_out_MBps"] = (cur["net_out_bytes"] - prev["net_out_bytes"]) / dt / 1e6
    cur["disk_read_MBps"] = (cur["disk_read_bytes"] - prev["disk_read_bytes"]) / dt / 1e6
    cur["disk_write_MBps"] = (cur["disk_write_bytes"] - prev["disk_write_bytes"]) / dt / 1e6
rows[0].update(net_in_MBps=0, net_out_MBps=0, disk_read_MBps=0, disk_write_MBps=0)
for r in rows:
    r["cpu_busy"] = r["cpu_user"] + r["cpu_sys"]

STAGES = ["before", "during", "after", "closing"]

# ------------------------------------------------------------------ summary
summary = []
for st in STAGES:
    rs = [r for r in rows if r["stage"] == st]
    if not rs:
        continue
    i0 = rows.index(rs[0])
    first, last = rows[max(i0 - 1, 0)], rs[-1]     # counters measured from the end of the previous stage
    summary.append({
        "stage": st,
        "samples": len(rs),
        "cpu_busy_mean_%": round(statistics.mean(r["cpu_busy"] for r in rs), 1),
        "cpu_busy_max_%": round(max(r["cpu_busy"] for r in rs), 1),
        "processes_end": int(last["procs_total"]),
        "threads_end": int(last["threads_total"]),
        "chrome_procs_end": int(last["browser_procs"]),
        "chrome_procs_max": int(max(r["browser_procs"] for r in rs)),
        "chrome_threads_max": int(max(r["browser_threads"] for r in rs)),
        "chrome_mem_max_MB": round(max(r["browser_mem_mb"] for r in rs)),
        "mem_used_end_MB": round(last["mem_used_mb"]),
        "mem_unused_end_MB": round(last["mem_unused_mb"]),
        "compressor_end_MB": round(last["mem_compressor_mb"]),
        "swap_used_end_MB": round(last["swap_used_mb"]),
        "net_in_total_MB": round((last["net_in_bytes"] - first["net_in_bytes"]) / 1e6, 2),
        "net_out_total_MB": round((last["net_out_bytes"] - first["net_out_bytes"]) / 1e6, 2),
        "disk_read_total_MB": round((last["disk_read_bytes"] - first["disk_read_bytes"]) / 1e6, 1),
        "disk_write_total_MB": round((last["disk_write_bytes"] - first["disk_write_bytes"]) / 1e6, 1),
    })
out_csv = os.path.join(HERE, "data", f"stage_summary_{tag}.csv")
with open(out_csv, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(summary[0]))
    w.writeheader()
    w.writerows(summary)
for s in summary:
    print(s)

# ------------------------------------------------------------------- figure
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.family": "Helvetica", "font.size": 9, "axes.edgecolor": INK2,
                     "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2})

t = [r["t_s"] for r in rows]
panels = [
    ("CPU busy (% of all 8 cores)", [("CPU busy", "cpu_busy", BLUE)]),
    ("Chrome processes (count)", [("Chrome processes", "browser_procs", BLUE)]),
    ("Memory (MB): in use vs held in compressed form", [("Used", "mem_used_mb", BLUE), ("Compressed", "mem_compressor_mb", ORANGE)]),
    ("Wi-Fi download (MB/s)", [("Download", "net_in_MBps", BLUE)]),
    ("SSD activity (MB/s)", [("Read", "disk_read_MBps", BLUE), ("Write", "disk_write_MBps", ORANGE)]),
]
fig, axes = plt.subplots(len(panels), 1, figsize=(8, 9.5), sharex=True)
bounds = {}
for st in STAGES:
    ts = [r["t_s"] for r in rows if r["stage"] == st]
    if ts:
        bounds[st] = (min(ts), max(ts))
for ax, (title, series) in zip(axes, panels):
    for i, st in enumerate(STAGES):
        if st in bounds and i % 2 == 1:
            ax.axvspan(bounds[st][0], bounds[st][1], color="#f3f3f3", zorder=0, lw=0)
    for label, key, color in series:
        ys = [r[key] for r in rows]
        ax.plot(t, ys, color=color, lw=2, label=label, solid_capstyle="round")
        if len(series) > 1 and key.startswith("mem"):          # well-separated lines -> direct labels
            ax.annotate(label, (t[-1], ys[-1]), xytext=(4, 0), textcoords="offset points",
                        color=INK, fontsize=8, va="center")
    ax.set_title(title, loc="left", fontsize=9.5, color=INK, pad=3)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_ylim(bottom=0)
    if len(series) > 1 and not series[0][1].startswith("mem"):   # overlapping lines -> legend
        ax.legend(loc="upper right", frameon=False, fontsize=8, ncol=len(series))
names = {"before": "BEFORE", "during": "DURING (5 tabs opened)", "after": "AFTER (settled)",
         "closing": "ON CLOSING (Chrome quit)"}
for st, (a, b) in bounds.items():
    axes[0].text((a + b) / 2, 1.18, names[st], transform=axes[0].get_xaxis_transform(),
                 ha="center", fontsize=8, color=INK, weight="bold")
axes[-1].set_xlabel("Time since recording started (s)")
fig.suptitle("Mission 2 - MacBook Air M2 while Chrome opens 5 websites (sampled ~every 2 s with top/netstat/ioreg)",
             fontsize=10, color=INK, y=0.995)
fig.tight_layout(rect=(0, 0, 0.95, 0.975))
png = os.path.join(HERE, "data", f"mission2_timeline_{tag}.png")
fig.savefig(png, dpi=200)
print("saved", out_csv, png, sep="\n")
