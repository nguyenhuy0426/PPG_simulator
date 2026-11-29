#!/usr/bin/env python3
"""Model timing, peak memory and output identity on the Pi 4, through the app's own worker.

Run from an app directory with that app's venv, while the GUI app runs idle (the real use):
    .venv/bin/python model_bench.py OUT.jsonl [--cases lsm,apft,apft_range,phases,orig]

Each worker call is the GUI's (ui/frames/neural_frame.py): `python -m core.sequence_worker SEED MODEL [HR]
[--hr-range LO HI]` from the app directory with OMP_NUM_THREADS=1 and OPENBLAS_NUM_THREADS=1. Peak memory is the
child's ru_maxrss from wait4. The output identity is the SHA-256 of the preview's `samples` list (JSON), so a run
before and after a change can be compared sample for sample with the same seed.

"Cold" runs first evict the torch package files and the model bundle from the page cache with
posix_fadvise(POSIX_FADV_DONTNEED) (no root needed), which is what a first Generate after boot meets.
Cases:
  lsm         LSM-GAN: 1 cold + 3 warm runs (fixed seeds)
  apft        APFT-GAN, one window at 75 bpm (fixed seed), 1 warm run
  apft_range  APFT-GAN, --hr-range 60 100 (fixed seed), 1 warm run: the GUI's APFT path
  phases      in-process split of one LSM and one APFT generation: import torch / checksum / load / inference
  orig        APFT original sampler (PhysiGPT.integrate, build + load_state_dict), one window, for reference
"""
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

APP = Path.cwd()
ENV = {**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "PYTHONDONTWRITEBYTECODE": "1"}
ENV.pop("PYTHONPATH", None)
SEED = 20261129


def soc():
    def rd(p):
        try:
            return open(p).read().strip()
        except OSError:
            return None
    t = rd("/sys/class/thermal/thermal_zone0/temp")
    return {"temp_c": int(t) / 1000 if t else None,
            "throttled": rd("/sys/devices/platform/soc/soc:firmware/get_throttled")}


def evict(paths):
    n = 0
    for root in paths:
        for dirpath, _, files in os.walk(root):
            for name in files:
                try:
                    fd = os.open(os.path.join(dirpath, name), os.O_RDONLY)
                except OSError:
                    continue
                try:
                    os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
                    n += 1
                finally:
                    os.close(fd)
    return n


def torch_dirs():
    import importlib.util
    spec = importlib.util.find_spec("torch")
    site = Path(spec.origin).parent.parent
    return [site / "torch", site / "numpy", APP / "assets" / "neural", APP / "assets" / "apft"]


def run(argv, timeout):
    t0 = time.monotonic()
    proc = subprocess.Popen(argv, cwd=APP, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=ENV, text=True)
    killed = []
    timer = threading.Timer(timeout, lambda: (killed.append(1), proc.kill()))
    timer.start()
    out, err = proc.communicate()
    timer.cancel()
    wall = time.monotonic() - t0
    # communicate() reaped the child; its rusage is in RUSAGE_CHILDREN (max over reaped children so far), so the
    # worker is run through /usr/bin/time-like wait4 instead: see worker().
    return wall, ("timeout" if killed else proc.returncode), out, err


def worker(args, timeout):
    t0 = time.monotonic()
    proc = subprocess.Popen([sys.executable, "-m", "core.sequence_worker", *map(str, args)], cwd=APP,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=ENV, text=True)
    killed = []
    timer = threading.Timer(timeout, lambda: (killed.append(1), proc.kill()))
    timer.start()
    out = proc.stdout.read()
    _, status, usage = os.wait4(proc.pid, 0)
    proc.returncode = os.waitstatus_to_exitcode(status)
    timer.cancel()
    return time.monotonic() - t0, ("timeout" if killed else proc.returncode), usage.ru_maxrss / 1024, out


def digest(out):
    try:
        body = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return None, None
    samples = body.get("samples")
    if samples is None:
        return None, body
    return hashlib.sha256(json.dumps(samples).encode()).hexdigest(), body


def emit(f, rec):
    rec["epoch"] = round(time.time(), 1)
    rec["soc"] = soc()
    line = json.dumps(rec)
    print(line, flush=True)
    f.write(line + "\n")
    f.flush()


