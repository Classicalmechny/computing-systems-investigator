#!/usr/bin/env python3
"""
Mission 2 - Follow a Computing Task
Stage-by-stage system recorder for macOS (Python 3.9+, standard library only).

It samples the machine roughly once per second through FOUR stages
(BEFORE -> DURING -> AFTER -> ON CLOSING) while the user performs an
everyday activity (here: opening Google Chrome and loading websites).
At each stage change it speaks an instruction (macOS `say`) and shows a
notification, and it reminds the user when to take an Activity Monitor
screenshot.

Only built-in macOS utilities are used as data sources:
  top      -> CPU %, process count, thread count, physical memory, per-process CPU/threads/memory
  sysctl   -> swap in use
  netstat  -> cumulative bytes received/sent on the Wi-Fi interface (en0)
  ioreg    -> cumulative bytes read/written by the internal SSD
  ps       -> full Chrome process list at the middle of each stage (process types)

Privacy: MAC/IP addresses from netstat are never stored; only byte counters.

Usage:
  python3 observe_task.py                 # full 4-minute run (with voice prompts)
  python3 observe_task.py --scale 0.1 --quiet   # quick self-test (24 s, silent)
"""
import argparse
import csv
import datetime as dt
import os
import re
import subprocess
import time

# (stage, start_second, end_second, spoken instruction, screenshot_reminder_second)
STAGES = [
    ("before", 0, 45,
     "Stage one. Before. Chrome must be closed. Do not touch anything.", 25),
    ("during", 45, 120,
     "Stage two. During. Open Chrome now and load your five websites, one per tab.", 100),
    ("after", 120, 180,
     "Stage three. After. Stop interacting. Leave Chrome open and let it settle.", 160),
    ("closing", 180, 240,
     "Stage four. On closing. Quit Chrome completely now, with Command Q.", 220),
]

BROWSER_MATCH = "chrome"          # case-insensitive match on the process name
NET_IF = "en0"                    # Wi-Fi interface (default route on this Mac)

# --autopilot: the activity is performed by this script instead of by hand.
# Chrome is started with a separate, empty, temporary profile so the user's own
# tabs/accounts are not involved and every site is loaded with a cold cache.
SITES = [
    "https://www.wikipedia.org",
    "https://www.youtube.com",
    "https://github.com",
    "https://www.bbc.com/news",
    "https://www.google.com/maps",
]
SITE_GAP_S = 10                   # one new tab every 10 s, like a person opening tabs
CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")


# ----------------------------------------------------------------- helpers
def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True).stdout


def to_mb(value, unit):
    value = float(value)
    return {"B": value / 1048576, "K": value / 1024, "M": value, "G": value * 1024}[unit]


def notify(text, quiet):
    print(f"\n>>> {text}\n", flush=True)
    if quiet:
        return
    subprocess.Popen(["say", text])
    subprocess.Popen(["osascript", "-e",
                      f'display notification "{text}" with title "Mission 2 recorder"'])


# ----------------------------------------------------------- data sources
ROW = re.compile(r"^(\d+)\s+(.+?)\s+([\d.]+)\s+(\d+)(?:/\d+)?\s+([\d.]+)([BKMG])[+-]?\s*$")


def top_sample():
    """Two top samples 1 s apart; the 2nd has valid CPU deltas. Returns dict."""
    out = run(["top", "-l", "2", "-s", "1", "-n", "1000", "-o", "cpu",
               "-stats", "pid,command,cpu,th,mem"])
    block = "Processes:" + out.split("Processes:")[-1]
    s = {}
    m = re.search(r"Processes: (\d+) total.*?(\d+) threads", block)
    s["procs_total"], s["threads_total"] = int(m.group(1)), int(m.group(2))
    m = re.search(r"CPU usage: ([\d.]+)% user, ([\d.]+)% sys, ([\d.]+)% idle", block)
    s["cpu_user"], s["cpu_sys"], s["cpu_idle"] = map(float, m.groups())
    m = re.search(r"Load Avg: ([\d.]+)", block)
    s["load_1m"] = float(m.group(1))
    for key, pat in [("mem_used_mb", r"PhysMem: (\d+)([BKMG]) used"),
                     ("mem_wired_mb", r"(\d+)([BKMG]) wired"),
                     ("mem_compressor_mb", r"(\d+)([BKMG]) compressor"),
                     ("mem_unused_mb", r"(\d+)([BKMG]) unused")]:
        m = re.search(pat, block)
        s[key] = round(to_mb(*m.groups()), 1) if m else 0.0

    # per-process rows -> browser totals
    b_procs = b_threads = 0
    b_cpu = b_mem = 0.0
    in_rows = False
    for line in block.splitlines():
        if line.startswith("PID"):
            in_rows = True
            continue
        if not in_rows:
            continue
        r = ROW.match(line.strip())
        if r and BROWSER_MATCH in r.group(2).lower():
            b_procs += 1
            b_cpu += float(r.group(3))
            b_threads += int(r.group(4))
            b_mem += to_mb(r.group(5), r.group(6))
    s.update(browser_procs=b_procs, browser_threads=b_threads,
             browser_cpu_pct=round(b_cpu, 1), browser_mem_mb=round(b_mem, 1))
    return s


