"""Measured beat rate of each source against the requested heart rate (laptop CPU, shipped weights).

Rate: the application's own measure for the APFT range selection (core.apft_range.window_rate: beats found by the
pulse-tone detector, 60 x (beats - 1) / (last - first beat time)), on the 30 s window in the scorer's view.
- APFT-GAN v3: 32 windows per requested rate, 50-150 bpm in steps of 10 plus 75;
- three-Gaussian (profile "With notch"): the same requests, one window each per start phase (8 phases);
- LSM-GAN has no rate input: the rates of 256 strips are reported.

    python3 docs/paper_rbe/analysis/rate_following.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from core import apft_fast                                # noqa: E402
from core.apft_range import MAX_ODD, window_rate           # noqa: E402
import compare_sources as cs                               # noqa: E402

HERE = Path(__file__).resolve().parents[1]
REQUESTS, PER_RATE, SEED = (50, 60, 70, 75, 80, 90, 100, 110, 120, 130, 140, 150), 32, 20261117


def rates(windows):
    checks = [window_rate(w.tolist()) for w in windows]
    return [None if c.bpm is None else round(c.bpm, 2) for c in checks], [round(c.odd, 3) for c in checks]


def summary(asked, measured):
    m = np.array([np.nan if v is None else v for v in measured], float)
    ok = np.isfinite(m)
    return dict(n=int(len(m)), measured_n=int(ok.sum()), median=float(np.nanmedian(m)),
                iqr=[float(np.nanpercentile(m, 25)), float(np.nanpercentile(m, 75))],
                mae=float(np.nanmean(np.abs(m-asked))), within_5_bpm=float((np.abs(m-asked)[ok] <= 5).mean()),
                within_10_pct=float((np.abs(m-asked)[ok] <= .1*asked).mean()))


def main():
    torch.set_num_threads(4)
    model = apft_fast.fast(apft_fast.load(ROOT/"assets/apft/generator.pt", mmap=False))
    out = dict(requests=list(REQUESTS), per_rate=PER_RATE, apft={}, gaussian={}, max_odd=MAX_ODD)
    rng = np.random.default_rng(SEED)
    for k, hr in enumerate(REQUESTS):
        with torch.inference_mode():
            w = model.generate(PER_RATE, steps=16, seed=SEED+k, hr=torch.full((PER_RATE,), float(hr))).float().numpy()
        measured, odd = rates(w)
        out["apft"][str(hr)] = dict(measured=measured, odd=odd, **summary(hr, measured))
        g, _ = cs.gaussian_windows(np.full(8, float(hr)), rng)
        measured, odd = rates(g)
        out["gaussian"][str(hr)] = dict(measured=measured, odd=odd, **summary(hr, measured))
        print(hr, "APFT median", round(out["apft"][str(hr)]["median"], 1), "within 10 %",
              round(out["apft"][str(hr)]["within_10_pct"], 2), "| Gaussian MAE",
              round(out["gaussian"][str(hr)]["mae"], 2), flush=True)
    measured, odd = rates(cs.lsm_windows(256, SEED))
    m = np.array([np.nan if v is None else v for v in measured], float)
    out["lsm"] = dict(measured=measured, odd=odd, measured_n=int(np.isfinite(m).sum()), median=float(np.nanmedian(m)),
                      p5_p95=[float(np.nanpercentile(m, 5)), float(np.nanpercentile(m, 95))],
                      regular_share=float((np.array(odd) <= MAX_ODD).mean()))
    print("LSM-GAN", {k: v for k, v in out["lsm"].items() if k not in ("measured", "odd")})
    (HERE/"data/rate_following.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
