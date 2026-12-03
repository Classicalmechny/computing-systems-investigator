#!/usr/bin/env python3
"""
benchmark.py - Can multiple threads make a program faster?

Runs every workload in workloads.py three ways:
  1. sequential      - a plain for-loop, one job after another
  2. threads-N       - concurrent.futures.ThreadPoolExecutor with N threads
  3. processes-N     - concurrent.futures.ProcessPoolExecutor with N processes
                       (included as a control: separate processes each have their
                       own interpreter and their own GIL)

For every run it records:
  wall_s     elapsed (wall-clock) time            - time.perf_counter()
  cpu_s      CPU time used by this process + any worker processes
             (time.process_time() + resource.getrusage(RUSAGE_CHILDREN))
  cores      cpu_s / wall_s  = average number of CPU cores kept busy
  ok         True if the run produced the same total as the sequential run

Each configuration is repeated (default 5 times). The order of configurations is
shuffled in every repetition (fixed random seed) so that slow drift - e.g. the
fanless MacBook Air warming up - does not systematically favour one approach.

Usage:
  python3 benchmark.py                 # full run (~6-8 minutes), writes results/
  python3 benchmark.py --quick         # 20-second smoke test, nothing saved
  python3 benchmark.py --repeats 3     # fewer repetitions
Standard library only; tested with Python 3.9.6 on macOS (Apple M2).
"""
import argparse
import csv
import os
import platform
import random
import resource
import statistics
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import datetime

import workloads

THREAD_COUNTS = [1, 2, 4, 8, 16]
PROCESS_COUNTS = [1, 2, 4, 8]
HERE = os.path.dirname(os.path.abspath(__file__))


# ----------------------------------------------------------------------------
def children_cpu():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime + r.ru_stime


def run_once(workload, approach, workers, size):
    """Run one workload once with one approach. Returns (total, wall, cpu)."""
    n_jobs, param = workloads.SIZES[size][workload]
    func = workloads.JOBS[workload]
    args = range(n_jobs)

    cpu0, child0 = time.process_time(), children_cpu()
    t0 = time.perf_counter()
    if approach == "sequential":
        total = sum(func(i, param) for i in args)
    else:
        pool = ThreadPoolExecutor if approach == "threads" else ProcessPoolExecutor
        # The pool is created and shut down INSIDE the timed region on purpose:
        # starting threads/processes is part of the real cost of concurrency.
        with pool(max_workers=workers) as ex:
            total = sum(ex.map(func, args, [param] * n_jobs))
    wall = time.perf_counter() - t0
    cpu = (time.process_time() - cpu0) + (children_cpu() - child0)
    return total, wall, cpu


def configurations():
    cfgs = [("sequential", 1)]
    cfgs += [("threads", n) for n in THREAD_COUNTS]
    cfgs += [("processes", n) for n in PROCESS_COUNTS]
    return cfgs


def environment_text():
    def sh(cmd):
        try:
            return subprocess.run(cmd, capture_output=True, text=True, shell=True).stdout.strip()
        except Exception:
            return "not available"
    gil = (not hasattr(sys, "_is_gil_enabled")) or sys._is_gil_enabled()
    low_power = sh("pmset -g | awk '/lowpowermode/{print $2}'")
    return "\n".join([
        f"Run date            : {datetime.now():%Y-%m-%d %H:%M:%S %Z}",
        "Environment         : LOCAL (run on the investigator's own laptop, not a cloud service)",
        f"Machine             : {sh('sysctl -n hw.model')} / {sh('sysctl -n machdep.cpu.brand_string')}",
        f"OS                  : {platform.platform()}",
        f"CPU cores           : {os.cpu_count()} logical; "
        f"{sh('sysctl -n hw.perflevel0.physicalcpu')} performance + "
        f"{sh('sysctl -n hw.perflevel1.physicalcpu')} efficiency",
        f"Python              : {sys.version.split()[0]} ({platform.python_implementation()}), "
        f"executable {sys.executable}",
        f"GIL enabled         : {gil}",
        f"multiprocessing     : start method = "
        f"{__import__('multiprocessing').get_start_method()}",
        f"Power               : {sh('pmset -g batt | head -1')}",
        f"Low Power Mode      : {low_power} (1 = on)",
    ])


# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--quick", action="store_true", help="tiny sizes, 1 repeat, no files written")
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--workloads", nargs="+", default=list(workloads.JOBS))
    ap.add_argument("--seed", type=int, default=2026)
    a = ap.parse_args()
    size = "quick" if a.quick else "full"
    repeats = 1 if a.quick else a.repeats
    rng = random.Random(a.seed)

    print(environment_text(), "\n")
    rows = []
    expected = {}
    for w in a.workloads:                       # reference answer for correctness checks
        expected[w] = run_once(w, "sequential", 1, size)[0]

    for rep in range(1, repeats + 1):
        plan = [(w, ap_, n) for w in a.workloads for ap_, n in configurations()]
        rng.shuffle(plan)
        print(f"--- repetition {rep}/{repeats} ({len(plan)} runs, shuffled order) ---")
        for w, approach, n in plan:
            total, wall, cpu = run_once(w, approach, n, size)
            label = approach if approach == "sequential" else f"{approach}-{n}"
            ok = total == expected[w]
            rows.append(dict(repeat=rep, workload=w, approach=approach, workers=n,
                             label=label, wall_s=round(wall, 4), cpu_s=round(cpu, 4),
                             cores=round(cpu / wall, 2), ok=ok))
            print(f"  {w:<11} {label:<13} wall {wall:7.3f}s  cpu {cpu:7.3f}s  "
                  f"cores {cpu / wall:4.2f}  {'OK' if ok else 'MISMATCH!'}", flush=True)
            time.sleep(0.3)                      # brief pause between runs

    # ---------------------------------------------------------------- summary
    summary = []
    for w in a.workloads:
        seq = statistics.median(r["wall_s"] for r in rows
                                if r["workload"] == w and r["approach"] == "sequential")
        for approach, n in configurations():
            rs = [r for r in rows if r["workload"] == w and r["approach"] == approach
                  and r["workers"] == n]
            walls = [r["wall_s"] for r in rs]
            med = statistics.median(walls)
            summary.append(dict(
                workload=w, approach=approach, workers=n, label=rs[0]["label"],
                runs=len(rs), median_wall_s=round(med, 4), min_wall_s=min(walls),
                max_wall_s=max(walls), speedup_vs_sequential=round(seq / med, 2),
                median_cores=round(statistics.median(r["cores"] for r in rs), 2),
                all_correct=all(r["ok"] for r in rs)))

    print("\nSUMMARY (median of", repeats, "runs; speed-up = sequential time / this time)")
    print(f"{'workload':<11} {'approach':<13} {'median s':>9} {'min-max s':>17} "
          f"{'speed-up':>9} {'cores':>6}")
    for s in summary:
        print(f"{s['workload']:<11} {s['label']:<13} {s['median_wall_s']:9.3f} "
              f"{s['min_wall_s']:8.3f}-{s['max_wall_s']:<8.3f} {s['speedup_vs_sequential']:8.2f}x "
              f"{s['median_cores']:6.2f}")

    if a.quick:
        print("\n(quick mode: nothing saved)")
        return
    out = os.path.join(HERE, "results")
    os.makedirs(out, exist_ok=True)
    for name, data in (("raw_runs.csv", rows), ("summary.csv", summary)):
        with open(os.path.join(out, name), "w", newline="") as f:
            wr = csv.DictWriter(f, fieldnames=list(data[0]))
            wr.writeheader()
            wr.writerows(data)
    with open(os.path.join(out, "environment.txt"), "w") as f:
        f.write(environment_text() + "\n")
    print(f"\nSaved results/raw_runs.csv, results/summary.csv, results/environment.txt")


if __name__ == "__main__":
    main()
