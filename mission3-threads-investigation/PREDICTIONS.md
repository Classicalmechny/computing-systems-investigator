# Predictions (recorded BEFORE the experiment was run)

Recorded: 2026-12-03 14:59:05 IST on the investigation device (MacBook Air M2, 8 cores, Python 3.9.6).
No benchmark timings had been seen when these were written.

Question asked: if the work is split across **4 threads** instead of run sequentially,
what happens to the run time?

| Workload | My prediction |
|---|---|
| 1. CPU-heavy, pure Python (prime counting) | About 4x faster |
| 2. Wait-heavy (64 jobs x 50 ms blocking wait) | About 4x faster |
| 3. CPU-heavy inside a C library (SHA-256 via hashlib) | About 4x faster |

Reasoning (based on the rationale of the option I selected: "the 4 threads run on 4 separate
cores at the same time"; wording drafted with Claude and accepted by me):

My MacBook Air has an 8-core M2, so I expected the operating system to place 4 threads on 4
different cores and run them simultaneously. If each thread does a quarter of the jobs, all
three tasks should finish in about a quarter of the time. For the waiting task, 4 threads can
wait at the same time, so 64 waits should also take about a quarter as long. I did not expect
the *type* of work (pure Python, waiting, or C library code) to change the answer.
