#!/usr/bin/env python3
"""Per-core CPU during each model_bench.py phase: model_cores.py RUN_DIR (model_bench.jsonl + mpstat.txt from the
same run; mpstat -P ALL 1 started with it, LC_ALL=C). Each phase spans from the previous record's epoch to its own."""
import json
import statistics as st
import sys
import time
from pathlib import Path

run = Path(sys.argv[1])
recs = [json.loads(line) for line in open(run / "model_bench.jsonl")]
lines = open(run / "mpstat.txt").read().splitlines()
day = time.strftime("%Y-%m-%d", time.localtime(recs[0]["epoch"]))
samples = []          # (epoch, cpu, busy %)
for line in lines:
    f = line.split()
    if len(f) < 12 or not f[1].isdigit() or f[0].count(":") != 2:
        continue
    t = time.mktime(time.strptime(f"{day} {f[0]}", "%Y-%m-%d %H:%M:%S"))
    samples.append((t, int(f[1]), 100 - float(f[11]) - float(f[5])))
out = []
for prev, rec in zip(recs, recs[1:]):
    if rec["phase"] in ("start", "end"):
        continue
    win = [s for s in samples if prev["epoch"] < s[0] <= rec["epoch"]]
    cores = {c: round(st.mean(b for t, cc, b in win if cc == c), 1) for c in range(4) if any(cc == c for _, cc, _ in win)}
    out.append({"phase": rec["phase"], "seed": rec.get("seed"), "cold": rec.get("cold"), "seconds": len(win) // 4,
                "cores_busy_mean": cores, "sum_busy_pct": round(sum(cores.values()), 1)})
for o in out:
    print(json.dumps(o))
