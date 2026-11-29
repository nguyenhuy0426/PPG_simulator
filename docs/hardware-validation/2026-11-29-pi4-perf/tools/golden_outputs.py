#!/usr/bin/env python3
"""Signal-output fingerprints of an app checkout, to compare two commits sample for sample.

    cd <app dir> && PPG_DRY_RUN=1 .venv/bin/python golden_outputs.py [OUT.json]

Dry run only: no I2C, no thread started. For each case the engine is driven tick by tick exactly as its generation
thread does (_generate_one_tick), the ring is drained as the DAC thread does (_pop_dac_sample), and the SHA-256 of the
resulting DAC code sequence (and of the display values) is printed:
- every Classic condition, with seeded noise and random.seed (the model's beat-to-beat variation);
- the same in MAX30102 mode: the RED on-levels the DAC thread hands to the writer (min(code, peak));
- a waveform clip (Model / Recording path) in both modes, and the calibration sine;
- the MAX30102 writer's schedule (hw/max30102_flicker.run) on a fake clock: the code of every write.
Same commit, same machine architecture -> identical hashes is the expectation; libm differences between x86_64 and
aarch64 may change the float paths, so compare like with like.
"""
import hashlib
import json
import math
import os
import random
import sys

os.environ["PPG_DRY_RUN"] = "1"
sys.path.insert(0, os.getcwd())

from calibration import dac_voltage_to_code                       # noqa: E402
from config import MAX30102_PEAK_MAX_MV                            # noqa: E402
from core.signal_engine import SignalEngine                         # noqa: E402
from core.waveform_clip import WaveformClip                         # noqa: E402
from models.ppg_model import COND_COUNT, CONDITION_NAMES            # noqa: E402

TICKS = 3000          # 30 s of model time at 100 Hz


def drain(engine):
    out = []
    while True:
        s = engine._pop_dac_sample()
        if s is None:
            return out
        out.append(s)


def prepare(engine, condition, noise_seed=1234, noise=0.3):
    with engine._model_lock:
        p = engine.ppg_model.params.copy()
        p.condition = condition
        p.noise_level = noise
        p.noise_seed = noise_seed
        engine.ppg_model.set_parameters(p)
        engine.ppg_params = engine.ppg_model.params.copy()
        engine._enforce_max30102_preset()
        engine.ppg_model.set_parameters(engine.ppg_model.params)
        engine.ppg_model.reset()
    engine._prev_ir = engine._curr_ir = engine._prev_red = engine._curr_red = None
    engine._read_idx = engine._write_idx = 0


def run_ticks(engine, ticks=TICKS):
    codes, disp = [], []
    for _ in range(ticks):
        engine._generate_one_tick()
        n = (engine._write_idx - engine._read_idx) % len(engine._buf_ir)
        start = engine._read_idx
        for i in range(n):
            j = (start + i) % len(engine._buf_ir)
            disp.append((round(engine._buf_display_ir[j], 12), round(engine._buf_display_red[j], 12)))
        codes.extend(drain(engine))
        if not engine._running and engine._waveform_clip is not None and engine.state == 0:
            break
    return codes, disp


def sha(obj):
    return hashlib.sha256(json.dumps(obj).encode()).hexdigest()


def classic(max30102):
    res = {}
    peak = dac_voltage_to_code(MAX30102_PEAK_MAX_MV / 1000.0)
    for cond in range(COND_COUNT):
        random.seed(4242 + cond)
        engine = SignalEngine()
        engine.begin()
        if max30102:
            engine.set_max30102_mode(True)
        prepare(engine, cond)
        engine.state = 1
        codes, disp = run_ticks(engine)
        levels = [min(red, peak) for _, red in codes] if max30102 else None
        res[CONDITION_NAMES[cond]] = {"n": len(codes), "codes": sha(codes), "display": sha(disp),
                                      **({"red_levels": sha(levels)} if max30102 else {})}
    return res


def clip_case(max30102):
    rows = []
    for i in range(1200):
        t = i / 40
        x = 0.5 + 0.5 * math.sin(2 * math.pi * 1.3 * t) + 0.1 * math.sin(2 * math.pi * 2.6 * t)
        rows.append((t, 1.2 + 0.08 * x, 1.2 + 0.04 * x))
    clip = WaveformClip(tuple(rows), 40.0, "golden")
    random.seed(7)
    engine = SignalEngine()
    engine.begin()
    if max30102:
        engine.set_max30102_mode(True)
    with engine._model_lock:
        engine._waveform_clip = clip
        engine._clip_tick = 0
        if max30102:
            from core.waveform_clip import pulse_span
            engine._clip_span = (clip, *pulse_span(clip))
    engine._prev_ir = engine._curr_ir = engine._prev_red = engine._curr_red = None
    engine._running, engine.state = True, 1
    codes, disp = run_ticks(engine, 3100)
    return {"n": len(codes), "codes": sha(codes), "display": sha(disp)}


def calibration_case():
    engine = SignalEngine()
    engine.begin()
    with engine._model_lock:
        engine._calibration = (1.25, 900.0, 700.0, 45.0)
        engine._cal_time = 0.0
    engine._prev_ir = engine._curr_ir = engine._prev_red = engine._curr_red = None
    engine.state = 1
    codes, disp = run_ticks(engine)
    return {"n": len(codes), "codes": sha(codes), "display": sha(disp)}


def flicker_schedule():
    from hw import max30102_flicker as fl
    t = [0.0]
    writes = []
    feed = iter([[300]] + [[] for _ in range(99)] + [[5000]] + [[] for _ in range(99)] + [[-3, 800]] + [[]] * 99)

    def clock():
        t[0] += 0.00001
        return t[0]

    def sleep(s):
        t[0] += s

    def read_levels():
        try:
            return next(feed)
        except StopIteration:
            return None

    n = fl.run(lambda code: writes.append(code), read_levels, 1500, 1248, clock=clock, sleep=sleep)
    return {"writes": n, "codes": sha(writes)}


def main():
    out = {"cwd": os.getcwd(), "classic": classic(False), "max30102": classic(True), "clip": clip_case(False),
           "clip_max30102": clip_case(True), "calibration": calibration_case(), "flicker_run": flicker_schedule()}
    text = json.dumps(out, indent=1, sort_keys=True)
    print(text)
    if len(sys.argv) > 1:
        with open(sys.argv[1], "w") as f:
            f.write(text + "\n")


if __name__ == "__main__":
    main()
