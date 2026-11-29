#!/usr/bin/env python3
"""Resource sampler for the PPG app on the Raspberry Pi 4 (system python3, stdlib only, read-only /proc and /sys).

    python3 sampler.py OUT.jsonl SECONDS [--pid PID] [--smaps-every N]

Every second it appends one JSON line with:
- per-core CPU use from /proc/stat (user, system, iowait, irq+softirq, idle; percent of that core);
- the app process (PID, or the newest `python ... main.py` of this user) and every descendant process
  (the MAX30102 writer, a model worker): per-thread CPU % from /proc/<pid>/task/<tid>/stat, thread count, fd count;
- every --smaps-every seconds (default 5): Rss / Pss / USS (Private_Clean + Private_Dirty) / Swap from
  /proc/<pid>/smaps_rollup of each of those processes;
- SoC temperature (thermal_zone0), CPU0 clock and the firmware throttle flags
  (/sys/devices/platform/soc/soc:firmware/get_throttled; `vcgencmd` needs the video group, which this user lacks).
Thread names come from the probe's thread map (tools/probe/sitecustomize.py) when it is present.
"""
import json
import os
import sys
import time

CLK = os.sysconf("SC_CLK_TCK")
THROTTLED = "/sys/devices/platform/soc/soc:firmware/get_throttled"
THREAD_MAP = os.path.expanduser("~/.cache/ppg-perf/threads.json")


def read(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return None


def cpu_times():
    out = {}
    for line in (read("/proc/stat") or "").splitlines():
        if line.startswith("cpu") and line[3:4].isdigit():
            name, *v = line.split()
            v = list(map(int, v[:8]))
            out[name] = v          # user nice system idle iowait irq softirq steal
    return out


def core_pct(prev, cur):
    res = {}
    for name, v in cur.items():
        p = prev.get(name)
        if p is None:
            continue
        d = [a - b for a, b in zip(v, p)]
        tot = sum(d) or 1
        res[name] = {"usr": round(100 * (d[0] + d[1]) / tot, 1), "sys": round(100 * d[2] / tot, 1),
                     "iowait": round(100 * d[4] / tot, 1), "irq": round(100 * (d[5] + d[6]) / tot, 1),
                     "idle": round(100 * d[3] / tot, 1)}
    return res


def find_app():
    best = None
    uid = os.getuid()
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        cmd = read(f"/proc/{pid}/cmdline")
        if not cmd or "main.py" not in cmd or "python" not in cmd:
            continue
        try:
            st = os.stat(f"/proc/{pid}")
        except OSError:
            continue
        if st.st_uid != uid:
            continue
        start = int(read(f"/proc/{pid}/stat").rsplit(")", 1)[1].split()[19])
        if best is None or start > best[0]:
            best = (start, int(pid))
    return best[1] if best else None


def children_map():
    kids = {}
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        st = read(f"/proc/{pid}/stat")
        if not st:
            continue
        ppid = int(st.rsplit(")", 1)[1].split()[1])
        kids.setdefault(ppid, []).append(int(pid))
    return kids


def tree(root):
    kids, out, todo = children_map(), [], [root]
    while todo:
        p = todo.pop()
        out.append(p)
        todo.extend(kids.get(p, []))
    return out


def thread_ticks(pid):
    out = {}
    try:
        tids = os.listdir(f"/proc/{pid}/task")
    except OSError:
        return out
    for tid in tids:
        st = read(f"/proc/{pid}/task/{tid}/stat")
        if not st:
            continue
        f = st.rsplit(")", 1)[1].split()
        out[int(tid)] = (int(f[11]) + int(f[12]), int(f[36]))   # utime+stime, last CPU
    return out


def smaps(pid):
    txt = read(f"/proc/{pid}/smaps_rollup")
    if not txt:
        return None
    v = {}
    for line in txt.splitlines()[1:]:
        k, _, rest = line.partition(":")
        v[k] = int(rest.split()[0])
    return {"rss_kb": v.get("Rss"), "pss_kb": v.get("Pss"),
            "uss_kb": v.get("Private_Clean", 0) + v.get("Private_Dirty", 0),
            "anon_kb": v.get("Anonymous"), "swap_kb": v.get("Swap")}


def proc_info(pid):
    cmd = (read(f"/proc/{pid}/cmdline") or "").replace("\0", " ").strip()
    try:
        fds = len(os.listdir(f"/proc/{pid}/fd"))
    except OSError:
        fds = None
    return {"cmd": cmd[-120:], "fds": fds}


def soc():
    t = read("/sys/class/thermal/thermal_zone0/temp")
    f = read("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq")
    th = read(THROTTLED)
    return {"temp_c": int(t) / 1000 if t else None, "cpu0_mhz": int(f) // 1000 if f else None,
            "throttled": th.strip() if th else None}


def main():
    out, seconds = sys.argv[1], float(sys.argv[2])
    pid = int(sys.argv[sys.argv.index("--pid") + 1]) if "--pid" in sys.argv else find_app()
    every = int(sys.argv[sys.argv.index("--smaps-every") + 1]) if "--smaps-every" in sys.argv else 5
    if pid is None:
        sys.exit("app process not found")
    prev_cpu, prev_thr, prev_t = cpu_times(), {}, time.monotonic()
    for p in tree(pid):
        prev_thr[p] = thread_ticks(p)
    end, n = time.monotonic() + seconds, 0
    with open(out, "a") as f:
        while time.monotonic() < end and os.path.exists(f"/proc/{pid}"):
            time.sleep(1.0 - (time.monotonic() - prev_t) % 1.0)
            now = time.monotonic()
            dt = now - prev_t
            cur_cpu = cpu_times()
            rec = {"t": time.time(), "cores": core_pct(prev_cpu, cur_cpu), "soc": soc(), "procs": {}}
            try:
                rec["threads_map"] = json.loads(read(THREAD_MAP) or "{}") if n % 30 == 0 else None
            except ValueError:
                rec["threads_map"] = None
            for p in tree(pid):
                cur = thread_ticks(p)
                old = prev_thr.get(p, {})
                thr = {}
                for tid, (ticks, cpu) in cur.items():
                    if tid in old:
                        thr[tid] = [round(100 * (ticks - old[tid][0]) / CLK / dt, 1), cpu]
                info = proc_info(p)
                info["nthreads"] = len(cur)
                info["threads_pct"] = thr
                info["cpu_pct"] = round(sum(v[0] for v in thr.values()), 1)
                if n % every == 0:
                    info["mem"] = smaps(p)
                rec["procs"][p] = info
                prev_thr[p] = cur
            f.write(json.dumps(rec) + "\n")
            f.flush()
            prev_cpu, prev_t, n = cur_cpu, now, n + 1


if __name__ == "__main__":
    main()