PHASES = r"""
import hashlib, json, os, resource, sys, time
t0 = time.perf_counter(); import torch; t1 = time.perf_counter()
torch.set_num_threads(1)
from pathlib import Path
which = sys.argv[1]
out = {"import_torch_s": t1 - t0}
if which == "lsm":
    from core.neural_preview import LSMSequenceGenerator, DEFAULT_BUNDLE
    m = json.loads((DEFAULT_BUNDLE / "manifest.json").read_text())["models"]["lsm_generator"]
    p = DEFAULT_BUNDLE / m["file"]
    t = time.perf_counter(); hashlib.sha256(p.read_bytes()).hexdigest(); out["sha256_s"] = time.perf_counter() - t
    t = time.perf_counter(); g = LSMSequenceGenerator(); out["construct_s"] = time.perf_counter() - t
    t = time.perf_counter(); g.generate(int(sys.argv[2])); out["generate_s"] = time.perf_counter() - t
else:
    from core.apft_preview import APFTSequenceGenerator, DEFAULT_APFT_BUNDLE
    p = DEFAULT_APFT_BUNDLE / "generator.pt"
    out["checkpoint_mb"] = p.stat().st_size / 2**20
    t = time.perf_counter(); hashlib.sha256(p.read_bytes()).hexdigest(); out["sha256_s"] = time.perf_counter() - t
    t = time.perf_counter(); g = APFTSequenceGenerator(); out["construct_s"] = time.perf_counter() - t
    t = time.perf_counter(); g.window(int(sys.argv[2]), 75.0); out["window_s"] = time.perf_counter() - t
out["peak_rss_mb"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
print(json.dumps(out))
"""

ORIG = r"""
import json, resource, sys, time
import torch
torch.set_num_threads(1)
from core.apft_network import CONFIGS, PhysiGPT
from dataclasses import replace
from core.apft_preview import DEFAULT_APFT_BUNDLE
t = time.perf_counter()
state = torch.load(DEFAULT_APFT_BUNDLE / "generator.pt", map_location="cpu", weights_only=True)
model = PhysiGPT(replace(CONFIGS[state["config"]], hr_cond=bool(state.get("hr_cond", False))))
model.load_state_dict(state["model"]); model.eval()
del state
load_s = time.perf_counter() - t
t = time.perf_counter()
with torch.inference_mode():
    w = model.generate(1, steps=16, seed=int(sys.argv[1]), hr=75.0)
print(json.dumps({"load_s": load_s, "window_s": time.perf_counter() - t,
                  "peak_rss_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
                  "sha256": __import__("hashlib").sha256(json.dumps(w[0].tolist()).encode()).hexdigest()}))
"""


def main():
    out_path = sys.argv[1]
    cases = sys.argv[sys.argv.index("--cases") + 1].split(",") if "--cases" in sys.argv else \
        ["lsm", "apft", "apft_range", "phases"]
    with open(out_path, "a") as f:
        emit(f, {"phase": "start", "app": str(APP), "python": sys.version.split()[0], "cases": cases})
        if "lsm" in cases:
            for i, cold in enumerate((True, False, False, False)):
                ev = evict(torch_dirs()) if cold else 0
                wall, rc, rss, out = worker([SEED + i, "LSM-GAN"], 180)
                h, _ = digest(out)
                emit(f, {"phase": "lsm", "seed": SEED + i, "cold": cold, "evicted_files": ev, "wall_s": round(wall, 2),
                         "rc": rc, "peak_rss_mb": round(rss, 1), "samples_sha256": h})
        if "apft" in cases:
            wall, rc, rss, out = worker([SEED + 100, "APFT-GAN", 75], 330)
            h, _ = digest(out)
            emit(f, {"phase": "apft", "seed": SEED + 100, "wall_s": round(wall, 2), "rc": rc,
                     "peak_rss_mb": round(rss, 1), "samples_sha256": h})
        if "apft_range" in cases:
            wall, rc, rss, out = worker([SEED + 200, "APFT-GAN", 80, "--hr-range", 60, 100], 330)
            h, body = digest(out)
            prov = (body or {}).get("provenance") or {}
            emit(f, {"phase": "apft_range", "seed": SEED + 200, "range": [60, 100], "wall_s": round(wall, 2),
                     "rc": rc, "peak_rss_mb": round(rss, 1), "samples_sha256": h,
                     "measured_bpm": prov.get("hr_measured_bpm"), "tries": len(prov.get("tries") or [])})
        if "phases" in cases:
            for which in ("lsm", "apft"):
                wall, rc, o, e = run([sys.executable, "-c", PHASES, which, str(SEED + 300)], 330)
                emit(f, {"phase": "phases_" + which, "wall_s": round(wall, 2), "rc": rc,
                         **(json.loads(o) if rc == 0 else {"stderr": e[-400:]})})
        if "orig" in cases:
            wall, rc, o, e = run([sys.executable, "-c", ORIG, str(SEED + 100)], 600)
            emit(f, {"phase": "apft_original_sampler", "seed": SEED + 100, "wall_s": round(wall, 2), "rc": rc,
                     **(json.loads(o) if rc == 0 else {"stderr": e[-400:]})})
        emit(f, {"phase": "end"})


if __name__ == "__main__":
    main()
