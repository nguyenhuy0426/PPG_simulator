#!/usr/bin/env python3
"""analyze.py RAW_DIR TX.csv OUT.json — HR and SpO2 read by two MAX30102 from the app's two-LED MAX30102 mode.

Inputs (all produced with the app driving the LEDs; see README):
  RAW_DIR/serial.log[.gz] ESP32-S3 receiver: S,/T, per-sample lines of sensor 1 (RED side) and sensor 2 (IR side)
                         and the firmware's once-per-second R, reports, each with the laptop receive time
  RAW_DIR/schedule.tsv   laptop time of each command the schedule sent to the app (hr / spo2 / record)
  TX.csv[.gz]            the app's own recording of the commanded DAC codes at 100 Hz (Record CSV)

The app's estimators (core.rx_spo2 for SpO2, core.rx_heart_rate for HR) run on the received samples AND on the
transmitted codes, so the target is what the simulator really sent, not the number that was typed in.
Sensor samples are timed by sequence number (a line's receive time is bursty): t = a + seq / fs, fitted per sensor.
"""
import csv
import json
import math
import os
import statistics as st
import sys
from collections import namedtuple

import numpy as np
from scipy.signal import butter, sosfiltfilt

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
from core.rx_heart_rate import estimate_rx_rate          # noqa: E402
from core.rx_spo2 import estimate_rx_spo2                # noqa: E402

Sample = namedtuple("Sample", "timestamp raw saturated")
SETTLE_S = 12.0          # the firmware's 8 s window and the model's transitions: dropped from each segment
GENERATOR = (110.0, 25.0)     # SpO2 = A - B R of the generator (calibration.py default)
OPTICAL = (112.85, 30.95)     # fitted on the 26 Nov two-pass bench, applied unchanged
LOWPASS_HZ = 5.0
SENSOR_FS_TOL = 0.05


def _open(path):
    import gzip
    return gzip.open(path + ".gz", "rt", errors="replace") if not os.path.exists(path) else open(path, errors="replace")


def read_serial(path):
    streams = {"S": [], "T": []}
    reports = {"s1": [], "s2": []}
    for line in _open(path):
        stamp, _, rest = line.partition(" ")
        try:
            t = float(stamp)
        except ValueError:
            continue
        if rest[:2] in ("S,", "T,"):
            f = rest.rstrip().split(",")
            try:
                streams[rest[0]].append((t, int(f[1]), int(f[2]), int(f[3])))
            except (IndexError, ValueError):
                pass
        elif rest.startswith("R,"):
            try:
                d = json.loads(rest[2:])
            except ValueError:
                continue
            key = "s2" if "s2" in d else "s1"
            d = d.get("s2", d)
            if "state" in d:
                reports[key].append((t, d))
    return {k: np.array(v, dtype=float) for k, v in streams.items()}, reports


def sensor_times(rows):
    """(timestamps, fs): sample time = a + seq / fs fitted to the receive times (their burst delay is one-sided)."""
    seq, arrival = rows[:, 1], rows[:, 0]
    fs = (seq[-1] - seq[0]) / (arrival[-1] - arrival[0])
    a = np.median(arrival - seq / fs)
    return a + seq / fs, fs


def lowpass(x, fs):
    return sosfiltfilt(butter(4, LOWPASS_HZ, fs=fs, output="sos"), x)


def samples_of(t, x):
    return [Sample(float(ti), float(xi), False) for ti, xi in zip(t, x)]


def segments(schedule_path):
    rows = [line.rstrip("\n").split("\t") for line in open(schedule_path)]
    out = []
    for (t0, label, cmd), nxt in zip(rows, rows[1:]):
        if label in ("end",):
            break
        out.append({"label": label, "cmd": json.loads(cmd), "t0": float(t0), "t1": float(nxt[0])})
    return out


def tx_rows(path):
    ir, red = [], []
    with _open(path) as f:
        for row in csv.DictReader(f):
            ir.append(float(row["IR_Raw"]))
            red.append(float(row["RED_Raw"]))
    return np.array(ir), np.array(red)


def window(t, lo, hi):
    return (t >= lo) & (t <= hi)


def estimate(ir_t, ir_x, red_t, red_x, hz):
    out = {}
    for name, (a, b) in (("generator", GENERATOR), ("optical", OPTICAL)):
        r = estimate_rx_spo2(samples_of(ir_t, ir_x), samples_of(red_t, red_x), a, b, hz=hz)
        out[name] = {"spo2": r.spo2, "R": r.ratio, "reason": r.reason}
    return out


