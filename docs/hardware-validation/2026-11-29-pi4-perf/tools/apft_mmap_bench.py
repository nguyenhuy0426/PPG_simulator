#!/usr/bin/env python3
"""APFT checkpoint loaded with torch.load(mmap=False) (as the app does) vs mmap=True: time, memory, identical output.

    cd <app dir> && OMP_NUM_THREADS=1 .venv/bin/python apft_mmap_bench.py OUT.jsonl [REPEATS]

Each measurement is a fresh process (the worker's situation): import torch, checksum (core.neural_preview.file_sha256
when present), apft_fast.load(path, mmap), one window at 75 bpm with a fixed seed. Reported: phase times, ru_maxrss,
RssAnon / RssFile from /proc/self/status after the window, and the SHA-256 of the window, which must be the same for
both settings (same weights, same arithmetic)."""
import json
import subprocess
import sys

CHILD = r"""
import hashlib, json, resource, sys, time
t0 = time.perf_counter(); import torch; t1 = time.perf_counter()
torch.set_num_threads(1)
from core import apft_fast
from core.apft_preview import DEFAULT_APFT_BUNDLE
path = DEFAULT_APFT_BUNDLE / 'generator.pt'
mmap = sys.argv[1] == '1'
t = time.perf_counter()
try:
    from core.neural_preview import file_sha256
    file_sha256(path)
except ImportError:
    hashlib.sha256(path.read_bytes()).hexdigest()
sha_s = time.perf_counter() - t
t = time.perf_counter(); model = apft_fast.fast(apft_fast.load(path, mmap=mmap)); load_s = time.perf_counter() - t
t = time.perf_counter()
with torch.inference_mode():
    w = model.generate(1, steps=16, seed=20261129, hr=75.0)
window_s = time.perf_counter() - t
status = {l.split(':')[0]: int(l.split()[1]) for l in open('/proc/self/status') if l.startswith(('RssAnon', 'RssFile', 'VmRSS'))}
print(json.dumps({'mmap': mmap, 'import_s': round(t1 - t0, 2), 'sha256_s': round(sha_s, 2), 'load_s': round(load_s, 2),
                  'window_s': round(window_s, 2), 'peak_rss_mb': round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1),
                  'rss_anon_mb': round(status['RssAnon'] / 1024, 1), 'rss_file_mb': round(status['RssFile'] / 1024, 1),
                  'window_sha256': hashlib.sha256(json.dumps(w[0].tolist()).encode()).hexdigest()}))
"""


def main():
    out = sys.argv[1]
    repeats = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    with open(out, "a") as f:
        for _ in range(repeats):
            for mmap in ("0", "1"):
                done = subprocess.run([sys.executable, "-c", CHILD, mmap], capture_output=True, text=True, timeout=600)
                line = done.stdout.strip().splitlines()[-1] if done.returncode == 0 else json.dumps(
                    {"mmap": mmap == "1", "rc": done.returncode, "stderr": done.stderr[-400:]})
                print(line, flush=True)
                f.write(line + "\n")


if __name__ == "__main__":
    main()
