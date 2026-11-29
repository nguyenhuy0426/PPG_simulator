#!/usr/bin/env python3
"""Aggregate the probe's 30 s DAC-tick records (PPG_PERF_DACTIME=1): dac_ticks.py PROBE_LOG [PROBE_LOG...]

Per log: number of 30 s windows, tick-weighted mean interval, mean of the per-window sd / p99, worst max, ticks more than
2 periods apart per minute, and the ring fill growth (samples per minute, from the engine's buffer_fill) with the
engine's overrun / dropped-sample counters at the end. The first window (start-up) is skipped."""
import gzip
import json
import sys

for path in sys.argv[1:]:
    opener = gzip.open if path.endswith(".gz") else open
    recs = [json.loads(l) for l in opener(path, "rt") if l.startswith('{"t"') and '"dac_ticks"' in l][1:]
    if len(recs) < 2:
        print(json.dumps({"log": path, "windows": len(recs)}))
        continue
    n = sum(r["dac_ticks"] for r in recs)
    span_min = (recs[-1]["t"] - recs[0]["t"]) / 60
    fill = [r["stats"]["buffer_fill"] for r in recs]
    print(json.dumps({
        "log": path, "windows": len(recs), "ticks": n,
        "mean_ms": round(sum(r["mean_ms"] * r["dac_ticks"] for r in recs) / n, 4),
        "sd_ms": round(sum(r["sd_ms"] for r in recs) / len(recs), 3),
        "p99_ms": round(sum(r["p99_ms"] for r in recs) / len(recs), 2),
        "max_ms": max(r["max_ms"] for r in recs),
        "over_2p_per_min": round(sum(r["over_2p"] for r in recs) / (len(recs) * 0.5), 1),
        "fill_first_last": [fill[0], fill[-1]],
        "fill_growth_per_min": round((fill[-1] - fill[0]) / span_min, 1) if span_min > 0 else None,
        "overruns": recs[-1]["stats"]["overruns"], "dropped_samples": recs[-1]["stats"]["dropped_samples"],
        "underruns": recs[-1]["stats"]["underruns"]}))
