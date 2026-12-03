# The Computing Systems Investigator

Individual assignment, **Computing Systems** (BSc 1st Semester, Data Science & AI).
Investigator: Yash Sharma.

**Primary device:** Apple MacBook Air 13-inch (M2, 2022): 8-core CPU (4 performance + 4 efficiency),
8 GB unified LPDDR5 memory, 256 GB SSD, macOS 26.6.2 (arm64).
**Every measurement here was made locally on that laptop. No cloud or remote environment was used.**
Serial numbers, UUIDs, MAC and IP addresses are filtered out by the scripts and are not in this repository.

| Folder | Mission | What it contains |
|---|---|---|
| [`mission1-device-profile/`](mission1-device-profile) | 1. Know Your Machine | `collect_device_profile.sh` (built-in macOS utilities only) and its output `device_profile.txt` |
| [`mission2-task-monitor/`](mission2-task-monitor) | 2. Follow a Computing Task | `observe_task.py` (stage-by-stage recorder using `top`, `netstat`, `ioreg`, `sysctl`, `ps`), `analyse_mission2.py`, and the recorded data from opening Chrome with 5 tabs |
| [`mission3-threads-investigation/`](mission3-threads-investigation) | 3. Explore, Experiment and Build, **Option 2: Can multiple threads make a program faster?** | The working artefact: workloads, benchmark, plots, predictions and all results |

## Quick start

```bash
git clone https://github.com/Classicalmechny/computing-systems-investigator
cd computing-systems-investigator

# Mission 1 (macOS)
zsh mission1-device-profile/collect_device_profile.sh

# Mission 2 (macOS): 4-minute recording; the --autopilot option opens and closes Chrome itself
python3 mission2-task-monitor/observe_task.py                  # you perform the activity when prompted
pip install matplotlib && python3 mission2-task-monitor/analyse_mission2.py <tag>

# Mission 3 (any OS with Python 3.9+, no packages needed)
cd mission3-threads-investigation
python3 benchmark.py --quick     # 20-second smoke test
python3 benchmark.py             # full experiment, about 5 minutes, writes results/
python3 plot_results.py          # figures (needs matplotlib)
```

## Mission 3: headline result (Run B, median of 5 runs, Python 3.9.6 with GIL)

| Workload | 4 threads | 8 threads | 16 threads | 8 processes |
|---|---|---|---|---|
| CPU-bound, pure Python (prime counting) | 0.97x | 0.98x | 0.98x | 2.49x |
| Wait-bound (64 x 50 ms blocking waits) | 4.00x | 7.94x | 15.79x | 6.15x |
| CPU-bound inside C (`hashlib` SHA-256) | 3.18x | 4.96x | 5.39x | 2.11x |
| 10,000 tiny jobs (overhead) | 0.12x | 0.12x | 0.14x | 0.01x |

Threads only help when they spend their time outside the Python interpreter (waiting, or in C code
that releases the Global Interpreter Lock). See [`mission3-threads-investigation/README.md`](mission3-threads-investigation/README.md).

_AI use: scripts and documentation were written with Claude Code (Anthropic); the full AI-use record is in the submitted report._
