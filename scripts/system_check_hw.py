#!/usr/bin/env python3
"""Whole-system check on the real rig: TX (MCP4725 x2) -> LEDs -> two OPT101 -> Grove ADC -> RX estimators.

Usage (on the Pi, from the app directory, with the app STOPPED: this takes the app's instance lock and drives the
DACs and the ADC itself; a second I2C client next to the running app would corrupt both):
    .venv/bin/python scripts/system_check_hw.py OUT.json [--dark 30] [--classic 600] [--max30102 30] [--after 30]

Phases, in order, with the saved config.json as the base (HR, SpO2, RR, DC/AC, noise, condition):
  dark      output off, DACs at 0 V: OPT101 dark level and noise, ADC read health
  classic   Classic output (MAX30102 mode off for this run only; config.json is not written): per 10 s window and per
            OPT101 lane the read rate, gaps, ADC errors / invalid / saturated reads, DC level, pulse swing, the app's
            own RX pulse-rate estimate against the set HR, and the IR/RED ratio R of the app's SpO2 estimator
  max30102  MAX30102 output: the RED writer process runs, RX must pause; its write and I2C error counts
  after     Classic again: RX must resume and read the pulse again
Both DACs are parked at 0 V at the end (engine.shutdown), also after an error.

The JSON holds every window and a "checks" list (name, passed, value, limit). Exit status 0 only when every check
passed. tests/test_system_hardware.py runs this with short phases under PPG_HW_TEST=1.
These are engineering checks of one bench: the OPT101 levels depend on LED placement and ambient light, and the
pulse-rate and R values are the app's estimates of its own output, not physiological measurements.
"""
import argparse
import json
import math
import os
import statistics as st
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

WINDOW_S = 10.0
GAP_S = 0.05                 # a hole longer than this between two reads of one lane
LIMITS = {
    "min_rate_hz": 90.0,             # nominal 100 Hz per lane
    "max_gap_s": 0.25,               # the RR estimator's tolerance (ui/rx_monitor.RR_MAX_GAP_S)
    "max_saturated_fraction": 0.02,  # core.rx_heart_rate.MAX_SATURATED
    "min_swing_mv": 4.8,             # core.rx_heart_rate.MIN_SWING_CODES (6 codes) in mV
    "min_dc_rise_mv": 100.0,         # median OPT101 level, LEDs at the config DC vs dark (2026-11-21 rig: +1700-2400 mV)
    "min_hr_ok_fraction": 0.8,       # windows whose RX rate estimate exists and is within the tolerance
    "hr_tolerance": 0.05,            # of the set HR
}


def _mv(raw):
    from hw.opt101_rx import raw_to_millivolts
    return raw_to_millivolts(raw)


def lane_window(samples, set_hr):
    """Metrics of one lane over one window of RXSample (oldest first)."""
    from core.rx_heart_rate import _resample, band_pass, estimate_rx_rate, GRID_HZ, DETREND_S
    if len(samples) < 3:
        return {"n": len(samples)}
    t = [s.timestamp for s in samples]
    span = t[-1] - t[0]
    gaps = [b - a for a, b in zip(t, t[1:])]
    mv = [_mv(s.raw) for s in samples]
    out = {"n": len(samples), "rate_hz": round((len(samples) - 1) / span, 2) if span > 0 else None,
           "gaps_over_50ms": sum(1 for g in gaps if g > GAP_S), "max_gap_ms": round(max(gaps) * 1000, 1),
           "saturated": sum(1 for s in samples if s.saturated),
           "dc_mv": round(st.mean(mv), 2), "median_mv": round(st.median(mv), 2), "sd_mv": round(st.pstdev(mv), 3),
           "p2p_mv": round(max(mv) - min(mv), 2)}
    if span >= 2 * DETREND_S:
        x = band_pass(_resample(t, [float(s.raw) for s in samples], GRID_HZ), GRID_HZ)
        edge = round(DETREND_S * GRID_HZ / 2)
        x = sorted(x[edge:len(x) - edge])
        if x:
            out["swing_mv"] = round(_mv(x[int(.95 * (len(x) - 1))] - x[int(.05 * (len(x) - 1))]), 2)
    if set_hr is not None:
        rate = estimate_rx_rate(samples)
        out["hr"] = None if rate.bpm is None else round(rate.bpm, 2)
        out["hr_reason"] = rate.reason
    return out


