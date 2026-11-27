"""Commanded against received waveform for the four sources played through the LEDs (evidence/optical_loop).

Each run: 30 s strip, DAC written at 200 Hz, both OPT101 lanes read at 100 Hz (optloop_direct.py on the Pi 4).
Per lane: the delay that maximises the correlation, Pearson r and the straight-line fit received = offset + gain x
commanded on the raw millivolt samples, the residual as a share of the received peak-to-peak span, and the beat rate
of the commanded and of the received window by the application's measure (core.apft_range.window_rate at 40 Hz).

    python3 docs/paper_rbe/analysis/optical_loop.py
"""
import gzip
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from core.apft_range import window_rate           # noqa: E402

HERE = Path(__file__).resolve().parents[1]
LAGS_S = np.arange(-.05, .2001, .005)


def rate(t, v):
    grid = np.arange(1200)/40
    x = np.interp(grid, t, v)
    check = window_rate(((x-x.min())/max(np.ptp(x), 1e-9)).tolist())
    return None if check.bpm is None else round(check.bpm, 2), check.beats


def lane(t, rx, tx_t, tx):
    best = max(LAGS_S, key=lambda lag: np.corrcoef(np.interp(t-lag, tx_t, tx), rx)[0, 1])
    cmd = np.interp(t-best, tx_t, tx)
    keep = t-best >= 0
    gain, offset = np.polyfit(cmd[keep], rx[keep], 1)
    resid = rx[keep]-(offset+gain*cmd[keep])
    span = np.percentile(rx[keep], 99)-np.percentile(rx[keep], 1)
    tx_rate, tx_beats = rate(tx_t, tx)
    rx_rate, rx_beats = rate(t, rx)
    return dict(delay_ms=round(1000*float(best), 1), r=float(np.corrcoef(cmd[keep], rx[keep])[0, 1]),
                gain=float(gain), offset_mv=float(offset), residual_rms_mv=float(resid.std()),
                residual_share_of_span=float(resid.std()/span), rx_span_mv=float(span),
                rx_mean_mv=float(rx.mean()), tx_span_mv=float(np.ptp(tx)), tx_rate_bpm=tx_rate, rx_rate_bpm=rx_rate,
                tx_beats=tx_beats, rx_beats=rx_beats,
                spikes=int((np.abs(resid) > max(12, 6*np.median(np.abs(resid))/0.6745)).sum()))


def main():
    data = json.load(gzip.open(HERE/"evidence/optical_loop/optloop.json.gz"))
    out = dict(dc_mv=data["dc_mv"], ac_mv=data["ac_mv"], dac_hz=data["dac_hz"], rx_hz=data["rx_hz"], runs={})
    for key in ("dark", "steady"):
        rows = np.array(data[key]["rows"])[len(data[key]["rows"])//2:]
        out[key] = dict(ir_mv=float(np.median(rows[:, 1])), red_mv=float(np.median(rows[:, 2])),
                        ir_mad=float(np.median(np.abs(rows[:, 1]-np.median(rows[:, 1])))),
                        red_mad=float(np.median(np.abs(rows[:, 2]-np.median(rows[:, 2])))))
    for name, run in data["runs"].items():
        rows, tx = np.array(run["rows"], float), np.array(run["tx"], float)
        tx_t = np.arange(len(tx))/run["fs"]
        gaps = np.diff(rows[:, 0])
        out["runs"][name] = dict(samples=len(rows), late_ticks=run["late_ticks"], i2c_errors=run["i2c_errors"],
                                 wall_s=run["wall_s"], largest_rx_gap_ms=round(1000*float(gaps.max()), 2),
                                 readback=run["readback"],
                                 measured_before_playback=(run.get("provenance") or {}).get("hr_measured_bpm"),
                                 ir=lane(rows[:, 0], rows[:, 1], tx_t, tx[:, 0]),
                                 red=lane(rows[:, 0], rows[:, 2], tx_t, tx[:, 1]))
        r = out["runs"][name]
        print(name, "IR r %.4f gain %.2f delay %s resid %.1f%% HR %s->%s | RED r %.4f gain %.2f resid %.1f%% HR %s->%s"
              % (r["ir"]["r"], r["ir"]["gain"], r["ir"]["delay_ms"], 100*r["ir"]["residual_share_of_span"],
                 r["ir"]["tx_rate_bpm"], r["ir"]["rx_rate_bpm"], r["red"]["r"], r["red"]["gain"],
                 100*r["red"]["residual_share_of_span"], r["red"]["tx_rate_bpm"], r["red"]["rx_rate_bpm"]))
    (HERE/"data/optical_loop.json").write_text(json.dumps(out, indent=1))
    print(out["dark"], out["steady"])


if __name__ == "__main__":
    main()