def main(raw_dir, tx_csv, out_json):
    streams, reports = read_serial(os.path.join(raw_dir, "serial.log"))
    segs = segments(os.path.join(raw_dir, "schedule.tsv"))
    s1_t, fs1 = sensor_times(streams["S"])
    s2_t, fs2 = sensor_times(streams["T"])
    # each sensor's two channels see the same light of its LED; the mean of the two is the sensor's signal
    s1_x = lowpass((streams["S"][:, 2] + streams["S"][:, 3]) / 2, fs1)     # RED LED side
    s2_x = lowpass((streams["T"][:, 2] + streams["T"][:, 3]) / 2, fs2)     # IR LED side
    tx_ir, tx_red = tx_rows(tx_csv)
    tx_t = segs[0]["t0"] + 0.8 + np.arange(len(tx_ir)) / 100.0             # recording starts with the first command
    result = {"fs_sensor1": fs1, "fs_sensor2": fs2, "segments": []}
    for seg in segs:
        lo, hi = seg["t0"] + SETTLE_S, seg["t1"] - 1.0
        w1, w2, wt = window(s1_t, lo, hi), window(s2_t, lo, hi), window(tx_t, lo, hi)
        if w1.sum() < 500 or w2.sum() < 500 or wt.sum() < 500:
            continue
        rx = estimate(s2_t[w2], s2_x[w2], s1_t[w1], s1_x[w1], 100.0)
        tx = estimate(tx_t[wt], tx_ir[wt], tx_t[wt], tx_red[wt], 100.0)
        hr_rx = {}
        for name, (t, x) in (("sensor1_red", (s1_t[w1], s1_x[w1])), ("sensor2_ir", (s2_t[w2], s2_x[w2]))):
            r = estimate_rx_rate(samples_of(t, x), hz=50.0)
            hr_rx[name] = {"bpm": r.bpm, "reason": r.reason}
        hr_tx = estimate_rx_rate(samples_of(tx_t[wt], tx_ir[wt]), hz=50.0)
        fw = {}
        for key, name in (("s1", "sensor1_red"), ("s2", "sensor2_ir")):
            rep = [d for t, d in reports[key] if lo <= t <= hi]
            ok = [d["hr"] for d in rep if d["state"] == "OK"]
            fw[name] = {"reports": len(rep), "ok": len(ok), "hr_mean": round(st.mean(ok), 2) if ok else None,
                        "hr_sd": round(st.pstdev(ok), 2) if len(ok) > 1 else None,
                        "lost": max((d.get("lost", 0) for d in rep), default=None),
                        "i2c_err": max((d.get("i2c_err", 0) for d in rep), default=None)}
        result["segments"].append({"label": seg["label"], "cmd": seg["cmd"], "seconds": round(hi - lo, 1),
                                   "tx": tx, "rx": rx, "hr_tx": {"bpm": hr_tx.bpm, "reason": hr_tx.reason},
                                   "hr_estimator": hr_rx, "hr_firmware": fw})
    json.dump(result, open(out_json, "w"), indent=1)
    print(f"sensor sample rates: {fs1:.2f} / {fs2:.2f} Hz")
    for s in result["segments"]:
        f = lambda v: "  -  " if v is None else f"{v:6.2f}"
        g = lambda d, k: f(d[k]["spo2"]) if d[k]["spo2"] is not None else f"({d[k]['reason']})"
        print(f"{s['label']:8s} TX gen {g(s['tx'], 'generator')} | RX gen {g(s['rx'], 'generator')} "
              f"opt {g(s['rx'], 'optical')} | HR tx {f(s['hr_tx']['bpm'])} est s1 {f(s['hr_estimator']['sensor1_red']['bpm'])} "
              f"s2 {f(s['hr_estimator']['sensor2_ir']['bpm'])} | fw s1 {s['hr_firmware']['sensor1_red']['ok']}/"
              f"{s['hr_firmware']['sensor1_red']['reports']} {f(s['hr_firmware']['sensor1_red']['hr_mean'])} "
              f"s2 {s['hr_firmware']['sensor2_ir']['ok']}/{s['hr_firmware']['sensor2_ir']['reports']} "
              f"{f(s['hr_firmware']['sensor2_ir']['hr_mean'])}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