def window_metrics(rx, start, end, set_hr, spo2_coeff):
    from config import ADC_CHANNEL_IR, ADC_CHANNEL_RED
    from core.rx_spo2 import estimate_rx_spo2
    lanes = {}
    data = {}
    for name, ch in (("IR", ADC_CHANNEL_IR), ("RED", ADC_CHANNEL_RED)):
        samples = [s for s in rx.get_samples_since(ch, start) if s.timestamp <= end]
        data[name] = samples
        lanes[name] = lane_window(samples, set_hr)
    rec = {"t0": round(start, 3), "lanes": lanes}
    if set_hr is not None and spo2_coeff is not None:
        r = estimate_rx_spo2(data["IR"], data["RED"], *spo2_coeff)
        rec["spo2"] = {"reason": r.reason, "ratio": None if r.ratio is None else round(r.ratio, 4),
                       "spo2": None if r.spo2 is None else round(r.spo2, 2)}
    return rec


def run_phase(rx, seconds, set_hr, spo2_coeff, label):
    """Collect windows of `seconds` (10 s each) from now on; returns the window records."""
    windows = []
    start = time.monotonic()
    n = max(1, int(round(seconds / WINDOW_S)))
    for i in range(n):
        w0 = start + i * WINDOW_S
        w1 = w0 + WINDOW_S
        time.sleep(max(0.0, w1 - time.monotonic()) + 0.05)
        rec = window_metrics(rx, w0, w1, set_hr, spo2_coeff)
        rec["phase"] = label
        windows.append(rec)
        ir, red = rec["lanes"]["IR"], rec["lanes"]["RED"]
        print(f"[{label} {i + 1}/{n}] IR {ir.get('rate_hz')} Hz dc {ir.get('dc_mv')} swing {ir.get('swing_mv')} "
              f"hr {ir.get('hr')} | RED {red.get('rate_hz')} Hz dc {red.get('dc_mv')} swing {red.get('swing_mv')} "
              f"hr {red.get('hr')}", flush=True)
    return windows


def counters(rx):
    from config import ADC_CHANNEL_IR, ADC_CHANNEL_RED
    return {name: {"errors": rx.error_count(ch), "invalid": rx.invalid_count(ch),
                   "saturated": rx.saturation_count(ch), "status": rx.channel_status(ch)}
            for name, ch in (("IR", ADC_CHANNEL_IR), ("RED", ADC_CHANNEL_RED))}


