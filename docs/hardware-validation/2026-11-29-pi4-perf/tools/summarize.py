#!/usr/bin/env python3
"""Summarise sampler.jsonl runs: summarize.py DIR [DIR...] [--json OUT] [--skip S]

Per run: per-core CPU (mean and p95 of 1 s samples, user+system+irq), app process CPU (% of one core) and its threads
(named from the probe's thread map when present; else by TID), child processes (MAX30102 writer, model worker) with
their peak memory, app memory (RSS/PSS/USS first and last), threads, fds, SoC temperature and throttle flags.
--skip drops the first S seconds (start-up transients).
"""
import gzip
import json
import statistics as st
import sys
from pathlib import Path


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * (len(xs) - 1) + 0.5))] if xs else None


def slope(x, y):
    """Least-squares slope dy/dx."""
    mx, my = st.mean(x), st.mean(y)
    den = sum((a - mx) ** 2 for a in x)
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / den if den else 0.0


def load(path, skip):
    path = Path(path)
    if not path.exists() and path.with_name(path.name + ".gz").exists():
        path = path.with_name(path.name + ".gz")          # the copies under raw/ are gzipped
    opener = gzip.open if path.suffix == ".gz" else open
    rows = [json.loads(line) for line in opener(path, "rt")]
    return rows[skip:] if len(rows) > skip + 5 else rows


def summarise(d, skip=0):
    rows = load(Path(d) / "sampler.jsonl", skip)
    names = {}
    for r in rows:
        if r.get("threads_map"):
            names.update(r["threads_map"])
    app = min(int(p) for p in rows[0]["procs"])     # the root process has the lowest PID of its tree
    cores = {}
    for r in rows:
        for c, v in r["cores"].items():
            cores.setdefault(c, []).append(100 - v["idle"] - v["iowait"])
    out = {"run": Path(d).name, "seconds": len(rows),
           "cores_mean": {c: round(st.mean(v), 1) for c, v in sorted(cores.items())},
           "cores_p95": {c: round(pct(v, .95), 1) for c, v in sorted(cores.items())},
           "all_cores_mean": round(st.mean([st.mean(v) for v in cores.values()]), 1)}
    appcpu = [r["procs"][str(app)]["cpu_pct"] for r in rows if str(app) in r["procs"]]
    out["app_cpu_mean"] = round(st.mean(appcpu), 1)
    out["app_cpu_p95"] = round(pct(appcpu, .95), 1)
    thr = {}
    for r in rows:
        for tid, (p, _cpu) in r["procs"].get(str(app), {}).get("threads_pct", {}).items():
            thr.setdefault(names.get(tid, "tid" + tid), []).append(p)
    out["app_threads_mean"] = dict(sorted(((k, round(sum(v) / len(rows), 2)) for k, v in thr.items()),
                                          key=lambda kv: -kv[1]))
    mem = [r["procs"][str(app)]["mem"] for r in rows if str(app) in r["procs"] and r["procs"][str(app)].get("mem")]
    if mem:
        out["app_mem_mb_first"] = {k[:3]: round(mem[0][k] / 1024, 1) for k in ("rss_kb", "pss_kb", "uss_kb")}
        out["app_mem_mb_last"] = {k[:3]: round(mem[-1][k] / 1024, 1) for k in ("rss_kb", "pss_kb", "uss_kb")}
        out["app_rss_mb_max"] = round(max(m["rss_kb"] for m in mem) / 1024, 1)
        times = [r["t"] for r in rows if str(app) in r["procs"] and r["procs"][str(app)].get("mem")]
        if times[-1] - times[0] >= 600:       # trends only over runs of 10 min or more
            out["trend_per_hour"] = {
                "rss_mb": round(slope(times, [m["rss_kb"] / 1024 for m in mem]) * 3600, 2),
                "uss_mb": round(slope(times, [m["uss_kb"] / 1024 for m in mem]) * 3600, 2)}
    last = [r["procs"][str(app)] for r in rows if str(app) in r["procs"]][-1]
    procs = [r["procs"][str(app)] for r in rows if str(app) in r["procs"]]
    out["app_threads"] = [min(p["nthreads"] for p in procs), last["nthreads"], max(p["nthreads"] for p in procs)]
    out["app_fds"] = [min(p["fds"] for p in procs), last["fds"], max(p["fds"] for p in procs)]
    kids = {}
    for r in rows:
        for p, info in r["procs"].items():
            if int(p) == app:
                continue
            k = kids.setdefault(p, {"cmd": info["cmd"], "cpu": [], "rss": [], "pss": [], "uss": []})
            k["cpu"].append(info["cpu_pct"])
            if info.get("mem"):
                for key in ("rss", "pss", "uss"):
                    k[key].append(info["mem"][key + "_kb"])
    out["children"] = [{"cmd": k["cmd"][-70:], "seconds": len(k["cpu"]),
                        "cpu_mean": round(st.mean(k["cpu"]), 1), "cpu_p95": round(pct(k["cpu"], .95), 1),
                        "rss_mb_max": round(max(k["rss"]) / 1024, 1) if k["rss"] else None,
                        "pss_mb_max": round(max(k["pss"]) / 1024, 1) if k["pss"] else None,
                        "uss_mb_max": round(max(k["uss"]) / 1024, 1) if k["uss"] else None}
                       for k in kids.values() if len(k["cpu"]) >= 2]
    temps = [r["soc"]["temp_c"] for r in rows if r["soc"]["temp_c"] is not None]
    out["temp_c"] = [min(temps), round(st.mean(temps), 1), max(temps)] if temps else None
    out["throttled"] = sorted({r["soc"]["throttled"] for r in rows})
    out["cpu0_mhz"] = sorted({r["soc"]["cpu0_mhz"] for r in rows})
    return out


if __name__ == "__main__":
    args = sys.argv[1:]
    skip = 0
    if "--skip" in args:
        i = args.index("--skip")
        skip = int(args[i + 1])
        del args[i:i + 2]
    jout = None
    if "--json" in args:
        i = args.index("--json")
        jout = args[i + 1]
        del args[i:i + 2]
    res = [summarise(d, skip) for d in args]
    for r in res:
        print(json.dumps(r, ensure_ascii=False))
    if jout:
        Path(jout).write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