def swap_used_mb():
    m = re.search(r"used = ([\d.]+)M", run(["sysctl", "-n", "vm.swapusage"]))
    return float(m.group(1)) if m else 0.0


def net_bytes():
    for line in run(["netstat", "-ibn", "-I", NET_IF]).splitlines():
        f = line.split()
        if len(f) >= 10 and f[2].startswith("<Link#"):
            return int(f[6]), int(f[9])          # Ibytes, Obytes (address column discarded)
    return 0, 0


def disk_bytes():
    out = run(["ioreg", "-c", "IOBlockStorageDriver", "-r", "-w", "0", "-k", "Statistics"])
    rd = sum(int(x) for x in re.findall(r'"Bytes \(Read\)"=(\d+)', out))
    wr = sum(int(x) for x in re.findall(r'"Bytes \(Write\)"=(\d+)', out))
    return rd, wr


def top_text_snapshot():
    """Text equivalent of an Activity Monitor screenshot: top header + top 10 by CPU."""
    out = run(["top", "-l", "2", "-s", "1", "-n", "10", "-o", "cpu",
               "-stats", "pid,command,cpu,th,mem"])
    block = "Processes:" + out.split("Processes:")[-1]
    keep = [l for l in block.splitlines()
            if not l.startswith(("SharedLibs", "MemRegions")) and l.strip()]
    return "\n".join(keep)


def autopilot_open_sites(profile, log):
    import threading

    def worker():
        for k, url in enumerate(SITES):
            if k == 0:
                subprocess.run(["open", "-na", "Google Chrome", "--args",
                                f"--user-data-dir={profile}", "--no-first-run",
                                "--no-default-browser-check", url])
            else:   # same profile dir -> handed to the running Chrome as a new tab
                subprocess.run([CHROME_BIN, f"--user-data-dir={profile}", url],
                               capture_output=True)
            log(f"autopilot: opened tab {k + 1}/5  {url}")
            time.sleep(SITE_GAP_S)
    threading.Thread(target=worker, daemon=True).start()


WINID = os.path.join(HERE, "winid")        # compiled from winid.swift (window id lookup)


def screenshot(owner, path, log):
    """Real window screenshot with macOS `screencapture` (needs Screen Recording permission)."""
    try:
        wid = run([WINID, owner]).strip()
        if wid and wid != "0":
            r = subprocess.run(["screencapture", "-x", "-o", "-l", wid, path], capture_output=True, text=True)
            log(f"screenshot {'saved' if r.returncode == 0 else 'FAILED'}: {os.path.basename(path)}")
    except Exception as e:
        log(f"screenshot failed: {e}")


def autopilot_quit_chrome(log):
    subprocess.run(["osascript", "-e", 'tell application "Google Chrome" to quit'])
    log("autopilot: asked Chrome to quit (same as Cmd+Q)")


def browser_breakdown():
    """Full Chrome process list with Chromium process type (from --type= flag)."""
    rows = []
    for line in run(["ps", "-axww", "-o", "pid=,rss=,%cpu=,args="]).splitlines():
        if "Google Chrome" not in line:
            continue
        f = line.split(None, 3)
        args = f[3]
        name = os.path.basename(args.split(" --")[0])
        t = re.search(r"--type=([\w-]+)", args)
        sub = re.search(r"--utility-sub-type=([\w.]+)", args)
        ptype = t.group(1) if t else ("crash reporter" if "crashpad" in name else "browser (main)")
        if sub:
            ptype += f" [{sub.group(1).split('.')[0]}]"
        rows.append((int(f[0]), round(int(f[1]) / 1024, 1), float(f[2]), name, ptype))
    return rows


