"""Top spectral peaks of an rx_capture JSON (fast dark bursts and the 100 Hz dark/classic lanes)."""
import gzip, json, sys
import numpy as np
MV = 3280 / 4095
path = sys.argv[1]
d = json.load(gzip.open(path) if path.endswith(".gz") else open(path))
def peaks(t, x, n=4, fmin=0.03):
    t, x = np.asarray(t, float), np.asarray(x, float) * MV
    fs = (len(t) - 1) / (t[-1] - t[0])
    tu = np.linspace(t[0], t[-1], len(t)); xu = np.interp(tu, t, x)
    y = xu - xu.mean(); w = np.hanning(len(y))
    spec = np.abs(np.fft.rfft(y * w)) * 2 / w.sum(); f = np.fft.rfftfreq(len(y), 1 / fs)
    m = f >= fmin; f, spec = f[m], spec[m]
    idx = np.argsort(spec)[::-1]; out = []
    for i in idx:
        if all(abs(f[i] - g) > 0.15 for g, _ in out): out.append((round(f[i], 2), round(spec[i], 1)))
        if len(out) == n: break
    return round(fs, 1), round(x.mean(), 1), round(x.std(), 1), round(x.min(), 1), round(x.max(), 1), out
for key in ("fast_dark_A4", "fast_dark_A0"):
    rows = d[key]; print(key, "fs/mean/sd/min/max/peaks:", peaks([r[0] for r in rows], [r[1] for r in rows]))
for phase in ("dark", "classic"):
    for ch, rows in d[phase].items():
        if len(rows) > 50: print(phase, "A" + ch, peaks([r[0] for r in rows], [r[1] for r in rows]))
