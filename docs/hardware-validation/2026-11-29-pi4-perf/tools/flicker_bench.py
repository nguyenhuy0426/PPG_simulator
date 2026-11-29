#!/usr/bin/env python3
"""MAX30102 RED writer on the real bus: write-time regularity and CPU, Python writer vs native writer.

    cd <app dir> && .venv/bin/python flicker_bench.py OUT.jsonl [SECONDS]    (the GUI app must be stopped)

Refuses to run while the app's unit is active: this opens /dev/i2c-1 and writes the RED DAC (0x60) 1500 times a
second, exactly as the app's MAX30102 mode does, and two writers on the bus at once would corrupt both.
For each writer it starts the app's own program with the app's arguments (bus 1, 0x60, 1500, peak 1248), feeds it
on-levels at 200 Hz over stdin as SignalEngine does (a 75 bpm pulse between the preset DC 600 mV and 900 mV codes),
stops it with "q", and reports:
- the interval between successive writes (time stamped right after each SMBus write returns): mean, sd, p50, p99,
  p99.9, max, and how many exceed 1.5 and 3 periods;
- the writer's CPU time from wait4 (user + system) as % of one core, and its peak RSS;
- its own summary line (writes, I2C errors).
Python writer: run through a wrapper that patches smbus2.SMBus.write_byte_data with a time stamp (one perf_counter and
one list append per write on top of the original). Native writer: hw/native/max30102_flicker_timing (make -C hw/native
max30102_flicker_timing), which stamps with CLOCK_MONOTONIC after each ioctl.
"""
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import time

APP = os.getcwd()
ARGS = ["1", "0x60", "1500", "1248"]
PERIOD = 1 / 1500
PY_WRAPPER = r"""
import array, sys, time
import smbus2
stamps = array.array('d')
orig = smbus2.SMBus.write_byte_data
def timed(self, *a, **k):
    try:
        return orig(self, *a, **k)
    finally:
        stamps.append(time.perf_counter())
smbus2.SMBus.write_byte_data = timed
sys.path.insert(0, '.')
from hw import max30102_flicker
try:
    rc = max30102_flicker.main(['max30102_flicker.py'] + sys.argv[2:])
finally:
    with open(sys.argv[1], 'wb') as f:
        stamps.tofile(f)
raise SystemExit(rc)
"""


def levels(seconds):
    """(time offset, code) at 200 Hz: a 75 bpm pulse from 600 to 900 mV in DAC codes (4095 = 3.28 V)."""
    code = lambda mv: int(round(mv / 3280 * 4095))
    for i in range(int(seconds * 200)):
        t = i / 200
        x = 0.5 - 0.5 * math.cos(2 * math.pi * 1.25 * t)
        yield t, code(600 + 300 * x ** 2)


def run(argv, env, seconds):
    proc = subprocess.Popen(argv, cwd=APP, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env)
    t0 = time.perf_counter()
    last = None
    for t, c in levels(seconds):
        delay = t0 + t - time.perf_counter()
        if delay > 0:
            time.sleep(delay)
        if c != last:
            proc.stdin.write(f"{c}\n")
            proc.stdin.flush()
            last = c
    proc.stdin.write("q\n")
    proc.stdin.close()
    out = proc.stdout.read()
    _, status, usage = os.wait4(proc.pid, 0)
    wall = time.perf_counter() - t0
    return out.strip(), os.waitstatus_to_exitcode(status), usage, wall


def stats(stamps):
    d = sorted(b - a for a, b in zip(stamps, stamps[1:]))
    n = len(d)
    mean = sum(d) / n
    sd = math.sqrt(sum((x - mean) ** 2 for x in d) / n)
    q = lambda p: d[min(n - 1, int(p * n))] * 1e6
    return {"writes_stamped": len(stamps), "rate_hz": round(1 / mean, 3), "mean_us": round(mean * 1e6, 2),
            "sd_us": round(sd * 1e6, 2), "p50_us": round(q(.5), 1), "p99_us": round(q(.99), 1),
            "p999_us": round(q(.999), 1), "max_us": round(d[-1] * 1e6, 1),
            "over_1.5p": sum(1 for x in d if x > 1.5 * PERIOD), "over_3p": sum(1 for x in d if x > 3 * PERIOD)}


def main():
    out_path = sys.argv[1]
    seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 60.0
    active = subprocess.run(["systemctl", "--user", "is-active", "ppg-simulator"], capture_output=True, text=True)
    if active.stdout.strip() in ("active", "activating", "deactivating"):
        sys.exit("ppg-simulator is running: stop the app first (one I2C writer at a time)")
    native = os.path.join(APP, "hw", "native", "max30102_flicker_timing")
    env = {**os.environ, "PYTHONNOUSERSITE": "1"}
    env.pop("PYTHONPATH", None)
    cases = [("python", None), ("native", native)]
    if "--native-first" in sys.argv:
        cases.reverse()
    with open(out_path, "a") as f:
        for name, binary in cases:
            with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as tmp:
                stamp_path = tmp.name
            if binary is None:
                argv = [sys.executable, "-c", PY_WRAPPER, stamp_path, *ARGS]
                e = env
            else:
                if not os.access(binary, os.X_OK):
                    print(f"skip native: {binary} not built", file=sys.stderr)
                    continue
                argv = [binary, *ARGS]
                e = {**env, "MAX30102_FLICKER_TIMING": stamp_path}
            summary, rc, usage, wall = run(argv, e, seconds)
            raw = open(stamp_path, "rb").read()
            os.unlink(stamp_path)
            stamps = list(struct.unpack(f"{len(raw) // 8}d", raw))[10:]       # skip the start-up writes
            cpu = usage.ru_utime + usage.ru_stime
            rec = {"writer": name, "seconds": seconds, "rc": rc, "summary": summary, "wall_s": round(wall, 2),
                   "cpu_pct_of_core": round(100 * cpu / wall, 1), "user_s": round(usage.ru_utime, 2),
                   "sys_s": round(usage.ru_stime, 2), "peak_rss_mb": round(usage.ru_maxrss / 1024, 1),
                   "nvcsw": usage.ru_nvcsw, "nivcsw": usage.ru_nivcsw, **stats(stamps),
                   "temp_c": int(open("/sys/class/thermal/thermal_zone0/temp").read()) / 1000}
            line = json.dumps(rec)
            print(line, flush=True)
            f.write(line + "\n")


if __name__ == "__main__":
    main()
