"""The four sources of the comparison as the app makes them: the two learned strips through the page's worker."""
import json, os, subprocess, sys, time
from dataclasses import asdict
sys.path.insert(0, '.')
from core.neural_preview import gaussian_preview, sequence_reference_preview
env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
def worker(*args):
    t = time.monotonic()
    r = subprocess.run([sys.executable, "-m", "core.sequence_worker", *args], capture_output=True, env=env, timeout=320)
    print(args, "exit", r.returncode, round(time.monotonic()-t, 1), "s", r.stderr.decode()[-300:], flush=True)
    return json.loads(r.stdout)
out = {"gaussian": asdict(gaussian_preview(75, "With notch")),
       "reference": asdict(sequence_reference_preview("assets/apft")),
       "lsm": worker("7", "LSM-GAN"),
       "apft": worker("7", "APFT-GAN", "75", "--hr-range", "70", "80")}
json.dump(out, open(sys.argv[1], "w"))
for k, v in out.items():
    print(k, v["name"], v["native_fs"], len(v["samples"]), (v.get("provenance") or {}).get("hr_measured_bpm"))