# --------------------------------------------------------------- main loop
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scale", type=float, default=1.0, help="time scale (0.1 = 10x shorter test run)")
    ap.add_argument("--quiet", action="store_true", help="no voice / notifications")
    ap.add_argument("--tag", default=dt.datetime.now().strftime("%Y%m%d-%H%M%S"))
    ap.add_argument("--autopilot", metavar="PROFILE_DIR",
                    help="perform the Chrome activity automatically using this temporary profile dir")
    a = ap.parse_args()
    if a.autopilot:
        a.quiet = True            # no per-stage voice prompts; only start/end announcements
        subprocess.run(["say", "Mission 2 recording started. Please do not use the Mac for four minutes."])
    os.makedirs(DATA, exist_ok=True)

    stages = [(n, s0 * a.scale, s1 * a.scale, msg, shot * a.scale) for n, s0, s1, msg, shot in STAGES]
    total = stages[-1][2]
    samples_path = os.path.join(DATA, f"samples_{a.tag}.csv")
    events_path = os.path.join(DATA, f"events_{a.tag}.txt")
    snap_path = os.path.join(DATA, f"chrome_processes_{a.tag}.txt")

    events = open(events_path, "w")
    snaps = open(snap_path, "w")
    def log(event):
        line = f"{dt.datetime.now():%H:%M:%S}  t={time.time() - t0:6.1f}s  {event}"
        events.write(line + "\n"); events.flush(); print(line, flush=True)

    fields = ["t_s", "clock", "stage", "cpu_user", "cpu_sys", "cpu_idle", "load_1m",
              "procs_total", "threads_total", "mem_used_mb", "mem_wired_mb",
              "mem_compressor_mb", "mem_unused_mb", "swap_used_mb",
              "net_in_bytes", "net_out_bytes", "disk_read_bytes", "disk_write_bytes",
              "browser_procs", "browser_threads", "browser_cpu_pct", "browser_mem_mb"]
    f = open(samples_path, "w", newline="")
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader()

    t0 = time.time()
    announced, reminded, snapped = set(), set(), set()
    log("recording started")
    while True:
        t = time.time() - t0
        if t >= total:
            break
        stage = next(n for n, s0, s1, *_ in stages if s0 <= t < s1)
        for n, s0, s1, msg, shot in stages:
            if n == stage and n not in announced:
                announced.add(n); log(f"STAGE -> {n.upper()}"); notify(msg, a.quiet)
                if a.autopilot and n == "during":
                    autopilot_open_sites(a.autopilot, log)
                if a.autopilot and n == "closing":
                    autopilot_quit_chrome(log)
            if n == stage and t >= shot and n not in reminded:
                reminded.add(n)
                if a.autopilot and os.path.exists(WINID):
                    shots = os.path.join(DATA, f"screenshots_{a.tag}")
                    os.makedirs(shots, exist_ok=True)
                    screenshot("Activity Monitor", os.path.join(shots, f"{n}_activity_monitor.png"), log)
                    if n in ("during", "after"):
                        screenshot("Google Chrome", os.path.join(shots, f"{n}_chrome_window.png"), log)
                if a.autopilot:
                    log(f"top text snapshot ({n})")
                    snaps.write(f"\n##### {n.upper()} - top snapshot at {dt.datetime.now():%H:%M:%S} "
                                f"(text equivalent of an Activity Monitor screenshot) #####\n")
                    snaps.write(top_text_snapshot() + "\n"); snaps.flush()
                else:
                    log(f"screenshot reminder ({n})")
                    notify(f"Take your {n} screenshot of Activity Monitor now.", a.quiet)
            if n == stage and t >= (s0 + s1) / 2 and n not in snapped:
                snapped.add(n)
                rows = browser_breakdown()
                snaps.write(f"\n=== {n.upper()} stage snapshot at {dt.datetime.now():%H:%M:%S} "
                            f"- {len(rows)} Chrome processes ===\n")
                snaps.write(f"{'PID':>6} {'RSS_MB':>8} {'%CPU':>6}  {'PROCESS TYPE':<34} NAME\n")
                for pid, rss, cpu, name, ptype in sorted(rows, key=lambda r: -r[1]):
                    snaps.write(f"{pid:>6} {rss:>8} {cpu:>6}  {ptype:<34} {name}\n")
                snaps.flush()
        s = top_sample()                      # takes ~1 s
        s["swap_used_mb"] = swap_used_mb()
        s["net_in_bytes"], s["net_out_bytes"] = net_bytes()
        s["disk_read_bytes"], s["disk_write_bytes"] = disk_bytes()
        s.update(t_s=round(time.time() - t0, 2), clock=f"{dt.datetime.now():%H:%M:%S}", stage=stage)
        w.writerow(s); f.flush()
        print(f"t={s['t_s']:6.1f}s {stage:<8} CPU {s['cpu_user']+s['cpu_sys']:5.1f}%  "
              f"mem {s['mem_used_mb']:6.0f}MB  comp {s['mem_compressor_mb']:5.0f}MB  "
              f"threads {s['threads_total']}  chrome procs {s['browser_procs']:2d} "
              f"thr {s['browser_threads']:4d} mem {s['browser_mem_mb']:6.0f}MB", flush=True)
    log("recording finished")
    notify("Recording finished. Thank you.", a.quiet)
    if a.autopilot:
        subprocess.run(["say", "Mission 2 recording finished."])
    f.close(); events.close(); snaps.close()
    print("\nSaved:", samples_path, events_path, snap_path, sep="\n  ")


if __name__ == "__main__":
    main()
