"""Three-Gaussian model and LSM-GAN on the protocol that scored APFT-GAN v3: 22 features against 180 held-out
MIMIC-III records.

The real sides (held-out records, records of the reference group) and the APFT-GAN windows are the per-window features
the evaluation kernel kept (evidence/eval_apft/target_inputs.npz; no waveforms were kept). This script makes 2,000
windows of each comparator with the application's own runtime, puts them in the scorer's view (40 Hz, 30 s, 0.5-8 Hz,
per-window min-max), extracts the same features with the scorer's code and scores them against the same held-out
windows:
- three-Gaussian: models.waveform.PulseShaper with the three fitted profiles of assets/gaussian/profiles.json (one per
  window, uniformly), a constant rate per window drawn from the held-out windows' own rates (the most favourable
  choice for the rate feature) and a random start phase; rendered for 40 s at 100 Hz, resampled, band-passed, centre
  30 s kept;
- LSM-GAN: assets/neural/lsm_generator.ts, 30 s at 40 Hz from unit Gaussian noise, as generated (its training view is
  0.9-5 Hz, inside the scorer's band), min-max.
The feature-only classifier is re-fitted here for every source on a balanced split (fit: half of the generated
windows against as many reference-group real windows; test: the other half against as many held-out real windows;
12 seeds), since the kernel's own split needs training-record windows that are not kept. Engineering evaluation of normalised
waveform shape; not clinical validation.

    python3 docs/paper_rbe/analysis/compare_sources.py          (from the repository root, ~3 min on a laptop)
"""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly, sosfiltfilt
import torch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from ml.kaggle_physigpt import compare_target as ct                      # noqa: E402
from ml.kaggle_physigpt import judge_physigpt as jp                      # noqa: E402
from ml.kaggle_physigpt.mimic_wdb import SOS                             # noqa: E402
from models.waveform import PulseMorphology, PulseShaper, WAVE_PPG       # noqa: E402

HERE = Path(__file__).resolve().parents[1]
N, SEED, FS, LENGTH = 2000, 20261115, 40, 1200
PROFILES = ("Balanced", "No notch", "With notch")
RENDER_FS, RENDER_S, TABLE = 100, 40, 8192


def minmax(x):
    lo = x.min(1, keepdims=True)
    return ((x-lo)/np.maximum(x.max(1, keepdims=True)-lo, 1e-12)).astype(np.float32)


def gaussian_windows(rates, rng):
    profiles = json.loads((ROOT/"assets/gaussian/profiles.json").read_text())["profiles"]
    phase = np.arange(TABLE)/TABLE
    tables = [np.array([PulseShaper(PulseMorphology(**profiles[p]["morphology"])).sample(WAVE_PPG, float(q))
                        for q in phase]) for p in PROFILES]
    which = rng.integers(len(PROFILES), size=len(rates))
    t = np.arange(RENDER_FS*RENDER_S)/RENDER_FS
    out = np.empty((len(rates), LENGTH), np.float32)
    for i, (rate, start) in enumerate(zip(rates, rng.random(len(rates)))):
        x = np.interp((t*rate/60+start) % 1, phase, tables[which[i]], period=1)
        y = sosfiltfilt(SOS, resample_poly(x-x.mean(), 2, 5, padtype="line"))
        mid = (len(y)-LENGTH)//2
        out[i] = y[mid:mid+LENGTH]
    return minmax(out), which


def lsm_windows(n, seed, batch=250):
    model = torch.jit.load(str(ROOT/"assets/neural/lsm_generator.ts"), map_location="cpu").eval()
    rng = torch.Generator(device="cpu").manual_seed(seed)
    with torch.inference_mode():
        parts = [model(torch.randn(min(batch, n-i), LENGTH, generator=rng))[:, 0].numpy() for i in range(0, n, batch)]
    x = np.concatenate(parts)
    if x.shape != (n, LENGTH) or not np.isfinite(x).all():
        raise ValueError("unexpected LSM-GAN output")
    return minmax(x)


