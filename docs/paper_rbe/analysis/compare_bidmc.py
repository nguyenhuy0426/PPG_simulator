"""Cross-check on the comparators' own database: the three sources against BIDMC subjects outside the training split.

The three-Gaussian profiles and LSM-GAN were fitted on the 32 training subjects of the BIDMC pack; APFT-GAN v3 was
trained on MIMIC-III. Held-out side: the 14 validation and test subjects (222 windows of 30 s); real reference: the
32 training subjects (619 windows). Two views of every window, real or generated: `wide`, the scorer's 0.5-8 Hz
view, and `narrow`, the same window band-passed again to 0.9-5 Hz (LSM-GAN's training view) and min-max normalised.
Requested rates of the three-Gaussian model and of APFT-GAN are drawn from the held-out windows' rates. Also checks
the laptop APFT windows against the kernel's on the MIMIC-III protocol (same model, different seeds).

    python3 docs/paper_rbe/analysis/compare_bidmc.py APFT_LOCAL.npz [--pack windows.npz]
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfiltfilt

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ml.kaggle_physigpt import compare_target as ct                      # noqa: E402
from ml.kaggle_physigpt import judge_physigpt as jp                      # noqa: E402
from ml.kaggle_physigpt.mimic_wdb import rate_features                   # noqa: E402
import compare_sources as cs                                              # noqa: E402

HERE = Path(__file__).resolve().parents[1]
NARROW = butter(4, [.9, 5.], "bandpass", fs=cs.FS, output="sos")
N, SEED = 512, 20261116


def narrow(x):
    return cs.minmax(sosfiltfilt(NARROW, x-x.mean(1, keepdims=True), axis=1))


def score(held, other, sides, held_person, other_person):
    scored = [k for k in held if k not in jp.BEAT_DIAGNOSTIC]
    reference = {k: jp.finite_similarity(held[k], other[k]) for k in scored}
    floor = {k: min(jp.TARGET_FLOOR, reference[k]) for k in scored}
    out = {"Real, other subjects": dict(mean=float(np.mean(list(reference.values()))), similarity=reference,
                                        below_floor=[])}
    for name, side in sides.items():
        sim = {k: jp.finite_similarity(held[k], side[k]) for k in scored}
        out[name] = dict(mean=float(np.mean(list(sim.values()))), similarity=sim,
                         below_floor=sorted(k for k in scored if sim[k] < floor[k]),
                         tree_resplit=cs.tree_resplit(held, other, side, scored))
    base = {**{f"held/{k}": v for k, v in held.items()}, **{f"other/{k}": v for k, v in other.items()},
            "held_person": held_person, "other_person": other_person}
    runs = {name: dict(inputs={**base, **{f"generated/{k}": v for k, v in side.items()}})
            for name, side in sides.items()}
    return dict(sources=out, bootstrap=ct.compare(runs)["sets"]["full"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("apft")
    parser.add_argument("--pack", default="/home/huynn/final_project/PPG_simulator_raspi/ml/runs/physio3-data-v1/"
                                          "physio3_data/windows.npz")
    args = parser.parse_args()
    pack, apft = np.load(args.pack, allow_pickle=True), np.load(args.apft)
    bidmc = pack["domain"] == "bidmc"
    unseen, train = bidmc & np.isin(pack["split"], ("validation", "test")), bidmc & (pack["split"] == "train")
    person = np.unique(pack["subject"], return_inverse=True)[1].astype(np.int32)
    real_held, real_other = pack["signal"][unseen], pack["signal"][train]
    rng = np.random.default_rng(SEED)
    gauss, _ = cs.gaussian_windows(np.clip(rng.choice(rate_features(real_held)[1], N), 40, 180), rng)
    waves = {"APFT-GAN v3": apft["bidmc"][:N], "Three-Gaussian": gauss, "LSM-GAN": cs.lsm_windows(N, SEED)}
    out = dict(held_subjects=int(len(np.unique(person[unseen]))), held_windows=int(unseen.sum()),
               other_subjects=int(len(np.unique(person[train]))), other_windows=int(train.sum()),
               generated_windows=N, views={})
    for view, f in (("wide", lambda x: x), ("narrow", narrow)):
        out["views"][view] = score(jp.all_features(f(real_held)), jp.all_features(f(real_other)),
                                   {k: jp.all_features(f(v)) for k, v in waves.items()}, person[unseen], person[train])
        for name, s in out["views"][view]["sources"].items():
            print(view, name, f"mean {100*s['mean']:.2f} below floor {len(s['below_floor'])}",
                  f"tree {s.get('tree_resplit', {}).get('accuracy_mean', float('nan')):.3f}", flush=True)
    # the laptop's APFT windows on the MIMIC-III protocol, next to the kernel's
    inputs = dict(np.load(HERE/"evidence/eval_apft/target_inputs.npz"))
    held, kernel = ct.load_side(inputs, "held"), ct.load_side(inputs, "generated")
    local = jp.all_features(apft["mimic"])
    scored = [k for k in held if k not in jp.BEAT_DIAGNOSTIC]
    mean = lambda side: float(np.mean([jp.finite_similarity(held[k], side[k]) for k in scored]))
    out["apft_laptop_vs_kernel"] = dict(windows=int(len(apft["mimic"])), laptop_mean=mean(local),
                                        kernel_mean=mean(kernel),
                                        laptop_vs_kernel=float(np.mean([jp.finite_similarity(kernel[k], local[k])
                                                                        for k in scored])))
    print(out["apft_laptop_vs_kernel"])
    np.savez_compressed(HERE/"data/apft_examples.npz", mimic=apft["mimic"][:16], asked=apft["mimic_asked"][:16],
                        real_bidmc=real_held[:4])
    (HERE/"data/compare_bidmc.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
