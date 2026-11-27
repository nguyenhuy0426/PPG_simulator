"""APFT-GAN v3 windows from the shipped checkpoint on a laptop CPU (core.apft_fast: same weights and samples as the
released sampler), for the analyses that need waveforms (the evaluation kernel kept features only).

Two sets, each with one requested rate per window drawn from the autocorrelation rates of the real windows it is
compared with (clipped to the model's 40-180 bpm): `mimic` from the 180 held-out MIMIC-III records, `bidmc` from the
14 BIDMC subjects outside the comparators' training split.

    python3 docs/paper_rbe/analysis/apft_local_windows.py OUT.npz [--pack windows.npz]
"""
import argparse
import sys
import time
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from core import apft_fast                                            # noqa: E402
from ml.kaggle_physigpt.mimic_wdb import rate_features                # noqa: E402

HERE = Path(__file__).resolve().parents[1]
SEED, BATCH = 20261115, 64


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--pack", default="/home/huynn/final_project/PPG_simulator_raspi/ml/runs/physio3-data-v1/"
                                          "physio3_data/windows.npz")
    parser.add_argument("--mimic", type=int, default=1024)
    parser.add_argument("--bidmc", type=int, default=512)
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    torch.set_num_threads(args.threads)
    model = apft_fast.fast(apft_fast.load(ROOT/"assets/apft/generator.pt", mmap=False))
    rng = np.random.default_rng(SEED)
    held = np.load(HERE/"evidence/eval_apft/target_inputs.npz")["held/rate_bpm"]
    pack = np.load(args.pack, allow_pickle=True)
    unseen = (pack["domain"] == "bidmc") & np.isin(pack["split"], ("validation", "test"))
    asked = dict(mimic=np.clip(rng.choice(held, args.mimic), 40, 180),
                 bidmc=np.clip(rng.choice(rate_features(pack["signal"][unseen])[1], args.bidmc), 40, 180))
    out, t0 = {}, time.monotonic()
    for k, (name, rates) in enumerate(asked.items()):
        parts = []
        for i in range(0, len(rates), BATCH):
            hr = torch.tensor(rates[i:i+BATCH], dtype=torch.float32)
            with torch.inference_mode():
                parts.append(model.generate(len(hr), steps=16, seed=SEED+1000*k+i, hr=hr).float().numpy())
            print(name, i+len(hr), round(time.monotonic()-t0, 1), "s", flush=True)
        out[name], out[name+"_asked"] = np.concatenate(parts), rates.astype(np.float32)
        np.savez_compressed(args.out, **out)


if __name__ == "__main__":
    main()
