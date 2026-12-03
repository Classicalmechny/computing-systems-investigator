"""
Workloads for the investigation "Can multiple threads make a program faster?"

Every workload is split into a fixed list of independent JOBS (job 0 .. job N-1).
The sequential version and the concurrent versions run exactly the same jobs and
must return exactly the same total, so the comparison is between equivalent tasks.

  cpu_python  - CPU-bound work written in pure Python (counting primes by trial
                division). The Python interpreter must hold the Global Interpreter
                Lock (GIL) while it executes Python bytecode.
  io_wait     - Wait-bound work: each job blocks for 50 ms, standing in for a
                network request or slow disk read. A blocked thread releases the GIL.
  cpu_native  - CPU-bound work done inside a C library (SHA-256 hashing of an 8 MB
                buffer via hashlib). hashlib releases the GIL while it hashes large
                buffers, so this is "CPU work that does not need the GIL".
  tiny_tasks  - Thousands of very small jobs, to expose the overhead of handing
                work to threads/processes when each job is almost free.
"""
import hashlib
import time

# ----------------------------------------------------------------------------
# Sizes (FULL = the measurements reported; QUICK = fast smoke test)
# ----------------------------------------------------------------------------
SIZES = {
    "full":  {"cpu_python": (32, 12_000), "io_wait": (64, 0.05),
              "cpu_native": (32, 4),      "tiny_tasks": (10_000, 100)},
    "quick": {"cpu_python": (8, 3_000),   "io_wait": (16, 0.02),
              "cpu_native": (8, 1),       "tiny_tasks": (1_000, 100)},
}

_BUFFER = bytes(range(256)) * 32_768          # 8 MiB of data, built once per process


# ----------------------------------------------------------------------------
# Job functions. Each takes (job_index, parameter) and returns a number.
# They are module-level functions so worker processes can import them.
# ----------------------------------------------------------------------------
def cpu_python_job(i, chunk):
    """Count primes in [i*chunk, (i+1)*chunk) using pure-Python trial division."""
    count = 0
    for n in range(max(2, i * chunk), (i + 1) * chunk):
        if n % 2 == 0:
            count += n == 2
            continue
        d = 3
        prime = True
        while d * d <= n:
            if n % d == 0:
                prime = False
                break
            d += 2
        count += prime
    return count


def io_wait_job(i, seconds):
    """Block for `seconds` (like waiting for a server or a disk), then return 1."""
    time.sleep(seconds)
    return 1


def cpu_native_job(i, rounds):
    """Hash the 8 MiB buffer `rounds` times with SHA-256 (C code, releases the GIL)."""
    h = hashlib.sha256()
    for _ in range(rounds):
        h.update(_BUFFER)
    return int(h.hexdigest()[:8], 16) % 1000      # small checksum so totals can be compared


def tiny_job(i, n):
    """An almost-free job: add up 0..n-1."""
    return sum(range(n))


JOBS = {
    "cpu_python": cpu_python_job,
    "io_wait": io_wait_job,
    "cpu_native": cpu_native_job,
    "tiny_tasks": tiny_job,
}

DESCRIPTIONS = {
    "cpu_python": "CPU-bound, pure Python (prime counting) - needs the GIL",
    "io_wait": "Wait-bound (50 ms blocking wait per job) - GIL released while waiting",
    "cpu_native": "CPU-bound in C (SHA-256 hashing) - GIL released inside hashlib",
    "tiny_tasks": "10,000 near-empty jobs - measures coordination overhead",
}