def summarise(result):
    """Per-lane summary of the classic windows and the pass/fail checks."""
    set_hr = result["set"]["heart_rate"]
    tol = LIMITS["hr_tolerance"] * set_hr
    summary, checks = {}, []

    def check(name, passed, value, limit):
        checks.append({"name": name, "passed": bool(passed), "value": value, "limit": limit})

    for phase in ("dark", "classic", "after"):
        wins = [w for w in result["windows"] if w["phase"] == phase]
        if not wins:
            continue
        for lane in ("IR", "RED"):
            ws = [w["lanes"][lane] for w in wins if w["lanes"][lane].get("n", 0) >= 3]
            if not ws:
                summary[f"{phase}_{lane}"] = {"windows": 0}
                continue
            s = {"windows": len(ws), "rate_hz_min": min(w["rate_hz"] for w in ws),
                 "rate_hz_mean": round(st.mean(w["rate_hz"] for w in ws), 2),
                 "gaps_over_50ms": sum(w["gaps_over_50ms"] for w in ws), "max_gap_ms": max(w["max_gap_ms"] for w in ws),
                 "saturated": sum(w["saturated"] for w in ws),
                 "dc_mv_mean": round(st.mean(w["dc_mv"] for w in ws), 2),
                 "median_mv": round(st.median(w["median_mv"] for w in ws), 2),
                 "dc_mv_range": round(max(w["dc_mv"] for w in ws) - min(w["dc_mv"] for w in ws), 2),
                 "sd_mv_mean": round(st.mean(w["sd_mv"] for w in ws), 3)}
            swings = [w["swing_mv"] for w in ws if "swing_mv" in w]
            if swings:
                s["swing_mv_mean"] = round(st.mean(swings), 2)
                s["swing_cv"] = round(st.pstdev(swings) / st.mean(swings), 4) if st.mean(swings) else None
            if len(ws) >= 3:
                tt = [i * WINDOW_S / 60 for i in range(len(ws))]
                mt, md = st.mean(tt), st.mean(w["dc_mv"] for w in ws)
                den = sum((a - mt) ** 2 for a in tt)
                s["dc_slope_mv_per_min"] = round(sum((a - mt) * (w["dc_mv"] - md) for a, w in zip(tt, ws)) / den, 3)
            if phase != "dark":
                hrs = [w.get("hr") for w in ws]
                ok = [h for h in hrs if h is not None and abs(h - set_hr) <= tol]
                s["hr_ok_fraction"] = round(len(ok) / len(hrs), 3)
                valid = [h for h in hrs if h is not None]
                s["hr_mean"] = round(st.mean(valid), 2) if valid else None
                s["hr_mae"] = round(st.mean(abs(h - set_hr) for h in valid), 2) if valid else None
                s["hr_reasons"] = {r: sum(1 for w in ws if w.get("hr_reason") == r) for r in {w.get("hr_reason") for w in ws}}
            summary[f"{phase}_{lane}"] = s
        ratios = [w["spo2"]["ratio"] for w in wins if w.get("spo2") and w["spo2"]["ratio"] is not None]
        if ratios:
            summary[f"{phase}_R"] = {"windows": len(ratios), "mean": round(st.mean(ratios), 4),
                                     "cv": round(st.pstdev(ratios) / st.mean(ratios), 4) if st.mean(ratios) else None}

    for lane in ("IR", "RED"):
        c = result["rx_counters_end"][lane]
        check(f"{lane}: no ADC read errors", c["errors"] == 0, c["errors"], 0)
        check(f"{lane}: no invalid ADC values", c["invalid"] == 0, c["invalid"], 0)
        for phase in ("classic", "after"):
            s = summary.get(f"{phase}_{lane}")
            if not s or not s.get("windows"):
                check(f"{lane}/{phase}: samples received", False, 0, ">0")
                continue
            check(f"{lane}/{phase}: read rate", s["rate_hz_min"] >= LIMITS["min_rate_hz"], s["rate_hz_min"],
                  LIMITS["min_rate_hz"])
            check(f"{lane}/{phase}: longest gap", s["max_gap_ms"] <= LIMITS["max_gap_s"] * 1000, s["max_gap_ms"],
                  LIMITS["max_gap_s"] * 1000)
            n = sum(w["lanes"][lane].get("n", 0) for w in result["windows"] if w["phase"] == phase)
            frac = s["saturated"] / n if n else 1.0
            check(f"{lane}/{phase}: saturated reads", frac <= LIMITS["max_saturated_fraction"], round(frac, 4),
                  LIMITS["max_saturated_fraction"])
            # Swing alone does not prove a pulse (50 Hz pickup aliased by the 100 Hz reads also swings); the LED
            # response and the rate estimate below do.
            check(f"{lane}/{phase}: swing above the rate estimator's floor",
                  s.get("swing_mv_mean", 0) >= LIMITS["min_swing_mv"], s.get("swing_mv_mean"), LIMITS["min_swing_mv"])
            dark = summary.get(f"dark_{lane}")
            if dark and dark.get("windows"):
                rise = round(s["median_mv"] - dark["median_mv"], 2)
                check(f"{lane}/{phase}: OPT101 level rises with the LED on (median vs dark)",
                      rise >= LIMITS["min_dc_rise_mv"], rise, LIMITS["min_dc_rise_mv"])
            if phase == "classic":
                check(f"{lane}/classic: RX rate within {LIMITS['hr_tolerance']:.0%} of the set HR",
                      s["hr_ok_fraction"] >= LIMITS["min_hr_ok_fraction"], s["hr_ok_fraction"],
                      LIMITS["min_hr_ok_fraction"])
    tx = result["tx"]
    check("TX: no DAC write errors", tx["dac_errors_ir"] == 0 and tx["dac_errors_red"] == 0,
          [tx["dac_errors_ir"], tx["dac_errors_red"]], 0)
    check("TX: no samples dropped from the ring (classic)", tx["classic_stats"]["dropped_samples"] == 0,
          tx["classic_stats"]["dropped_samples"], 0)
    m = result.get("max30102")
    if m:
        check("MAX30102: RX paused while the writer ran", m["rx_paused"], m["rx_paused"], True)
        check("MAX30102: writer wrote", m["writes"] > 0, m["writes"], ">0")
        check("MAX30102: RX resumed after", m["rx_resumed"], m["rx_resumed"], True)
    return summary, checks