def tree_resplit(held, other, generated, keys, seeds=12):
    """Feature-only classifier, balanced: per seed the generated windows are halved at random; the classifier is
    fitted on one half against as many reference-group real windows and tested on the other half against as many
    held-out real windows (random subsets), so 0.5 is chance for the accuracy."""
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.metrics import roc_auc_score
    h, o, g = (np.stack([side[k] for k in keys], 1) for side in (held, other, generated))
    fill = np.nanmedian(o, 0)
    h, o, g = (np.where(np.isfinite(a), a, fill) for a in (h, o, g))
    acc, auc = [], []
    for seed in range(seeds):
        rng = np.random.default_rng(seed)
        order, half = rng.permutation(len(g)), len(g)//2
        n_fit, n_test = min(half, len(o)), min(len(g)-half, len(h))
        fit_real, test_real = o[rng.permutation(len(o))[:n_fit]], h[rng.permutation(len(h))[:n_test]]
        fit_fake, test_fake = g[order[:n_fit]], g[order[half:half+n_test]]
        x = np.vstack([fit_real, fit_fake])
        y = np.r_[np.zeros(n_fit), np.ones(n_fit)]
        mu, sd = x.mean(0), x.std(0)+1e-9
        model = HistGradientBoostingClassifier(max_iter=200, random_state=seed).fit((x-mu)/sd, y)
        xt = np.vstack([test_real, test_fake])
        yt = np.r_[np.zeros(n_test), np.ones(n_test)]
        score = model.predict_proba((xt-mu)/sd)[:, 1]
        acc.append(float(((score > .5) == yt).mean()))
        auc.append(float(roc_auc_score(yt, score)))
    return dict(accuracy_mean=float(np.mean(acc)), accuracy_sd=float(np.std(acc)), auc_mean=float(np.mean(auc)),
                auc_sd=float(np.std(auc)), seeds=seeds, fit_per_class=int(n_fit), test_per_class=int(n_test))


def main():
    torch.set_num_threads(4)
    inputs = dict(np.load(HERE/"evidence/eval_apft/target_inputs.npz"))
    held, other, apft = (ct.load_side(inputs, s) for s in ("held", "other", "generated"))
    scored = [k for k in held if k not in jp.BEAT_DIAGNOSTIC]
    rng = np.random.default_rng(SEED)
    rates = np.clip(rng.choice(held["rate_bpm"], N), 40, 180)
    gauss, which = gaussian_windows(rates, rng)
    lsm = lsm_windows(N, SEED)
    np.savez_compressed(HERE/"data/compare_examples.npz", gaussian=gauss[:8], lsm=lsm[:8], gaussian_rate=rates[:8],
                        gaussian_profile=which[:8])
    sides = {"APFT-GAN v3": apft, "Three-Gaussian": jp.all_features(gauss), "LSM-GAN": jp.all_features(lsm)}
    np.savez_compressed(HERE/"data/compare_features.npz",
                        **{f"{name}/{k}": v for name, side in sides.items() for k, v in side.items()},
                        **{f"held/{k}": v for k, v in held.items()}, **{f"other/{k}": v for k, v in other.items()})
    reference = {k: jp.finite_similarity(held[k], other[k]) for k in scored}
    floor = {k: min(jp.TARGET_FLOOR, reference[k]) for k in scored}
    out = dict(windows=N, seed=SEED, held_records=int(len(np.unique(inputs["held_person"]))),
               other_records=int(len(np.unique(inputs["other_person"]))), features=scored,
               sources={"Real, other records": dict(similarity=reference, mean=float(np.mean(list(reference.values()))),
                                                    below_floor=[], lowest=min(scored, key=reference.get))})
    for name, side in sides.items():
        sim = {k: jp.finite_similarity(held[k], side[k]) for k in scored}
        out["sources"][name] = dict(similarity=sim, mean=float(np.mean(list(sim.values()))),
                                    below_floor=sorted(k for k in scored if sim[k] < floor[k]),
                                    lowest=min(scored, key=sim.get),
                                    windows_with_beats=float(np.isfinite(side["rise_time_s"]).mean()),
                                    median={k: float(np.nanmedian(side[k])) for k in scored},
                                    tree_resplit=tree_resplit(held, other, side, scored))
    out["sources"]["Real, other records"]["median"] = {k: float(np.nanmedian(other[k])) for k in scored}
    out["held_median"] = {k: float(np.nanmedian(held[k])) for k in scored}
    runs = {name: dict(inputs={**{k: v for k, v in inputs.items() if not k.startswith("generated/")},
                               **{f"generated/{k}": v for k, v in side.items()}}) for name, side in sides.items()}
    out["bootstrap"] = ct.compare(runs)["sets"]["full"]
    out["apft_kernel_summary"] = json.loads((HERE/"evidence/eval_apft/summary.json").read_text())
    (HERE/"data/compare_sources.json").write_text(json.dumps(out, indent=1))
    for name, s in out["sources"].items():
        tree = s.get("tree_resplit", {})
        print(f"{name}: mean {100*s['mean']:.2f} below floor {len(s['below_floor'])} lowest {s['lowest']} "
              f"{100*s['similarity'][s['lowest']]:.1f} tree {tree.get('accuracy_mean', float('nan')):.3f}")


if __name__ == "__main__":
    main()
