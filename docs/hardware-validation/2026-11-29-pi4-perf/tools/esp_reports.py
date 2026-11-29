#!/usr/bin/env python3
"""Summarise the ESP32-S3 + MAX30102 receiver's one-per-second R, reports (firmware/esp32s3_max30102) in a serial log
written by docs/hardware-validation/2026-11-23-max30102/serial_log.py: esp_reports.py LOG[.gz] [--skip S]

Only the main sensor's reports count (the second sensor's carry an "s2" key). --skip drops the first S seconds
(the firmware's 8 s window filling after a change)."""
import gzip
import json
import statistics as st
import sys

skip = float(sys.argv[sys.argv.index("--skip") + 1]) if "--skip" in sys.argv else 0.0
rows = []
opener = gzip.open if sys.argv[1].endswith(".gz") else open
for line in opener(sys.argv[1], "rt", errors="replace"):
    stamp, _, rest = line.partition(" ")
    if not rest.startswith("R,"):
        continue
    try:
        r = json.loads(rest[2:])
    except ValueError:
        continue
    if "s2" in r:
        continue
    rows.append((float(stamp), r))
t0 = rows[0][0] if rows else 0.0
rows = [r for t, r in rows if t - t0 >= skip]
ok = [r for r in rows if r.get("state") == "OK"]
hr = [r["hr"] for r in ok]
print(json.dumps({"log": sys.argv[1], "reports": len(rows), "ok": len(ok),
                  "states": {s: sum(1 for r in rows if r.get("state") == s) for s in {r.get("state") for r in rows}},
                  "hr_mean": round(st.mean(hr), 2) if hr else None, "hr_sd": round(st.pstdev(hr), 2) if hr else None,
                  "hr_min": min(hr) if hr else None, "hr_max": max(hr) if hr else None,
                  "lost": max((r.get("lost", 0) for r in rows), default=None),
                  "i2c_err": max((r.get("i2c_err", 0) for r in rows), default=None)}))