def run(out_path, dark_s, classic_s, max30102_s, after_s):
    import instance_lock
    instance_lock.acquire()
    from config import DRY_RUN
    if DRY_RUN:
        raise SystemExit("system_check_hw refuses a dry run: it is the hardware check")
    from config_store import apply_config_to_params, load_config
    from core.rx_spo2_cal import coefficients_for
    from core.signal_engine import SignalEngine
    from hw.opt101_rx import OPT101Receiver

    engine = SignalEngine.get_instance()
    rx = OPT101Receiver.get_instance()
    result = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "limits": LIMITS, "window_s": WINDOW_S, "windows": [],
              "phases_s": {"dark": dark_s, "classic": classic_s, "max30102": max30102_s, "after": after_s}}
    try:
        engine.begin()
        if not engine.dac_manager.is_ready:
            raise SystemExit("MCP4725 DACs not ready")
        params = engine.get_ppg_params()
        apply_config_to_params(load_config(), params)
        engine.load_parameters(params)
        engine.set_max30102_mode(False)          # this run only; config.json is not written
        p = engine.get_ppg_params()
        result["set"] = {k: getattr(p, k) for k in ("heart_rate", "spo2", "resp_rate", "noise_level", "condition",
                                                     "dc_ir_mv", "dc_red_mv", "ac_ir_mv", "ac_red_mv")}
        a, b, cal_state = coefficients_for(p, False)
        result["spo2_coefficients"] = {"a": a, "b": b, "state": cal_state}
        if not rx.begin():
            raise SystemExit("Grove ADC (OPT101 RX) not ready")
        rx.start()
        time.sleep(1.0)
        if dark_s > 0:
            result["windows"] += run_phase(rx, dark_s, None, None, "dark")
        engine.start_simulation(p.condition)
        time.sleep(2.0)                          # first samples through the ring; the estimator wants 5 s anyway
        engine.reset_stats()
        result["windows"] += run_phase(rx, classic_s, p.heart_rate, (a, b), "classic")
        result["tx"] = {"classic_stats": engine.get_stats()}
        engine.stop_simulation()
        if max30102_s > 0:
            engine.set_max30102_mode(True)
            engine.start_simulation(p.condition)
            time.sleep(min(2.0, max30102_s))
            paused = not rx.is_running
            time.sleep(max(0.0, max30102_s - 2.0))
            engine.stop_simulation()
            engine.set_max30102_mode(False)
            time.sleep(0.5)
            result["max30102"] = {"rx_paused": paused, "rx_resumed": rx.is_running,
                                  "writes": engine.get_stats()["max30102_writes"]}
        if after_s > 0:
            engine.start_simulation(p.condition)
            time.sleep(2.0)
            result["windows"] += run_phase(rx, after_s, p.heart_rate, (a, b), "after")
            engine.stop_simulation()
        result["tx"]["dac_errors_ir"] = engine.dac_manager.error_count_ir
        result["tx"]["dac_errors_red"] = engine.dac_manager.error_count_red
        result["rx_counters_end"] = counters(rx)
    finally:
        rx.stop()
        engine.shutdown()                       # both DACs to 0 V, LEDs off
    result["summary"], result["checks"] = summarise(result)
    result["passed"] = all(c["passed"] for c in result["checks"])
    Path(out_path).write_text(json.dumps(result, indent=1) + "\n")
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--dark", type=float, default=30.0)
    ap.add_argument("--classic", type=float, default=600.0)
    ap.add_argument("--max30102", type=float, default=30.0)
    ap.add_argument("--after", type=float, default=30.0)
    args = ap.parse_args()
    result = run(args.out, args.dark, args.classic, args.max30102, args.after)
    for c in result["checks"]:
        print(f"{'PASS' if c['passed'] else 'FAIL'}  {c['name']}: {c['value']} (limit {c['limit']})")
    print(json.dumps(result["summary"], indent=1))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
