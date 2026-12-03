# Mission 3, Option 2: Can multiple threads make a program faster?

**Question.** On an 8-core Apple M2 laptop, does splitting a Python program's work across threads make
it faster, and does the answer depend on the *type* of work?

**Prediction (made before any measurement):** about 4x faster with 4 threads for all three workload
types. See [`PREDICTIONS.md`](PREDICTIONS.md), timestamped 14:59 on 3 Dec 2026; the first measurement was at 15:10.

## Files

| File | Purpose |
|---|---|
| `workloads.py` | Four workloads, each a fixed list of independent jobs: `cpu_python` (prime counting in pure Python), `io_wait` (50 ms blocking waits), `cpu_native` (SHA-256 via `hashlib`, which releases the GIL), `tiny_tasks` (10,000 almost-empty jobs) |
| `benchmark.py` | Runs each workload sequentially, with `ThreadPoolExecutor` (1/2/4/8/16 threads) and with `ProcessPoolExecutor` (1/2/4/8 processes, as a control). Measures wall time, CPU time and *cores busy = CPU time / wall time*. Checks every run returns the same answer as the sequential loop. 5 repetitions in shuffled order. |
| `plot_results.py` | Draws `results/speedup.png` and `results/cores_used.png` |
| `results/summary.csv` | Median, min and max time, speed-up and cores busy per configuration (Run B) |
| `results/raw_runs.csv` | All 200 individual runs (Run B) |
| `results/environment.txt` | Machine, OS, Python version, GIL, power source, Low Power Mode |
| `results/console_log.txt` | Full console output of Run B (execution evidence) |
| `results/runA_power_changed_mid_run/` | First run, disturbed when the charger was connected during repetition 4 (Low Power Mode switched off). Kept as evidence of the power-mode effect. |

## How to run

```bash
python3 benchmark.py --quick        # 20-second smoke test, nothing saved
python3 benchmark.py                # full run: 40 configurations x 5 repetitions, writes results/
python3 benchmark.py --repeats 3 --workloads cpu_python io_wait
pip install matplotlib && python3 plot_results.py
```
Requirements: Python 3.9 or newer, standard library only (matplotlib only for the plots).
For consistent timings: connect the charger, close other apps, and do not use the computer during the run.

## Results (Run B: MacBook Air M2, macOS 26.6.2, CPython 3.9.6 with GIL, AC power, Low Power Mode off)

![speed-up](results/speedup.png)
![cores used](results/cores_used.png)

* **Pure-Python CPU work:** threads give **0.97-0.98x** (no gain) and never use more than **1.00 core**. The GIL lets only one thread run Python bytecode at a time. Processes (own interpreter, own GIL) reach 2.49x on 6.4 cores.
* **Waiting work:** threads scale almost perfectly: 4.00x (4 threads), 7.94x (8), and **15.79x with 16 threads on 8 cores**. Blocked threads release the GIL and use no CPU.
* **C-library CPU work (`hashlib`):** threads do run in parallel (3.92 cores busy with 4 threads), giving 3.18x, and 4.96x with 8. This is less than ideal, consistent with the slower efficiency cores and lower clocks when many cores are busy.
* **Tiny jobs:** threads are about 8x *slower* than a loop (about 9 µs overhead per job); processes are about 65x slower (about 90 µs per job for pickling and pipe transfer).

**Limitations:** per-thread core placement (P vs E) is not observable without administrator tools;
the waiting task is simulated with `time.sleep`; results are specific to CPython with a GIL.
